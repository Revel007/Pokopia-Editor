"""Homes of residents and the islands' own lists of who is there, on a made-up save with two islands.

    python -m unittest tests.test_resident_homes -v
"""
import os
import struct
import sys
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

import pokopia_extras as px
import pokopia_island as pi
import pokopia_save as ps
from tests.test_coop_worlds import write_common
from tests.test_launcher_map import made_island

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'launcher', 'backend'))
import pages  # noqa: E402

ENTEI, LAPRAS, EEVEE = 188, 40, 27
SPOT, OTHER, UNFINISHED = 101, 102, 103       # habitats on both islands


def edited(blob, change, version=None):
    """An island file after change(data, layout), as another game version if asked."""
    lay = pi.LAYOUTS[version] if version else pi.layout_of(blob)
    d = bytearray(pi.decode(blob))
    change(d, lay)
    head = bytearray(blob[:pi.HEADER])
    struct.pack_into('<I', head, 4, lay.version)
    comp = zlib.compress(bytes(d), 1)
    struct.pack_into('<I', head, 0x10, pi.HEADER + len(comp))
    return bytes(head) + comp


def habitats(d, lay):
    for row, home in enumerate(((1000, 41, 1000), (1010, 41, 1010), (0, 0, 0))):
        struct.pack_into('<9hI', d, lay.habitats + row * pi.HABITAT_SIZE, 999 + row * 5, 41, 999, 1001 + row * 5, 42, 1001, *home, 1)


def put(i):
    def change(d, lay):
        habitats(d, lay)
        for ofs, row in pi.resident_rows(d, lay, i, (1000, 41, 1000)):
            d[ofs:ofs + len(row)] = row
    return change


