"""The version for the Recompia launcher (launcher/): messages, texts, shaders, and an island as its page gets it.

    python -m unittest tests.test_launcher_editor -v
"""
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import types
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, 'launcher', 'backend')
WEB = os.path.join(ROOT, 'launcher', 'web')
sys.path[:0] = [BACKEND, os.path.join(ROOT, 'tools')]
import build_web_shaders  # noqa: E402
import scene  # noqa: E402
import session  # noqa: E402
import wire  # noqa: E402
from gui import i18n, scene3d as s3  # noqa: E402


def messages(raw):
    out, f = [], io.BytesIO(raw)
    while head := f.read(4):
        m = f.read(struct.unpack('<I', head)[0])
        if m[:1] == b'J':
            out.append(json.loads(m[1:]))
        else:
            n = struct.unpack('<I', m[1:5])[0]
            out.append((json.loads(m[5:5 + n]), m[5 + n:]))
    return out


class WireTests(unittest.TestCase):
    def test_messages_and_pieces(self):
        r, w = os.pipe()
        got = []
        reader = threading.Thread(target=lambda: got.append(os.fdopen(r, 'rb').read()))
        reader.start()
        out = wire.Wire(w)
        big = os.urandom(wire.PIECE + 5)
        out.message(t='ready', name='Trübküstia')
        out.data(3, 'blocks', big)
        out.data(3, 'cards', b'')
        out._out.close()
        reader.join()
        ready, a, b, empty = messages(got[0])
        self.assertEqual(ready, {'t': 'ready', 'name': 'Trübküstia'})
        self.assertEqual([p[0]['at'] for p in (a, b)], [0, wire.PIECE])
        self.assertEqual(a[1] + b[1], big)
        self.assertEqual(empty, ({'scene': 3, 'name': 'cards', 'at': 0, 'size': 0}, b''))


class TextTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def test_every_text_of_the_page_has_a_translation(self):
        r = subprocess.run(['node', '--input-type=module', '-e', "import { TEXTS } from './editor.js'; console.log(JSON.stringify(TEXTS))"],
                           cwd=WEB, capture_output=True, text=True, encoding='utf-8')
        texts = json.loads(r.stdout)
        self.assertGreater(len(texts), 15)
        for code, _ in i18n.available()[1:]:
            i18n.set_language(code, qt=False)
            missing = [t for t in texts if i18n._find(t) is None]
            i18n.set_language('en', qt=False)
            self.assertEqual(missing, [], code)


class ShaderTests(unittest.TestCase):
    def test_the_web_shaders_are_up_to_date(self):
        with open(build_web_shaders.OUT, encoding='utf-8') as f:
            self.assertEqual(f.read(), build_web_shaders.text(), 'run tools/build_web_shaders.py')


class SceneTests(unittest.TestCase):
    def test_table_of_blocks(self):
        lut = s3.new_lut()
        s3.lut_set(lut, 5, 100, 255, 42)
        self.assertEqual(bytes(lut[20:24]), bytes((300 & 255, 300 >> 8, 42, 255)))
        self.assertEqual(lut[(2048 + 349) * 4 + 3], 255)       # sea water has its colours

    def test_only_the_used_part_of_the_icon_picture_is_sent(self):
        size = 8
        self.assertEqual(scene.used_rows(bytes(size * size * 4), size), 1)
        self.assertEqual(scene.used_rows(bytes(size * 4 * 3) + b'\1' + bytes(size * size * 4 - size * 12 - 1), size), 4)
        self.assertEqual(scene.used_rows(b'\1' * (size * size * 4), size), size)


class SessionTests(unittest.TestCase):
    """The order of work, with made-up scenes."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sent, self.done, self.go = [], threading.Event(), threading.Event()
        zone = types.SimpleNamespace(title='Island', note='')
        island = types.SimpleNamespace(zones=[zone])
        save = types.SimpleNamespace(stage_files=lambda: {1: 'a', 2: 'b'}, islands={1: island, 2: types.SimpleNamespace(zones=[zone])}, common=None)
        test = self

        class FakeWire:
            def message(self, **m):
                test.sent.append(m)
                if m['t'] in ('scene', 'scene_failed'):
                    test.done.set()

            def data(self, n, name, data):
                test.sent.append({'t': 'data', 'scene': n, 'name': name})

        class FakeScene:
            def __init__(self, isl, zone, lib):
                self.isl, self.zone = isl, zone

            def all(self, step):
                step(0.5)
                test.go.wait(5)
                step(1.0)
                if self.isl is save.islands[2]:
                    raise ValueError('broken')
                return {'blocks': b''}, {}
        for module, name, value in ((session.ps, 'SaveFolder', lambda f: save), (scene, 'Scene', FakeScene), (scene, 'labels', lambda *a: ([], b'')),
                                    (session.tools.Tools, 'show', lambda *a: None)):
            old = getattr(module, name)
            setattr(module, name, value)
            self.addCleanup(setattr, module, name, old)
        self.s = session.Session(FakeWire(), 'x', self.tmp.name, '')
        self.addCleanup(self.s.close)

    def of(self, t):
        return [m for m in self.sent if m['t'] == t]

    def test_only_the_newest_area_is_sent(self):
        self.s.on({'t': 'open', 'scene': 1, 'area': 1, 'models': False})
        while not self.of('loading'):
            pass
        self.s.on({'t': 'open', 'scene': 2, 'area': 1, 'models': False})
        self.go.set()
        self.assertTrue(self.done.wait(5))
        self.assertEqual([m['scene'] for m in self.of('scene')], [2])
        self.assertEqual({m['scene'] for m in self.of('data')}, {2})
        self.assertEqual(self.s._read_prefs(), {'area': 1})

    def test_a_broken_island_is_told_and_the_next_one_works(self):
        self.go.set()
        self.s.on({'t': 'open', 'scene': 1, 'area': 2, 'models': False})
        self.assertTrue(self.done.wait(5))
        self.assertIn('broken', self.of('scene_failed')[0]['text'])
        self.done.clear()
        self.s.on({'t': 'open', 'scene': 2, 'area': 1, 'models': False})
        self.assertTrue(self.done.wait(5))
        self.assertEqual(self.of('scene')[0]['scene'], 2)

    def test_islands_that_were_not_edited_are_let_go(self):
        import pokopia_island as pi
        self.go.set()
        self.s.files = dict.fromkeys(range(1, 6), '')
        self.s.save.islands.clear()
        zone = types.SimpleNamespace(title='Island', note='')
        with patch.object(pi, 'load', lambda path, area: types.SimpleNamespace(zones=[zone], edited=area == 1, can_redo=False)):
            for n, area in enumerate((1, 3, 4, 5), 1):
                self.done.clear()
                self.s.on({'t': 'open', 'scene': n, 'area': area, 'models': False})
                self.assertTrue(self.done.wait(5))
        self.assertEqual(sorted(self.s.save.islands), [1, 4, 5])

    def test_texts_and_islands(self):
        self.s.on({'t': 'hello', 'texts': ['View', 3]})
        start = self.of('start')[0]
        self.assertEqual((start['texts'], [a['id'] for a in start['areas']], start['area']), ({'View': 'View'}, [1, 2], 1))
        self.s.on({'t': 'nonsense'})


class ProgramTests(unittest.TestCase):
    def test_it_starts_without_qt(self):
        r = subprocess.run([sys.executable, os.path.join(BACKEND, 'main.py'), '--check'], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'ok'), r.stderr)


if __name__ == '__main__':
    unittest.main()
