"""The launcher version's pages and edits (launcher/backend/pages.py), on a made-up save.

    python -m unittest tests.test_launcher_pages -v
"""
import json
import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

import pokopia_save as ps
from gui import i18n
from tests.test_coop_worlds import write_common

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'launcher', 'backend'))
import pages  # noqa: E402
import session  # noqa: E402

# one example of every edit
ARGS = {
    'rename': {'name': 'Someone'}, 'max_friends': {}, 'fill_stacks': {}, 'collect': {'kind': 'dex', 'ids': [1], 'half': True},
    'lock': {'kind': 'dex', 'ids': [1]}, 'collect_everything': {}, 'upgrade': {'id': next(iter(ps.UPGRADES)), 'on': True}, 'all_upgrades': {},
    'coins': {'coins': 5}, 'clothes': {'id': 2400}, 'move': {'id': 1}, 'extra': {'id': None, 'on': True}, 'wheel': {'slot': 0, 'id': 1},
    'emote': {'id': ps.PUBLIC_REACTIONS[0]}, 'all_emotes': {}, 'emote_wheel': {'slot': 0, 'id': ps.PUBLIC_REACTIONS[0]}, 'friendship': {'ids': [1], 'value': 50},
    'talked': {'ids': [1], 'on': True}, 'wear': None, 'undress': None, 'quest_done': {'ids': [1]}, 'quest_start': {'ids': [2]},
    'quest_reset': {'ids': [1, 2]}, 'flag': {'id': 15, 'on': True}, 'resident_values': {'id': 1, 'thanks': 7, 'gift': 2}}


class PageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(i18n.set_language, 'en', False)
        self.folder = Path(tmp.name) / 'save'
        write_common(self.folder)
        self.save = ps.SaveFolder(str(self.folder))
        i = self.save.common.villagers()[0]
        for a in ('friendship', 'talked'):
            ARGS[a]['ids'] = [i]
        ARGS['resident_values']['id'] = i
        slots = self.save.common.accessory_slots(i)
        if slots:
            ARGS['wear'] = {'id': i, 'slot': slots[0][0], 'wear': self.save.common.accessory_choices(i, slots[0][0])[0]}
            ARGS['undress'] = {'id': i}
        self.i, self.slots = i, slots

    def test_every_page_in_every_language(self):
        args = {'resident': {'id': self.i}, 'quest': {'ids': [1]}, 'accessories': {'id': self.i, 'slot': self.slots[0][0]} if self.slots else None}
        for code, _ in i18n.available():
            i18n.set_language(code, qt=False)
            for name, page in pages.PAGES.items():
                if name in args and args[name] is None:
                    continue
                json.dumps(page(self.save, args.get(name, {})))

    def test_every_edit_is_one_undo_step(self):
        self.assertEqual(ARGS.keys(), pages.EDITS.keys())
        c = self.save.common
        for name, a in ARGS.items():
            if a is None:
                continue
            if name == 'extra':
                a = {'id': next(k for k in ps.EXTRAS if not c.extra(k) and not c.extra_blocker(k)), 'on': True}
            before, steps = bytes(c.data), len(self.save.history())
            label = pages.run(self.save, name, a)
            changed = bytes(c.data) != before
            self.assertEqual(changed, label is not None, name)
            if changed:
                self.assertEqual(len(self.save.history()), steps + 1, name)
                self.save.undo()
                self.assertEqual(bytes(c.data), before, name)
                self.save.redo()

    def test_an_edit_that_fails_changes_nothing(self):
        before = bytes(self.save.common.data)
        with self.assertRaises(ValueError):
            pages.run(self.save, 'coins', {'coins': ps.COINS_MAX + 1})
        self.assertEqual((bytes(self.save.common.data), self.save.history()), (before, []))

    def test_change_lines(self):
        self.assertEqual(pages.change_lines(['Bag slot 3: empty -> 5', 'Move Surf: learned']),
                         [{'head': 'Bag slot 3', 'old': 'empty', 'new': '5'}, {'text': 'Move Surf: learned'}])

    def test_saving_keeps_a_copy_and_reads_the_save_again(self):
        sent = []
        wire = types.SimpleNamespace(message=lambda **m: sent.append(m), data=None)
        state = self.folder.parent / 'state'
        state.mkdir()
        s = session.Session(wire, str(self.folder), str(state), '')
        self.addCleanup(s.close)

        def ask(what, **args):
            s.on({'t': 'ask', 'id': len(sent), 'what': what, 'args': args})
            return sent[-1]
        copies = iter(range(100))
        real = ps.pw.backup_name
        self.addCleanup(setattr, ps.pw, 'backup_name', real)
        ps.pw.backup_name = lambda f: f'{real(f)}_{next(copies):02}'      # several savings within one second
        self.assertIn('error', ask('save'))
        for n in range(1, session.BACKUPS + 3):
            self.assertEqual(ask('edit', do='coins', args={'coins': n})['data']['edits'], 1)
            os.makedirs(state / 'backups', exist_ok=True)
            os.makedirs(state / 'backups' / f'auto_2000010{n}_000000', exist_ok=True)    # older copies
            saved = ask('save')
            self.assertNotIn('error', saved)
            self.assertFalse(saved['data']['edited'])
        self.assertEqual(ps.SaveFolder(str(self.folder)).common.coins, session.BACKUPS + 2)
        self.assertLessEqual(len(os.listdir(state / 'backups')), session.BACKUPS)
        self.assertEqual([m['edited'] for m in sent if m['t'] == 'edited'][-2:], [True, False])
        self.assertIn('error', ask('nothing like this'))

    def test_pages_ask_only_for_what_there_is(self):
        web = Path(ROOT, 'launcher', 'web')
        js = ''.join(p.read_text(encoding='utf-8') for p in web.glob('*.js') if p.name != 'shaders.js')
        quick = (web / 'overview.js').read_text(encoding='utf-8').split('const QUICK = ')[1].split('];')[0]
        edits = set(re.findall(r"app\.edit\('(\w+)'", js)) | set(re.findall(r"\['\w+', '(\w+)'", quick)) | {'wheel', 'emote_wheel'}
        self.assertEqual(edits - pages.EDITS.keys(), set())
        self.assertEqual(pages.EDITS.keys() - edits, set())
        asks = set(re.findall(r"\bask\('(\w+)'", js))
        self.assertEqual({a for a in asks if a not in pages.PAGES and not hasattr(session.Session, 'do_' + a)}, set())


if __name__ == '__main__':
    unittest.main()
