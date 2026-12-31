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

import pokopia_extras as px
import pokopia_items as ps_items
import pokopia_save as ps
from gui import i18n
from tests.test_coop_worlds import write_common

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'launcher', 'backend'))
import pages  # noqa: E402
import session  # noqa: E402

# one example of every edit
ARGS = {
    'put': {'slots': [3, 4], 'item': 28, 'count': 5}, 'add_item': {'item': 28, 'count': 5, 'paint': [2, 0, 0]}, 'move_slot': {'from': 3, 'to': 9},
    'empty_slots': {'slots': [4]}, 'amount': {'slots': [9], 'count': 77}, 'paint_slots': None, 'sort_bag': {'by': 'id'}, 'duplicate': {'slots': [0]},
    'paste': {'at': 118, 'clip': [[28, 1, None], [28, 2, None]]}, 'preset': {'entries': [{'slot': 5, 'id': 28, 'count': 9}]},
    'rename': {'name': 'Someone'}, 'max_friends': {}, 'fill_stacks': {}, 'collect': {'kind': 'dex', 'ids': [1], 'half': True},
    'lock': {'kind': 'dex', 'ids': [1]}, 'collect_everything': {}, 'upgrade': {'id': next(iter(ps.UPGRADES)), 'on': True}, 'all_upgrades': {},
    'coins': {'coins': 5}, 'clothes': {'id': 2400}, 'move': {'id': 1}, 'extra': {'id': None, 'on': True}, 'wheel': {'slot': 0, 'id': 1},
    'emote': {'id': ps.PUBLIC_REACTIONS[0]}, 'all_emotes': {}, 'emote_wheel': {'slot': 0, 'id': ps.PUBLIC_REACTIONS[0]}, 'friendship': {'ids': [1], 'value': 50},
    'talked': {'ids': [1], 'on': True}, 'wear': None, 'undress': None, 'quest_done': {'ids': [1]}, 'quest_start': {'ids': [2]},
    'quest_reset': {'ids': [1, 2]}, 'flag': {'id': 15, 'on': True}, 'resident_values': {'id': 1, 'thanks': 7, 'gift': 2},
    'home': None}       # tests/test_resident_homes.py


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
        args = {'about_item': {'item': 28}, 'resident': {'id': self.i}, 'homes': {'id': self.i}, 'quest': {'ids': [1]}, 'accessories': {'id': self.i, 'slot': self.slots[0][0]} if self.slots else None}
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

    def test_the_bag(self):
        c = self.save.common

        def do(name, **a):
            return pages.run(self.save, name, a)
        dyeable = next(i for i in ps_items.browsable_ids() if ps_items.paint_parts(i) == 1)
        plain = next(i for i in ps_items.browsable_ids() if not ps_items.dyeable(i))
        do('preset', entries=[])
        do('put', slots=[2], item=dyeable, count=200, paint=[2, 3, 4])
        self.assertEqual((c.get_slot(2)[:2], c.get_paint(2)), ((dyeable, 200), (2, 0, 0)))     # only the parts it has
        do('put', slots=[2], item=dyeable, count=100, paint=[2, 3, 4], stack=True)             # dropped on its own kind: on top
        self.assertEqual(c.get_slot(2)[1], 255)
        with self.assertRaises(ValueError):
            do('put', slots=[2], item=dyeable, count=1, paint=[2, 0, 0], stack=True)
        do('add_item', item=plain, count=3, paint=[5, 5, 5])
        self.assertEqual((c.get_slot(0)[:2], c.get_paint(0)), ((plain, 3), (0, 0, 0)))
        do('move_slot', **{'from': 2, 'to': 7, 'copy': True})
        self.assertEqual((c.get_slot(7), c.get_slot(2)[0]), (c.get_slot(2), dyeable))
        do('paint_slots', slots=[0, 7], paint=[4, 4, 4])
        self.assertEqual((c.get_paint(0), c.get_paint(7)), ((0, 0, 0), (4, 0, 0)))
        with self.assertRaises(ValueError):
            do('paint_slots', slots=[0], paint=[4, 4, 4])
        do('amount', slots=[0, 7], by=1)
        self.assertEqual((c.get_slot(0)[1], c.get_slot(7)[1]), (4, 255))
        do('paste', at=ps.INV_COUNT - 1, clip=[[plain, 1, None], [plain, 2, None]])            # what does not fit is left out
        self.assertEqual(len(c.filled_slots()), 4)
        for bad in ({}, [1], [{'slot': 1}], [{'slot': 1, 'id': 9000, 'count': 1}]):
            with self.assertRaises(ValueError):
                do('preset', entries=bad)
        self.assertEqual(len(c.filled_slots()), 4)

    def test_kept_presets(self):
        wire = types.SimpleNamespace(message=lambda **m: None, data=None)
        with tempfile.TemporaryDirectory() as state:
            s = session.Session(wire, str(self.folder), state, '')
            self.addCleanup(s.close)
            s.do_keep_preset({'name': 'a/b: "x"'})
            kept = s.do_presets({})['presets']
            self.assertEqual([(p['name'], p['entries']) for p in kept], [('ab x', self.save.common.export_bag())])
            with self.assertRaises(ValueError):
                s.do_keep_preset({'name': ' ../ '})
            s.do_drop_preset({'name': 'ab x'})
            self.assertEqual(s.do_presets({})['presets'], [])

    def test_an_edit_that_fails_changes_nothing(self):
        before = bytes(self.save.common.data)
        with self.assertRaises(ValueError):
            pages.run(self.save, 'coins', {'coins': ps.COINS_MAX + 1})
        self.assertEqual((bytes(self.save.common.data), self.save.history()), (before, []))

    def test_change_lines(self):
        self.assertEqual(pages.change_lines(['Bag slot 3: empty -> 5', 'Move Surf: learned']),
                         [{'head': 'Bag slot 3', 'old': 'empty', 'new': '5'}, {'text': 'Move Surf: learned'}])

    def test_changes_on_an_island_are_translated(self):
        i18n.set_language('de', qt=False)
        head = i18n.tr('Bleak Beach')
        self.assertEqual(pages.change_lines(['Bleak Beach: Built a habitat: Campsite', 'Player name: Red -> Blue']),
                         [{'text': f'{head}: {i18n.tr("Built a habitat: Campsite")}'}, {'head': i18n.tr('Player name'), 'old': 'Red', 'new': 'Blue'}])

    def test_the_review_names_moved_residents(self):
        c = self.save.common
        i = c.villagers()[0]
        home = types.SimpleNamespace(uid=138, name='park bench', home=(5, 33, 6))
        home.finished = True
        self.save.island_peek = lambda area: (frozenset(), [home]) if area == 2 else None
        px.set_home(c, i, 2, home.uid, home.home)
        self.assertIn(f'Moved {ps.name_of(ps.VILLAGER_NAMES, i, "Resident")} into the park bench', self.save.pending_changes())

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

    def test_the_habitat_guide(self):
        out = pages.habitats(self.save, {})
        rows = out['pokemon']
        self.assertEqual([r['id'] for r in rows], [i for i, _ in ps.COLLECTION['dex']])
        self.assertEqual(sum(bool(r['habitats']) for r in rows), 381)
        by = {r['id']: r for r in rows}
        self.assertEqual([h['id'] for h in by[386]['habitats']], [274, 286, 292])   # Luvdisc, the most habitats
        self.assertEqual(by[386]['count'], '3 habitats')
        self.assertEqual(by[85]['habitats'], [])                                     # Ditto has no habitat
        self.assertEqual(by[85]['count'], 'No known habitat')
        pairs = 0
        for r in rows:
            hs = [h['id'] for h in r['habitats']]
            self.assertEqual(hs, ps.POKEMON_HABITATS.get(r['id'], []))
            self.assertEqual(len(hs), len(set(hs)))
            self.assertEqual(r['count'], f'{len(hs)} habitat{"s" if len(hs) != 1 else ""}' if hs else 'No known habitat')
            for h in r['habitats']:
                self.assertEqual(h['name'], i18n.tr(ps.HABITAT_NAMES[h['id']]))
                self.assertIn(h['find'], r['find'])
            pairs += len(hs)
        self.assertEqual(pairs, 526)

    def test_habitat_counts_are_translated(self):
        i18n.set_language('zh-Hans', qt=False)
        by = {r['id']: r for r in pages.habitats(self.save, {})['pokemon']}
        self.assertEqual(by[386]['count'], i18n.tr('3 habitats'))
        self.assertEqual(by[85]['count'], i18n.tr('No known habitat'))
        self.assertEqual(by[386]['habitats'][0]['name'], i18n.tr(ps.HABITAT_NAMES[274]))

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
