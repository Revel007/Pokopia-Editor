"""Recompia co-op worlds: each player's name, bag and coins come from players.txt and go back there. Made-up worlds only."""
import os
import struct
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pokopia_extras as px
import pokopia_save as ps
import pokopia_world as pw

L = ps.V300
ANN, BOB, NEW = 'a' * 32, 'b' * 32, 'c' * 32
EMPTY = bytes(650)


def bag(*stacks):
    return b''.join(struct.pack('<IB', i, n) for i, n in stacks).ljust(650, b'\0')


def line(uuid, name, seen, coins, slots, version=4):
    f = [uuid, '1', '1.000', '2.000', '3.000', '0.5000', '00' * 22, str(seen), str(coins), slots.hex() if slots is not None else '-']
    f += ['2'] if version >= 3 else []
    f += ['-'] if version >= 4 else []
    return '\t'.join(f + [name])


def write_common(folder, name=b'Owner'):
    raw = bytearray(L.size)
    raw[L.name:L.name + len(name)] = name
    raw[1:17] = b'\1' * 16                              # one resident
    comp = zlib.compress(bytes(raw), 1)
    head = bytearray(ps.HEADER_SIZE)
    struct.pack_into('<III', head, 0, ps.MAGIC, L.version, 0x40001)
    struct.pack_into('<I', head, 0x10, ps.HEADER_SIZE + len(comp))
    for slot in ('G00', 'B00'):
        (folder / slot).mkdir(parents=True, exist_ok=True)
        (folder / slot / 'CMNDAT.BIN').write_bytes(bytes(head) + comp + b'padding')


