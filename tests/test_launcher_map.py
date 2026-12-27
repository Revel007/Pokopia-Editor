"""The launcher version's map tools (launcher/backend/tools.py, session.py) on a small made-up island: four chunks of flat ground.

    python -m unittest tests.test_launcher_map -v
"""
import base64
import json
import os
import struct
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import pokopia_island as pi
import pokopia_save as ps
from gui import mesh3d as m3
from tests.test_coop_worlds import write_common

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'launcher', 'backend'))
import scene  # noqa: E402
import session  # noqa: E402
import tools  # noqa: E402

GROUND, TOP = 3, 40              # field grass up to this height


def made_island():
    """The bytes of an island file with 64 x 64 blocks of ground at (992, 992)."""
    d = bytearray(pi.DATA_SIZE)
    lay = pi.V300
    cmap = [0xFFFF] * 4096
    for n, (cx, cz) in enumerate(((31, 31), (32, 31), (31, 32), (32, 32))):
        cmap[cz * 64 + cx] = n
        base = pi.GRID + n * pi.CHUNK_BYTES
        d[base:base + pi.PLANE] = bytes((1, 0, 0)) * 1024
        d[base + pi.PLANE:base + (TOP + 1) * pi.PLANE] = bytes((GROUND, 0, 0)) * (1024 * TOP)
    struct.pack_into('<4096H', d, lay.chunk_map, *cmap)
    struct.pack_into('<i', d, lay.part_count, 1)        # the object list starts with a record that is never used
    comp = zlib.compress(bytes(d), 1)
    head = bytearray(pi.HEADER)
    struct.pack_into('<II', head, 0, ps.MAGIC, lay.version)
    struct.pack_into('<I', head, 0x10, pi.HEADER + len(comp))
    return bytes(head) + comp


class Wire:
    def __init__(self):
        self.messages, self.data_ = [], {}

    def message(self, **m):
        json.dumps(m)
        self.messages.append(m)

    def data(self, n, name, data):
        self.data_[name] = bytes(data)

    def take(self):
        out = self.messages, self.data_
        self.messages, self.data_ = [], {}
        return out


class MapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blob = made_island()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.folder = self.tmp / 'save'
        write_common(self.folder)
        (self.folder / 'G00' / 'STGDAT01.BIN').write_bytes(self.blob)
        (self.tmp / 'state').mkdir()
        p = patch.dict(os.environ, POKOPIA_BLUEPRINTS=str(self.tmp / 'blueprints'))
        p.start()
        self.addCleanup(p.stop)
        self.w = Wire()
        self.s = session.Session(self.w, str(self.folder), str(self.tmp / 'state'), '')
        self.addCleanup(self.s.close)
        self.n = 0
        self.open()

    def open(self):
        self.n += 1
        self.s.on({'t': 'open', 'scene': self.n, 'area': 1, 'zone': 0, 'models': False})
        end = time.time() + 20
        while not any(m['t'] in ('scene', 'scene_failed') for m in self.w.messages) and time.time() < end:
            time.sleep(0.02)
        self.scene, self.bufs = next(m for m in self.w.messages if m['t'] == 'scene'), self.w.take()[1]
        self.map = {}
        self.panel = None

    def got(self):
        messages, data = self.w.take()
        maps = [m for m in messages if m['t'] == 'map']
        for m in maps:
            self.panel = m.get('panel', self.panel)
        self.bufs = data
        self.said = [s for m in maps for s in m.get('said', [])]
        self.map = maps[-1] if maps else {}
        return self.map

    def ask(self, what, **args):
        self.s.on({'t': 'ask', 'id': 1, 'what': what, 'args': args})
        answer = next(m for m in self.w.messages if m['t'] == 'answer')
        self.got()
        if 'error' in answer:
            raise ValueError(answer['error'])
        return answer['data']

    def act(self, act, **args):
        return self.ask('map', act=act, **args)

    def point(self, kind, x, z, **more):
        """From straight above, in blocks of the area."""
        self.s.on({'t': 'point', 'scene': self.n, 'n': 7, 'kind': kind, 'ray': [x + 0.5, 300, z + 0.5, 0, -1, 0], 'distance': 80, 'looking': [x, z], **more})
        return self.got()

    def click(self, x, z, **more):
        self.point('move', x, z)
        self.point('down', x, z, **more)
        taken = self.map['taken']
        self.point('up', x, z, **more)
        return taken

    @property
    def isl(self):
        return self.s.tools.isl()

    def cell(self, x, y, z):
        x0, z0 = self.isl.zones[0].box[:2]
        return self.isl.get_cell(x + x0, y, z + z0) & pi.ID_MASK

    def item(self):
        """Something of one block that can be placed and painted."""
        return next(i for i in self.ask('map', get='items')['items'] if i['size'] == '1 × 1, 1 high' and i['parts'] == 1)

    # ----------------------------------------------------------------
    def test_the_scene(self):
        info = self.scene
        self.assertEqual((info['size'], len(info['chunks'])), ([64, 64], 4))
        self.assertEqual(len(self.bufs['blocks']), 8 * sum(c[1] for c in info['chunks']))
        self.assertEqual(len(self.bufs['block_textures']), info['layers'] * m3.TEX * m3.TEX * 4)
        self.assertEqual(self.bufs['heights'], bytes([TOP]) * 64 * 64)

    def test_building_sends_only_what_changed(self):
        self.act('tool', tool='paint')
        self.assertTrue(self.click(10, 10))
        self.assertEqual((self.cell(10, TOP + 1, 10), self.said[0][0]), (GROUND, f'Put 1 block of {pi.block_name(GROUND)} at Y {TOP + 1}'))
        self.point('down', 40, 40)
        changes = self.map['changes']
        self.assertEqual(([c[0] for c in changes['chunks']], 'draws' in changes, self.map['n']), ([32 * 64 + 32], False, 7))
        self.assertEqual(self.bufs.keys(), {'blocks', 'water', 'heights', 'ghosts'} & self.bufs.keys())
        self.point('up', 40, 40)
        self.point('down', 31, 5)           # at the edge of a chunk the one beside it changes too
        self.assertEqual(len(self.map['changes']['chunks']), 2)
        self.point('up', 31, 5)
        self.act('set', op3d='erase')
        self.click(10, 10)
        self.assertEqual(self.cell(10, TOP + 1, 10), 0)

    def test_a_new_kind_of_block_brings_its_textures(self):
        self.act('tool', tool='paint')
        self.act('set', block=next(b['id'] for b in self.ask('map', get='blocks')['blocks'] if b['id'] != GROUND))
        self.point('down', 5, 5)
        self.assertEqual((self.map['changes']['first_layer'], self.map['changes']['layers']), (3 * (1 + self.scene['layers'] // 3), 3))
        self.assertIn('lut', self.bufs)

    def test_one_layer_builds_in_the_air_and_below(self):
        self.act('tool', tool='paint')
        self.act('view', mode='layer', y=TOP + 9)
        self.click(20, 20)
        self.assertEqual((self.cell(20, TOP + 9, 20), self.cell(20, TOP + 1, 20)), (GROUND, 0))
        self.act('view', y=TOP - 5)
        self.act('set', op3d='erase')
        self.click(20, 20)
        self.assertEqual((self.cell(20, TOP - 5, 20), self.cell(20, TOP, 20)), (0, GROUND))
        self.act('view', mode='all')
        self.assertEqual(self.isl.cut, 127)

    def test_placing_choosing_moving_and_taking_away(self):
        it = self.item()
        self.act('tool', tool='place')
        self.act('set', var=it['id'], item_paint=[3, 3, 3])
        self.click(12, 12)
        self.assertEqual([(o.var, o.y, o.paint) for o in self.isl.objects], [(it['id'], TOP + 1, (3, 0, 0))])
        self.act('tool', tool='select')
        self.click(12, 12)
        about = self.panel['about']
        self.assertEqual((about['count'], about['name'], about['dye']['paint']), (1, it['name'], [3]))
        self.act('dye', part=None, colour=5)
        self.assertEqual(self.isl.objects[0].paint[0], 5)
        self.point('down', 12, 12)
        self.point('move', 15, 12)
        self.point('up', 15, 12)
        x0 = self.isl.zones[0].box[0]
        self.assertEqual(self.isl.objects[0].x - x0, 15)
        self.act('nudge', dx=0, dz=1)
        self.act('selection', do='dup')
        self.assertEqual(len(self.isl.objects), 2)
        self.act('selection', do='delete')
        self.assertEqual(len(self.isl.objects), 1)
        self.act('selection', do='none')
        self.assertFalse(self.click(40, 40))        # the bare ground is the camera's

    def test_an_area_is_copied_pasted_and_kept(self):
        self.act('tool', tool='paint')
        self.act('set', block=next(b['id'] for b in self.ask('map', get='blocks')['blocks'] if not b['ground']))
        self.click(8, 8)
        self.act('tool', tool='select')
        self.point('down', 6, 6, shift=True)
        self.point('move', 10, 10, shift=True)
        self.point('up', 10, 10, shift=True)
        area = self.panel['about']['area']
        x0, z0 = self.isl.zones[0].box[:2]
        self.assertEqual((area['box'][0] - x0, area['box'][2] - z0, area['box'][3] - x0), (6, 6, 10))
        self.act('blueprint', do='save', name='One: block')
        self.act('selection', do='copy')
        self.assertTrue(self.panel['clip'])
        self.act('paste')
        self.assertEqual(self.panel['tool'], 'stamp')
        self.click(30, 30)
        self.assertEqual(self.cell(30, TOP + 1, 30), self.cell(8, TOP + 1, 8))
        prints = self.ask('map', get='blueprints')['blueprints']
        self.assertEqual([p['name'] for p in prints[1:]], ['One: block'])
        self.assertTrue(prints[1]['picture'].startswith('data:image/png'))
        key = prints[1]['id']
        self.act('blueprint', do='rename', id=key, name='Two')
        self.act('blueprint', do='choose', id=key)
        self.act('blueprint', do='delete', id=key)
        self.assertEqual(len(self.ask('map', get='blueprints')['blueprints']), 1)

    def blueprint(self):
        """Three blocks in a row and one on top of the first, copied: its first block is at x 8, z 8 of the area."""
        self.act('tool', tool='paint')
        self.act('set', block=next(b['id'] for b in self.ask('map', get='blocks')['blocks'] if not b['ground']))
        for x in (8, 9, 10, 8):
            self.click(x, 8)
        self.act('tool', tool='select')
        self.point('down', 8, 8, shift=True)
        self.point('move', 10, 8, shift=True)
        self.point('up', 10, 8, shift=True)
        self.act('selection', do='copy')
        self.ask('map', get='blueprints')

    def clean(self, **args):
        out = self.ask('map', get='clean', tag=5, **args)
        self.aside = {k.split(' ')[2]: v for k, v in self.bufs.items() if k.startswith('beside 5 ')}
        self.state = out.get('state', getattr(self, 'state', None))
        return out

    def test_cleaning_up_a_blueprint(self):
        self.blueprint()
        out = self.clean(open='clip')
        s = self.state
        self.assertEqual(([k['count'] for k in s['kinds']], [h['count'] for h in s['heights']], s['undo']), ([4], [1, 3], False))
        self.assertEqual((len(self.aside['blocks']) > 0, out['max_layers'], len(out['fit'])), (True, 6, 6))
        c = self.s.tools.cleaner
        top = [v + 0.5 for v in c.box3(c.st.parts[-1][2])[:3]]

        def point(kind, dx=0, **more):
            return self.clean(do='point', kind=kind, ray=[top[0] + dx, 200, top[2], 0, -1, 0], distance=20, **more)
        out = point('move')
        self.assertEqual((out['over'], 'state' in out, 'changes' in out), (c.st.describe(c.st.parts[-1], False), False, False))
        self.assertTrue(point('down')['taken'])
        out = point('up')
        self.assertIn('changes', out)
        self.assertEqual((self.state['kinds'][0]['kept'], self.state['undo']), (3, True))
        self.assertIn('put it back', point('move')['over'])          # its outline is still there
        point('right')
        self.assertEqual(self.state['kinds'][0]['kept'], 4)
        self.clean(do='undo')
        self.assertEqual(self.state['kinds'][0]['kept'], 3)
        self.clean(do='gone', on=False)
        point('down')                                                # a stroke over the row
        point('move', 1)
        point('move', 2)
        point('up', 2)
        self.assertEqual((self.state['left'], self.state['kinds'][0]['kept']), (False, 0))
        self.act('blueprint', do='clean', id='clip', how='copy')
        self.assertEqual(self.said, [['Nothing would be left', 'err']])
        self.clean(do='reset')
        self.clean(do='group', group='heights', id=self.state['heights'][0]['id'], on=False)
        self.assertEqual(self.state['kinds'][0]['kept'], 3)
        self.clean(do='show', group='kinds', id=self.state['kinds'][0]['id'])
        gold = len(self.aside['ghosts'])
        self.clean(do='show', group=None, id=None)
        self.assertEqual(gold - len(self.aside['ghosts']), 3 * 32)
        lim = self.state['area']['limits']
        self.clean(do='area', box=[lim[0], lim[1], lim[2], lim[0], 999, lim[5]])
        self.assertEqual((self.state['area']['on'], self.state['take'], self.state['keep']), (True, 1, True))
        self.clean(do='take', keep=True)
        self.assertEqual((self.state['kinds'][0]['kept'], self.state['area']['on']), (1, False))
        self.act('blueprint', do='clean', id='clip', how='new', name='Clean')
        bp = self.s.tools.paste_bp
        self.assertEqual((bp.name, bp.w, bp.d, len(bp.blocks)), ('Clean', 1, 1, 1))
        self.ask('map', get='blueprints')
        self.clean(open=bp.path)
        self.act('blueprint', do='clean', id=bp.path, how='over')
        self.assertEqual(len(self.ask('map', get='blueprints')['blueprints']), 2)       # the copy and the file
        with self.assertRaises(ValueError):
            self.clean(do='undo')                                    # nothing is open any more

    def test_facing_arrows(self):
        it = next(i for i in self.ask('map', get='items')['items'] if i['size'] == '2 × 1, 1 high' and tools.pit.category(i['item']) == 'furniture')
        self.act('tool', tool='place')
        self.act('set', var=it['id'], place_dir=1)
        self.click(20, 20)
        o = self.isl.objects[0]
        x, y, z, size, fx, fz, top = scene.ARROW.unpack(self.s.tools.scene._objects()[0]['arrows'])
        x0, _, x1, _ = o.box
        self.assertEqual((fx, fz, top), (*pi.FRONT[1], TOP + 1 + o.h))
        self.assertAlmostEqual(x + self.isl.zones[0].box[0], x1 + 1 - 0.06, 4)
        self.assertGreater(y, top)

    def test_the_preview_of_an_item(self):
        it = self.item()
        self.act('tool', tool='place')
        self.act('set', var=it['id'], item_paint=[3, 0, 0])
        self.assertEqual(self.panel['thing']['preview'], [it['id'], pi.pack_paint(3, 0, 0)])
        with patch.object(tools.Tools, 'library', lambda s: None):
            self.assertEqual(self.ask('map', get='item_model', tag=1, var=it['id'], extra=0), {'none': True})
        lib = tools.md.library() if tools.md.built() else None
        if lib is None:
            self.skipTest('the game models are not built here')
        with patch.object(tools.Tools, 'library', lambda s: lib):
            item = next(i for i in self.ask('map', get='items')['items'] if i['item'] in lib.items and i['parts'])
            info = self.ask('map', get='item_model', tag=1, var=item['id'], extra=0)
            self.assertEqual((len(info['draws']), len(info['fit']), info['ocean']), (1, 6, False))
            self.assertIn('beside 1 model_vertices', self.bufs)
            first = self.bufs['beside 1 instances']
            info = self.ask('map', get='item_model', tag=2, var=item['id'], extra=pi.pack_paint(3, 0, 0), have=item['id'])
            self.assertNotIn('beside 2 model_vertices', self.bufs)      # only the colour is new
            self.assertNotEqual((info['changes']['draws'], self.bufs['beside 2 instances']), (None, first))

    def test_undo_redo_saving_and_reading_again(self):
        names, real = iter(range(9)), ps.pw.backup_name      # several savings within one second
        p = patch.object(ps.pw, 'backup_name', lambda f: f'{real(f)}_{next(names)}')
        p.start()
        self.addCleanup(p.stop)
        self.act('tool', tool='height')
        self.click(9, 9)
        self.assertEqual(self.cell(9, TOP + 1, 9), GROUND)
        state = self.ask('undo')
        self.assertEqual((self.cell(9, TOP + 1, 9), state['edited'], 'changes' in self.map), (0, False, True))
        self.ask('redo')
        self.ask('save')
        self.assertFalse(self.s.save.edited)
        again = pi.load(str(self.folder / 'G00' / 'STGDAT01.BIN'), 1)
        self.assertEqual(bytes(again.d), bytes(self.isl.d))
        self.assertIn(self.isl, self.s.save.islands.values())       # the page goes on with it
        self.click(9, 9)
        self.assertEqual((self.cell(9, TOP + 2, 9), self.ask('state')['edits']), (GROUND, 1))
        self.ask('save')
        self.click(9, 9)
        self.ask('reload')
        self.assertEqual(self.map['goto'], {'open': True})          # the island in use is gone: open it again
        self.open()
        self.assertEqual((self.cell(9, TOP + 2, 9), self.cell(9, TOP + 3, 9)), (GROUND, 0))

    def test_finding_and_replacing(self):
        self.act('find', text=pi.block_name(GROUND))
        self.assertEqual(self.panel['find']['matches'][0]['name'], pi.block_name(GROUND))
        self.act('find', text='')
        self.assertNotIn('find', self.panel)
        dst = next(b['id'] for b in self.ask('map', get='blocks')['blocks'] if b['id'] != GROUND and b['ground'])
        d = self.ask('map', get='replace', src=GROUND, dst=dst, zone=0, where='surface')
        self.assertEqual((d['can'], d['here'][0]['id']), (True, GROUND))
        self.act('replace', src=GROUND, dst=dst, zone=0, where='surface')
        self.assertEqual((self.cell(3, TOP, 3), self.cell(3, TOP - 1, 3)), (dst, GROUND))

    def test_overlays(self):
        self.act('set', walk=True)
        plates = len(self.bufs['marks']) // 32
        self.assertEqual(plates, 4 * 32)            # flat ground: each row of a chunk is one plate
        self.act('tool', tool='height')
        self.act('set', height_brush=3)
        self.click(9, 9)
        self.click(9, 9)                            # two blocks high: too high to jump
        self.assertGreater(len(self.s.tools.marks) // 32, plates + 4)
        self.act('set', walk=False, water=True)
        self.assertEqual(self.bufs['marks'], b'')
        x0, z0 = self.isl.zones[0].box[:2]
        self.isl.set_liquid([(x0 + 5, z0 + 5)], 389)
        self.s.tools.commit('water')
        self.act('set', water=True)
        self.assertEqual(len(self.s.tools.marks) // 32, len(self.isl.water_sources(self.isl.zones[0].chunks)))

    def test_layouts(self):
        self.act('layout_save', folder=str(self.tmp))
        kept = next(self.tmp.glob('*.pkisland')).read_bytes()
        self.act('tool', tool='height')
        self.click(9, 9)
        self.act('layout_load', data='AAAA', name='bad.pkisland')
        self.assertEqual(self.said[0][1], 'err')
        self.act('layout_load', data=base64.b64encode(kept).decode(), name='good.pkisland')
        self.assertEqual((self.map['goto'], self.cell(9, TOP + 1, 9)), ({'open': True}, 0))

    def test_what_cannot_be_done_is_said_and_changes_nothing(self):
        before = bytes(self.isl.d[pi.GRID:pi.GRID + 4 * pi.CHUNK_BYTES])
        for act, args in (('blueprint', {'do': 'choose', 'id': 'gone'}), ('nonsense', {}), ('tool', {})):
            try:
                self.act(act, **args)
                self.assertEqual(self.said[-1][1], 'err')
            except (ValueError, AttributeError):
                pass
        self.assertEqual(before, bytes(self.isl.d[pi.GRID:pi.GRID + 4 * pi.CHUNK_BYTES]))
        with self.assertRaises(TypeError):
            self.s.on({'t': 'point', 'scene': self.n, 'n': 8, 'kind': 'move', 'ray': [None] * 6})
        self.assertEqual(self.got()['n'], 8)        # answered all the same: the page waits for it
        self.s.on({'t': 'point', 'scene': 99, 'kind': 'down', 'ray': [0, 0, 0, 0, -1, 0]})       # of an area that is gone
        self.assertEqual(self.w.messages, [])

    def test_every_button_of_the_page_is_there(self):
        import re
        web = Path(ROOT, 'launcher', 'web')
        js = ''.join((web / f).read_text(encoding='utf-8') for f in ('map.js', 'mappanels.js', 'pointer.js', 'cleaner.js', 'preview.js'))
        acts = set(re.findall(r"act\('(\w+)'", js))
        gets = set(re.findall(r"(?:\bget|\.list)\('(\w+)'", js)) | set(re.findall(r"(?:get: |beside\()'(\w+)'", js))
        self.assertGreater(len(acts), 15)
        self.assertEqual({a for a in acts if not hasattr(tools.Tools, 'act_' + a)}, set())
        self.assertEqual({g for g in gets if not hasattr(tools.Tools, 'get_' + g)}, set())

    def recipe(self, name):
        return next(r for r in self.ask('map', get='recipes')['recipes'] if r['name'] == name)['id']

    def test_a_new_habitat_is_one_the_game_finds(self):
        # its fire burns, its plate is not empty, and nothing is marked as a piece of a habitat already
        for name, at in (('Campsite', 10), ('Tantalizing dining set', 20)):
            self.act('tool', tool='habitat')
            self.act('set', recipe=self.recipe(name))
            self.click(at, at)
        by = {ps.item_name(o.item): o for o in self.isl.objects}
        self.assertTrue(by['campfire'].flags & pi.ON)
        self.assertFalse(by['straw stool'].flags & pi.ON)
        self.assertEqual({o.kind & 12 for o in self.isl.objects}, {4})
        self.assertEqual(self.isl.records.held(by['party platter']), 1)
        meal, table = by['party platter'], by['straw table']
        self.assertEqual((meal.x, meal.y, meal.z), (table.x, table.y + 1, table.z))

    def test_every_habitat_has_all_its_pieces(self):
        self.ask('map', get='recipes')
        t = self.s.tools
        for r in t.recipes.values():
            out, _, w, d = t.recipe_layout(r)
            self.assertEqual(len(out), sum(p['count'] for p in r['parts'] if p['kind'] == 'item'), r['name'])
            for layer in (False, True):
                cells = [(x, z) for v, dx, dz, face, top in out if top is layer
                         for b in [pi.box_of(dx, dz, face, pi.part_size(v)[1], pi.part_size(v)[3])]
                         for x in range(b[0], b[2] + 1) for z in range(b[1], b[3] + 1)]
                self.assertEqual(len(cells), len(set(cells)), r['name'])
                self.assertTrue(all(0 <= x < w and 0 <= z < d for x, z in cells), r['name'])

    def test_a_piece_of_a_habitat_is_loose_when_it_is_copied_or_moved(self):
        isl = self.isl
        a = isl.add_object(80, 1010, TOP + 1, 1010, 0)
        o = isl.by_handle[a]
        link, loc, st, ex = isl._rec(o.index)
        isl._set_rec(o.index, (link, loc, st & ~12 | 8, ex))
        isl._read_objects()
        b, = isl.duplicate_objects([a], 3, 0)
        self.assertEqual((isl.by_handle[a].kind & 12, isl.by_handle[b].kind & 12), (8, 4))
        isl.move_objects([(a, 1010, TOP + 1, 1014, 0)])
        self.assertEqual(isl.by_handle[a].kind & 12, 4)
        link, loc, st, ex = isl._rec(isl.by_handle[a].index)
        isl._set_rec(isl.by_handle[a].index, (link, loc, st & ~12 | 8, ex))      # as older versions left it
        isl.commit('test')
        self.assertEqual(isl.by_handle[a].kind & 12, 4)


if __name__ == '__main__':
    unittest.main()