class ResidentHomes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plain = made_island()
        cls.first, cls.second = edited(plain, habitats), edited(plain, put(LAPRAS))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder, self.backups = Path(tmp.name) / 'save', str(Path(tmp.name) / 'backups')
        write_common(self.folder)
        (self.folder / 'G00' / 'STGDAT01.BIN').write_bytes(self.first)
        (self.folder / 'G00' / 'STGDAT02.BIN').write_bytes(self.second)
        c = ps.CommonSave(self.folder / 'G00' / 'CMNDAT.BIN')
        for i in (ENTEI, LAPRAS):
            c.data[i * ps.VIL_SIZE + 1:i * ps.VIL_SIZE + 17] = b'\1' * 16
        c.data[c.L.home + ENTEI * ps.HOME_SIZE + 3] = 1                 # as in the report: an island, but no home
        px.set_home(c, LAPRAS, 2, SPOT, (1000, 41, 1000))
        (self.folder / 'G00' / 'CMNDAT.BIN').write_bytes(c.to_bytes())
        self.save = ps.SaveFolder(self.folder)

    def move(self, i, area, uid):
        s = self.save
        h = next(h for h in s.island_peek(area)[1] if h.uid == uid)
        px.move_resident(s.common, i, area, h, {}, i in s.missing())
        self.assertTrue(s.common.commit('move'))
        s.note_commit('c')

    def data(self, area):
        return pi.decode((self.folder / 'G00' / f'STGDAT0{area}.BIN').read_bytes())

    def write(self):
        self.save.write(in_place=True, backup_root=self.backups)
        return ps.SaveFolder(self.folder)

    def test_a_missing_resident_comes_back(self):
        s, before = self.save, self.data(1)
        self.assertEqual((s.missing(), s.arrivals(), s.edited), ({ENTEI}, {}, False))
        self.move(ENTEI, 1, OTHER)
        self.assertEqual((s.missing(), s.arrivals()), (set(), {1: [(ENTEI, (1010, 41, 1010))]}))
        after = self.write()
        self.assertEqual((after.missing(), after.arrivals()), (set(), {}))
        d, lay = self.data(1), pi.V300
        rows = [(lay.present + ENTEI * 261, 261), (lay.stand + ENTEI * 26, 26)]
        self.assertEqual([d[o:o + n] for o, n in rows],
                         [b'\1\0\1\1' + bytes(257), struct.pack('<5fHBBBB', -1350, 4100, -1350, 1, 0, ENTEI - 4, 100, 3, 1, 5)])
        same = bytearray(d)
        for o, n in rows:
            same[o:o + n] = before[o:o + n]
        self.assertTrue(same == before)                                 # nothing else on the island changed
        self.assertEqual((self.folder / 'G00' / 'STGDAT02.BIN').read_bytes(), self.second)

    def test_moving_to_another_island_lists_them_there(self):
        self.move(LAPRAS, 1, SPOT)
        self.assertIn('Moved Lapras into the', ' '.join(self.save.pending_changes()))
        after = self.write()
        self.assertIn(LAPRAS, after.island_peek(1)[0])
        self.assertNotIn(LAPRAS, after.missing())

    def test_undo_takes_the_move_back(self):
        self.move(LAPRAS, 1, SPOT)
        self.save.undo()
        self.assertEqual((self.save.edited, self.save.arrivals(), self.save.missing()), (False, {}, {ENTEI}))

    def test_an_open_island_keeps_its_other_edits(self):
        isl = self.save.islands[1] = pi.load(str(self.folder / 'G00' / 'STGDAT01.BIN'), 1)
        isl.set_cell(1000, 50, 1000, 3)
        isl.commit('block')
        self.save.note_commit(1)
        self.move(LAPRAS, 1, SPOT)
        after = self.write()
        self.assertIn(LAPRAS, after.island_peek(1)[0])
        self.assertEqual(pi.load(str(self.folder / 'G00' / 'STGDAT01.BIN'), 1).get_cell(1000, 50, 1000), 3)
        self.assertTrue(isl.d == self.data(1))

    def test_lost_by_an_older_version(self):
        c = ps.CommonSave(self.folder / 'G00' / 'CMNDAT.BIN')           # a home on island 1, but only island 2 lists them
        px.set_home(c, LAPRAS, 1, SPOT, (1000, 41, 1000))
        (self.folder / 'G00' / 'CMNDAT.BIN').write_bytes(c.to_bytes())
        self.save = ps.SaveFolder(self.folder)
        self.assertEqual(self.save.missing(), {ENTEI, LAPRAS})
        self.move(LAPRAS, 1, SPOT)                                      # the home they already have is a choice too
        self.assertIn(f'Brought Lapras back to {ps.AREA_NAMES[1]}', self.save.pending_changes())
        self.assertEqual(self.write().missing(), {ENTEI})

    def test_only_finished_empty_habitats_are_offered(self):
        s = self.save
        free = {a: [h.uid for h in px.empty_habitats(s.common, a, s.island_peek(a)[1])] for a in (1, 2)}
        self.assertEqual(free, {1: [SPOT, OTHER], 2: [OTHER]})
        self.assertEqual([h.uid for h in px.empty_habitats(s.common, 2, s.island_peek(2)[1], keep=LAPRAS)], [SPOT, OTHER])
        with self.assertRaises(ValueError):
            self.move(LAPRAS, 2, SPOT)                                  # lives there already
        s.common.rollback()

    def test_the_launcher_version(self):
        s = self.save

        def who(i):
            return next(r for r in pages.PAGES['residents'](s, {})['residents'] if r['id'] == i)
        self.assertEqual((who(ENTEI)['missing'], who(LAPRAS)['missing']), (True, False))
        shown = pages.PAGES['homes'](s, {'id': ENTEI})
        self.assertEqual({a['id']: [h['id'] for h in a['habitats']] for a in shown['areas']}, {1: [SPOT, OTHER], 2: [OTHER]})
        for bad in ({'area': 2, 'habitat': SPOT}, {'area': 1, 'habitat': UNFINISHED}, {'area': 9, 'habitat': SPOT}):    # taken, not finished, no island
            with self.assertRaises(ValueError):
                pages.run(s, 'home', {'id': ENTEI, **bad})
        self.assertFalse(s.edited)
        self.assertIn('Moved Entei into the', pages.run(s, 'home', {'id': ENTEI, 'area': 2, 'habitat': OTHER}))
        self.assertFalse(who(ENTEI)['missing'])
        s.undo()
        self.assertTrue(who(ENTEI)['missing'])
        s.redo()
        after = self.write()
        self.assertEqual((after.missing(), ENTEI in after.island_peek(2)[0]), (set(), True))

    def test_a_loaded_layout_keeps_who_is_there(self):
        isl = pi.load(str(self.folder / 'G00' / 'STGDAT02.BIN'), 2)
        isl.load_layout(edited(self.first, put(EEVEE)))
        isl.commit('layout')
        self.assertEqual(pi.residents_on(isl.d, isl.L), {LAPRAS, EEVEE})
        isl.undo()
        self.assertEqual(pi.residents_on(isl.d, isl.L), {LAPRAS})

    def test_game_2_0(self):
        old = pi.V201.version
        (self.folder / 'G00' / 'STGDAT01.BIN').write_bytes(edited(self.first, put(EEVEE), old))
        self.assertEqual(ps.SaveFolder(self.folder).island_peek(1)[0], {EEVEE})
        d = pi.decode((self.folder / 'G00' / 'STGDAT01.BIN').read_bytes())
        self.assertEqual((d[0x5AC34 + EEVEE * 261 + 3], struct.unpack_from('<H', d, 0xA07D4 + EEVEE * 26 + 20)[0]), (1, EEVEE - 4))

    def test_an_unreadable_island_is_left_out(self):
        (self.folder / 'G00' / 'STGDAT01.BIN').write_bytes(b'nothing')
        s = ps.SaveFolder(self.folder)
        self.assertEqual((s.island_peek(1), s.missing()), (None, set()))
        os.remove(self.folder / 'G00' / 'STGDAT01.BIN')
        self.assertIsNone(s.island_peek(1))


if __name__ == '__main__':
    unittest.main()