class CoopWorlds(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'org.pkp-recomp.launcher' / 'world-servers' / 'My World'
        self.folder = self.root / 'account' / ('7' * 32)
        write_common(self.folder)
        self.server = self.root / 'world-server'
        self.server.mkdir()
        (self.root / 'server.toml').write_text('port = 47620\n')
        (self.server / 'player-data.txt').write_text('points')
        self.players = self.server / 'players.txt'
        self.fill([line(ANN, 'Ann', 1000, 50, bag((3994, 7))), line(BOB, 'Bob', 2000, 90, bag((10, 1), (11, 2))),
                   line(NEW, 'New', 500, '-', None), 'a line nobody understands'])
        self.backups = str(self.base / 'backups')

    def fill(self, lines, version=4, end='\n'):
        self.players.write_bytes((end.join([f'recompia-world-players {version}', *lines]) + end).encode())

    def lines(self):
        return self.players.read_text(encoding='utf-8').split('\n')

    def test_shows_the_player_who_played_last(self):
        s = ps.SaveFolder(self.folder)
        self.assertEqual((s.world.name, s.player.uuid, s.common.player_name, s.common.coins), ('My World', BOB, 'Bob', 90))
        self.assertEqual([(e['id'], e['count']) for e in s.common.export_bag()], [(10, 1), (11, 2)])
        self.assertFalse(s.edited)
        self.assertEqual(ps.SaveFolder(self.folder, ANN).common.player_name, 'Ann')

    def test_own_edits_go_to_the_player_only(self):
        before, common = self.lines(), (self.folder / 'G00' / 'CMNDAT.BIN').read_bytes()
        s = ps.SaveFolder(self.folder, ANN)
        s.common.player_name = 'Zoë'
        s.common.coins = 1234
        s.common.set_slot(5, 3994, 9, (2, 0, 0))
        s.common.check()
        _, backup = s.write(in_place=True, backup_root=self.backups)
        after = self.lines()
        self.assertEqual((self.folder / 'G00' / 'CMNDAT.BIN').read_bytes(), common)
        self.assertEqual([n for n, (a, b) in enumerate(zip(before, after)) if a != b], [1])
        old, new = before[1].split('\t'), after[1].split('\t')
        self.assertEqual([n for n, (a, b) in enumerate(zip(old, new)) if a != b], [8, 9, 10, 12])
        self.assertEqual((new[8], new[10], new[12]), ('1234', '3', 'Zoë'))      # 3: the name counts as chosen now
        again = ps.SaveFolder(self.folder, ANN).common
        self.assertEqual((again.player_name, again.coins, again.get_slot(5)[:2], again.get_paint(5)), ('Zoë', 1234, (3994, 9), (2, 0, 0)))
        self.assertTrue(backup.endswith('_My World'))
        self.assertEqual(Path(backup, 'world-server', 'players.txt').read_text().split('\n'), before)

    def test_shared_edits_go_to_the_save_only(self):
        players = self.players.read_bytes()
        s = ps.SaveFolder(self.folder)
        s.common.set_friendship(0, 99)
        s.write(in_place=True, backup_root=self.backups)
        self.assertEqual(self.players.read_bytes(), players)
        c = ps.CommonSave(self.folder / 'G00' / 'CMNDAT.BIN')
        self.assertEqual((c.player_name, c.coins, c.export_bag(), c.get_villager(0)['friendship']), ('Owner', 0, [], 99))

    def test_undo(self):
        s = ps.SaveFolder(self.folder)
        s.common.coins = 5
        s.common.commit('coins')
        s.note_commit('c')
        s.undo()
        self.assertFalse(s.edited)
        self.assertEqual(s.common.coins, 90)

    def test_player_without_a_bag(self):
        s = ps.SaveFolder(self.folder, NEW)
        s.common.coins = 5
        self.assertRaises(ValueError, s.common.check)
        s.common.rollback()
        s.common.player_name = 'Newer'
        s.common.check()
        s.write(in_place=True, backup_root=self.backups)
        self.assertEqual(self.lines()[3].split('\t')[8:], ['-', '-', '3', '-', 'Newer'])

    def test_older_formats_and_line_ends(self):
        for version in (2, 3):
            self.fill([line(ANN, 'Ann', 1, 5, EMPTY, version)], version, '\r\n')
            s = ps.SaveFolder(self.folder)
            s.common.player_name, s.common.coins = 'Eve', 6
            s.write(in_place=True, backup_root=str(self.base / f'b{version}'))
            self.assertTrue(self.players.read_bytes().endswith(b'Eve\r\n'))
            p = pw.World.find(self.folder).players[0]
            self.assertEqual((p.name, p.coins, p.bag), ('Eve', 6, EMPTY))

    def test_unknown_format_is_left_alone(self):
        self.fill([line(ANN, 'Ann', 1, 5, EMPTY)], 9)
        s = ps.SaveFolder(self.folder)
        self.assertIsNone(s.player)
        s.common.player_name = 'X'
        self.assertRaises(ValueError, s.common.check)

    def test_world_never_started(self):
        self.players.unlink()
        s = ps.SaveFolder(self.folder)      # the server takes the character out of the save at the first start
        self.assertIsNone(s.player)
        s.common.player_name = 'Early'
        s.common.check()
        s.write(in_place=True, backup_root=self.backups)
        self.assertEqual(ps.CommonSave(self.folder / 'G00' / 'CMNDAT.BIN').player_name, 'Early')
        self.assertFalse(self.players.exists())
        (self.server / 'v2-bag.bin').write_bytes(b'x')      # except the bag of a first online co-op save
        s = ps.SaveFolder(self.folder)
        s.common.coins = 3
        self.assertRaises(ValueError, s.common.check)

    def test_changed_on_disk(self):
        s = ps.SaveFolder(self.folder)
        self.assertFalse(s.changed_on_disk())
        self.fill([line(ANN, 'Ann', 1, 5, EMPTY)])
        s.common.coins = 1
        self.assertTrue(s.changed_on_disk())
        self.assertRaises(ValueError, s.write, in_place=True, backup_root=self.backups)

    def test_backup_compare_and_restore(self):
        kept = px.create_backup(str(self.folder), self.backups)
        row = px.list_backups(self.backups)[0]
        self.assertEqual((row['player'], row['items']), ('Bob', 2))
        s = ps.SaveFolder(self.folder, ANN)
        self.assertEqual(ps.describe_changes(s.game_backup(), s.common), [])
        s.common.coins = 77
        s.write(in_place=True, backup_root=self.backups)
        s = ps.SaveFolder(self.folder, ANN)
        self.assertEqual(len(ps.describe_changes(s.other(kept), s.common)), 1)      # Ann's coins, not Bob's bag
        px.restore_backup(kept, str(self.folder), self.backups)
        self.assertEqual(ps.SaveFolder(self.folder, ANN).common.coins, 50)
        self.assertFalse((self.folder / 'world-server').exists())
        solo = self.base / 'solo'
        write_common(solo)
        self.assertRaises(ValueError, px.restore_backup, kept, str(solo), self.backups)
        self.assertEqual(ps.CommonSave(solo / 'G00' / 'CMNDAT.BIN').player_name, 'Owner')

    def test_save_a_copy(self):
        (self.server / 'server.log').write_text('log')
        (self.server / 'backups' / 'x').mkdir(parents=True)
        before = self.players.read_bytes()
        s = ps.SaveFolder(self.folder)
        s.common.coins = 8
        target, _ = s.write(out_folder=str(self.base / 'out'))
        self.assertEqual(self.players.read_bytes(), before)
        self.assertEqual(ps.SaveFolder(target).common.coins, 8)
        self.assertEqual(sorted(os.listdir(self.base / 'out' / 'world-server')), ['player-data.txt', 'players.txt'])
        self.assertRaises(ValueError, s.write, out_folder=str(self.root / 'inside'))

    def test_found_but_never_opened_by_itself(self):
        solo = self.base / 'recompia' / 'save' / 'account' / 'me'
        write_common(solo)
        os.utime(solo / 'G00' / 'CMNDAT.BIN', (1, 1))
        (self.folder.parent / ('7' * 32 + '.work.1.1') / 'G00').mkdir(parents=True)
        with patch.object(px, '_data_bases', lambda: [str(self.base)]), patch.object(px, 'portable_roots', lambda: []), \
                patch.object(px, 'recompia_dirs', lambda: [str(self.base / 'recompia')]), \
                patch.object(px, 'REMEMBERED_SAVES', [str(self.folder)]), patch.object(px, 'HIDDEN_SAVES', []):
            rows = px.find_saves()
            self.assertEqual([(r['emulator'], r['profile'], r['coop']) for r in rows],
                             [('Co-op', 'My World', True), ('Recompia', 'me', False)])
            self.assertEqual(px.default_save('recompia'), str(solo))
            self.assertEqual(px.default_save('emulator'), str(solo))
            self.assertEqual([r['folder'] for r in px.find_saves([str(self.root)], defaults=False)], [str(self.folder)])


if __name__ == '__main__':
    unittest.main()
