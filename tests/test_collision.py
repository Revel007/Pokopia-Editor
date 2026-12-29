"""Copies are as solid as what they were copied from (issue 25: the step in front of a copied house was not).

    python -m unittest tests.test_collision -v
"""
import os
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pokopia_blueprint as pbp
import pokopia_island as pi
import pokopia_records as pr
from gui.maprender import walk_kind
from tests.test_launcher_map import made_island

STEP, SMALL_STEP, DOOR, CURTAIN, PLATTER, RUG = 93, 91, 553, 3212, 575, 1206
SOLID, LOOSE = 6, 4


class Collision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blob = made_island()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, 'STGDAT01.BIN')
        with open(path, 'wb') as f:
            f.write(self.blob)
        self.isl = pi.load(path, 1)
        x, z = next((x, z) for z in range(self.isl.z0 + 8, self.isl.z0 + self.isl.height) for x in range(self.isl.x0 + 8, self.isl.x0 + 24)
                    if self.isl.column(x, z))
        self.at = x, self.isl.column(x, z)[2] + 12, z          # up in the air, where nothing is in the way

    def put(self, var, kind, flags=0, dx=0, by_editor=False):
        """An object as the game writes it: these cells carry no "placed by the player" flag."""
        x, y, z = self.at
        h = self.isl._append(var, x + dx, y, z, 0, kind, flags, pr.REGISTERED if pr.kind_of(var)[1] else 0)
        cell = pi.OBJECT | (pi.PLAYER if by_editor or flags & 2 else 0)
        for wx, wy, wz, *_ in self.isl._cells_of(var, x + dx, y, z, 0):
            self.isl.set_cell(wx, wy, wz, cell)
        self.isl._read_objects()
        return h

    def copies(self, h):
        """The object as Duplicate makes it and as a pasted blueprint has it."""
        o = self.isl.by_handle[h]
        a = self.isl.duplicate_objects([h], 0, 0, dy=6)[0]
        state = pbp.capture(self.isl, [h], blocks=False).objects[0]
        b = self.isl.add_object(o.var, o.x, o.y + 12, o.z, o.dir, state=(state['kind'], state['flags'], state['extra']), tpl=state['cells'])
        self.isl.commit('copies')
        return [self.isl.by_handle[i] for i in (a, b)]

    def test_the_step_of_a_house(self):
        for i, var in enumerate(pi.HOUSE_STEPS):
            self.assertTrue(pi.solid(var), var)
            for o in self.copies(self.put(var, SOLID, dx=3 * i)):
                self.assertEqual(o.kind, SOLID, var)
                self.assertEqual(walk_kind(o), 'on')

    def test_the_shape_decides_for_new_objects(self):
        x, y, z = self.at
        for i, (var, kind) in enumerate(((STEP, SOLID), (RUG, LOOSE), (DOOR, SOLID))):
            h = self.isl.add_object(var, x + 3 * i, y, z, 0)
            self.assertEqual(self.isl.by_handle[h].kind, kind, var)

    def test_a_copy_is_like_its_original(self):
        for i, (var, kind, flags) in enumerate(((DOOR, LOOSE, 129), (DOOR, SOLID, 0), (CURTAIN, SOLID, 0), (CURTAIN, LOOSE, 131),
                                                (PLATTER, LOOSE, 2))):
            for o in self.copies(self.put(var, kind, flags, dx=2 * i)):
                self.assertEqual((o.kind, o.flags), (kind, flags), (var, flags))

    def test_a_new_house_has_its_step(self):
        x, y, z = self.at
        spots = {357: (SMALL_STEP, ((2, 1), (1, -2), (-2, -1), (-1, 2))),         # cottage, facing south, east, north, west
                 1214: (STEP, ((3, 1), (1, -3), (-3, -1), (-1, 3)))}              # imperial house; all as in real islands
        room = patch.object(pr.Records, '_build_room')          # the made-up island has no space for rooms
        room.start()
        self.addCleanup(room.stop)
        for var, (step, places) in spots.items():
            for d, (dx, dz) in enumerate(places):
                h = self.isl.add_object(var, x + 12, y, z + 12, d)
                got = [(o.var, o.x, o.y, o.z, o.dir, o.kind) for o in self.isl.objects if o.var in pi.HOUSE_STEPS]
                self.assertEqual(got, [(step, x + 12 + dx, y, z + 12 + dz, d, SOLID)], (var, d))
                self.isl.rollback()
                self.assertNotIn(h, self.isl.by_handle)

    def test_a_house_needs_room_for_its_step(self):
        x, y, z = self.at
        self.isl.add_object(RUG, x + 15, y, z + 13, 0)
        self.isl.commit('rug')
        self.assertIsNone(self.isl.blocked(1214, x + 12, y, z + 12, 0))
        self.assertIn('overlap', self.isl.no_place(1214, x + 12, y, z + 12, 0))
        with self.assertRaises(pi.EditError):
            self.isl.add_object(1214, x + 12, y, z + 12, 0)

    def test_a_new_door_is_closed(self):
        self.put(DOOR, LOOSE, 129)
        x, y, z = self.at
        h = self.isl.add_object(DOOR, x + 3, y, z, 0)
        o = self.isl.by_handle[h]
        self.assertEqual((o.kind, o.flags & pi.OPEN), (SOLID, 0))

    def test_copies_of_older_versions_are_mended(self):
        before = self.isl.needs_repair()
        bad = self.put(STEP, LOOSE, by_editor=True)
        left = [self.put(DOOR, LOOSE, 129, dx=4, by_editor=True), self.put(RUG, LOOSE, dx=6, by_editor=True)]
        self.assertEqual(self.isl.needs_repair(), before + 1)
        self.assertGreaterEqual(self.isl.repair(), 1)
        self.isl.commit('Repaired')
        self.assertEqual(self.isl.by_handle[bad].kind, SOLID)
        self.assertEqual([self.isl.by_handle[h].kind for h in left], [LOOSE, LOOSE])
        self.assertEqual(self.isl.needs_repair(), 0)


if __name__ == '__main__':
    unittest.main()
