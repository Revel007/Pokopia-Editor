"""What the pages of the launcher version show, and what their buttons do. No Qt: plain data for launcher/web, made from the
same save code as the editor's window, with its texts (so the translations in data/lang fit).

A page asks with `ask(save, what, args)`; an edit is one entry of EDITS: function(common save, args) -> (label, work); those
marked `whole` get the save folder instead. The
label names the undo step; work changes the save and may raise ValueError, which takes the whole edit back.
"""
import json
import os
import sys

import pokopia_extras as px
import pokopia_items as pi
import pokopia_save as ps
from gui import i18n
from gui.i18n import tr

OPEN = (ps.QUEST_UNLOCKED, ps.QUEST_ACTIVE)
# kind: title, what completing all / some of it is called, what "half" is called
KINDS = {'dex': ('Pokédex', 'Register all', 'Register', 'Mark seen'),
         'habitat': ('Habitats', 'Mark all built', 'Mark built', 'Mark discovered'),
         'recipe': ('Crafting', 'Learn all', 'Learn', ''), 'cooking': ('Cooking', 'Learn all', 'Learn', ''),
         'frame': ('Photo frames', 'Unlock all', 'Unlock', ''), 'filter': ('Photo filters', 'Unlock all', 'Unlock', ''),
         'item': ('Item list', 'Mark all obtained', 'Mark obtained', ''),
         'record': ('Human Records', 'Collect all', 'Collect', ''),
         'artifact': ('Ancient Artifacts', 'Collect all', 'Collect', ''),
         'photoop': ('Highlight Reel', 'Complete all', 'Complete', '')}
_icons = None


def icons():
    global _icons
    if _icons is None:
        _icons = px.Icons()
    return _icons


def picture(path):
    """A picture file of data/ as the page asks for it, or None."""
    return os.path.relpath(path, px.DATA).replace(os.sep, '/') if path else None


def item_picture(i):
    return picture(icons().item_path(i, fallback=False)) if i else None


def face(i):
    """A resident's picture without the empty space around it. The trimmed copies are made in the program's own folder, beside
    the pictures from the player's game files; from source there is none and the picture stays as it is."""
    path = icons().villager_path(i)
    if not path or not getattr(sys, 'frozen', False):
        return picture(path)
    small = os.path.join(px.DATA, 'icons', 'faces', os.path.basename(path))
    if not os.path.isfile(small):
        try:
            im = px.Image.open(path).convert('RGBA')
            os.makedirs(os.path.dirname(small), exist_ok=True)
            im.crop(im.getchannel('A').getbbox()).save(small + '.new', 'PNG')
            os.replace(small + '.new', small)
        except OSError:
            return picture(path)
    return picture(small)


def when(t):
    return t.isoformat(timespec='minutes') if t else None


def move_name(i):
    return ps.name_of(ps.SKILL_NAMES, i, 'Move')


def emote_name(i):
    return ps.name_of(ps.REACTION_NAMES, i, 'Emote')


def quest_title(q):
    return ps.quest_name(q) or f'Quest {q}'


def state_text(st):
    return ps.QUEST_STATES.get(st, f'State {st}')


def change_lines(lines):
    """[{head, old, new}] or [{text}]: lines such as "Bag slot 3: empty -> Leaf x5", in the player's language."""
    out = []
    for ln in lines:
        ln = i18n.tr_change(ln)
        head, sep, tail = ln.partition(': ')
        if not sep:
            head, sep, tail = ln.partition('：')
        old, arrow, new = tail.partition(' -> ')
        out.append({'head': tr(head), 'old': old, 'new': new} if sep and arrow else {'text': ln})
    return out


# ---------------------------------------------------------------- pages
def overview(save, a):
    c = save.common
    vs = [c.get_villager(i) for i in c.villagers()]
    maxed = sum(v['friendship'] >= ps.FRIENDSHIP_MAX for v in vs)
    filled = c.filled_slots()
    moves = sum(c.skill(i)[1] for i in ps.PUBLIC_SKILLS)
    extras = sum(c.extra(k) for k in ps.EXTRAS)
    emotes = c.emote_ids()
    learned = sum(c.reaction_learned(i) for i in emotes)
    clothes = [e for e in ps.OUTFITS + ps.HAIRSTYLES if c.knows('wardrobe', e[0])]
    have = sum(c.wardrobe_available(i) for i, _ in clothes)
    areas = [tr(ps.name_of(ps.AREA_NAMES, n, 'Area')) for n in save.stage_files()]
    pt = c.play_seconds

    def tile(name, page, value, note, part=None):
        return {'name': tr(name), 'page': page, 'value': value, 'note': tr(note), 'part': part}
    import datetime
    return {
        'name': c.player_name, 'face': face(78), 'version': c.L.game, 'folder': save.folder,
        'saved': when(datetime.datetime.fromtimestamp(os.path.getmtime(c.path))),
        'tiles': [tile('Residents', 'residents', len(vs), f'{maxed} at max friendship', maxed / len(vs) if vs else 0),
                  tile('Bag', 'bag', len(filled), f'of {ps.INV_COUNT} slots filled', len(filled) / ps.INV_COUNT),
                  tile('Moves', 'moves', moves, f'of {len(ps.PUBLIC_SKILLS)} learned · {extras} of {len(ps.EXTRAS)} extras',
                       moves / len(ps.PUBLIC_SKILLS)),
                  tile('Emotes', 'moves', learned, f'of {len(emotes)} learned', learned / len(emotes)),
                  tile('Wardrobe', 'wardrobe', have, f'of {len(clothes)} outfits & hairstyles', have / len(clothes)),
                  tile('Islands', 'map', len(areas), ', '.join(areas)),
                  tile('Play time', None, ps.fmt_playtime(pt) if pt is not None else '-', 'read from the save')],
        'quick': {'friends': maxed < len(vs), 'emotes': learned < len(emotes),
                  'wardrobe': len(c.wardrobe_unlocked()) < len(c.wardrobe_ids()),
                  'stacks': any(c.get_slot(s)[1] < 99 for s in filled)},
        'friends_text': tr(f'Max friendship for everyone ({ps.FRIENDSHIP_MAX})'),
        'history': [tr(h) for h in save.history()], 'previous': os.path.isfile(os.path.join(save.folder, 'B00', 'CMNDAT.BIN'))}


def collection_name(kind, i):
    return dict(ps.COLLECTION[kind])[i]


def hidden_pokemon(c, kind, ids=None):
    """Registered Pokémon still shown as "?" on discovered habitats' pages (older editor versions left them)."""
    if kind == 'habitat':
        return c.reveal_habitat_pokemon(habitats=ids, apply=False)
    return c.reveal_habitat_pokemon(slots=ids, apply=False) if kind == 'dex' else 0


def collection(save, a):
    c, kind = save.common, a.get('kind') if a.get('kind') in KINDS else 'dex'
    kinds = [{'id': k, 'name': tr(v[0]), 'total': len(c.entries(k)), 'have': c.collection_count(k)} for k, v in KINDS.items()]
    _, half, full = ps.COLLECTION_INFO[kind]
    title, do_all, do_some, do_half = KINDS[kind]

    def pic(i):
        if kind == 'dex':
            r = ps.DEX_RESIDENT[i] if i < len(ps.DEX_RESIDENT) else 0
            return face(r) if r else None
        return item_picture(ps.collection_item(kind, i))
    return {
        'kinds': kinds, 'kind': kind, 'title': tr(title), 'numbered': kind in ('dex', 'habitat'),
        'states': ['–', tr(half) if half else '', tr(full)], 'lockable': kind in ps.CommonSave.LOCKABLE,
        'all': tr(do_all), 'some': tr(do_some), 'half': tr(do_half), 'hidden': hidden_pokemon(c, kind),
        'entries': [{'id': i, 'name': tr(n), 'find': i18n.hay(n), 'state': c.collection_state(kind, i), 'picture': pic(i)}
                    for i, n in c.entries(kind)],
        'upgrades': [{'id': k, 'name': tr(ps.UPGRADES[k][0]), 'on': c.upgrade(k)} for k in c.upgrade_keys()],
        'coins': c.coins, 'coins_max': ps.COINS_MAX}


_recipes_by_habitat = None


def _habitat_recipes():
    """habitat number -> the recipe row that builds it, from the same file the Island Map uses."""
    global _recipes_by_habitat
    if _recipes_by_habitat is None:
        try:
            with open(os.path.join(px.DATA, 'habitat_recipes.json'), encoding='utf-8') as f:
                _recipes_by_habitat = {r.get('type'): r for r in json.load(f)}
        except (OSError, ValueError):
            _recipes_by_habitat = {}
    return _recipes_by_habitat


def _recipe_needs(r):
    """What building a habitat places, worded as the Island Map words it."""
    out = []
    for p in r.get('parts', ()):
        if p['kind'] == 'item':
            exact = ps.item_name(p['item']).lower() == p['label'].lower()
            out.append(f'{p["count"]} × {ps.item_name(p["item"])}' + ('' if exact else f' (for "{p["label"]}")'))
        elif p['kind'] == 'liquid':
            out.append(f'{p["count"]} × {p["label"].lower()} (dug into the ground)')
    return out


def habitats(save, a):
    """Every Pokédex entry with the habitats its Pokémon can appear in, from the game's own hint table."""
    dex = dict(ps.COLLECTION['dex'])
    recipes = _habitat_recipes()

    def mon(slot):
        resident = ps.DEX_RESIDENT[slot] if slot < len(ps.DEX_RESIDENT) else 0
        return {'id': slot, 'number': f'#{slot:03}', 'name': tr(dex.get(slot, '')), 'picture': face(resident) if resident else None}

    def details(h):
        r = recipes.get(h)
        return {'id': h, 'number': f'#{h:03}', 'name': tr(ps.HABITAT_NAMES[h]), 'find': i18n.hay(ps.HABITAT_NAMES[h]),
                'pokemon': [mon(s) for s in ps.HABITAT_POKEMON.get(h, ())],
                'needs': [tr(n) for n in _recipe_needs(r)] if r else [],
                'notes': [tr(p['note']) for p in r.get('parts', ()) if p['kind'] == 'note'] if r else [],
                'recipe': str(r['dex']) if r else None}

    made = {}
    out = []
    for i, name in ps.COLLECTION['dex']:
        hs = [h for h in ps.POKEMON_HABITATS.get(i, []) if h < len(ps.HABITAT_NAMES) and ps.HABITAT_NAMES[h].strip()]
        r = ps.DEX_RESIDENT[i] if i < len(ps.DEX_RESIDENT) else 0
        for h in hs:
            made.setdefault(h, details(h))
        row = {'id': i, 'number': f'#{i:03}', 'name': tr(name), 'find': i18n.hay(name), 'picture': face(r) if r else None,
               'habitats': [made[h] for h in hs]}
        row['count'] = tr(f'{len(hs)} habitat{"s" if len(hs) != 1 else ""}') if hs else tr('No known habitat')
        row['find'] = '\n'.join([row['find'], *(h['find'] for h in row['habitats'])])
        out.append(row)
    return {'pokemon': out}


def wardrobe(save, a):
    c = save.common

    def group(key, title, entries, kind):
        rows = [(n, i, name) for n, (i, name) in enumerate(entries) if c.knows('wardrobe', i)]
        have = sum(c.wardrobe_available(i) for _, i, _ in rows)
        return {'key': key, 'title': tr(title), 'all': tr(f'Unlock all {title.lower()}'), 'have': have, 'total': len(rows),
                'note': tr(f'{have} of {len(rows)} available'),
                'entries': [{'id': i, 'name': tr(name), 'on': c.wardrobe_available(i), 'fixed': i in ps.WARDROBE_DEFAULTS,
                             'tag': tr(ps.TAG_LABEL.get(ps.item_tag(i), '')) if i else '',
                             'picture': picture(icons().wardrobe_path(kind, name))} for _, i, name in rows]}
    n, total = len(c.wardrobe_unlocked()), len(c.wardrobe_ids())
    return {'groups': [group('outfits', 'Outfits', ps.OUTFITS, 'outfit'), group('hair', 'Hairstyles', ps.HAIRSTYLES, 'hair')],
            'have': n, 'total': total, 'note': tr(f'{n} of {total} unlocked')}


def moves(save, a):
    c = save.common

    def move(i):
        used, on = c.skill(i)
        return {'id': i, 'name': tr(move_name(i)), 'on': on, 'wheel': i in ps.WHEEL_SKILLS, 'picture': picture(icons().skill_path(i)),
                'note': tr(f'used {used:,}×' if used else 'never used') if on else tr('not learned · click to learn')}
    emotes = c.emote_ids()
    learned = [i for i in emotes if c.reaction_learned(i)]
    return {'moves': [move(i) for i in ps.PUBLIC_SKILLS],
            'extras': [{'id': k, 'name': tr(v[0]), 'on': c.extra(k), 'why': '' if c.extra(k) else tr(c.extra_blocker(k) or '')}
                       for k, v in ps.EXTRAS.items()],
            'wheel': list(c.wheel()), 'emote_wheel': list(c.reaction_wheel()),
            'emotes': [{'id': i, 'name': tr(emote_name(i)), 'on': i in learned, 'picture': picture(icons().reaction_path(i))}
                       for i in ps.PUBLIC_REACTIONS if i in emotes],
            'emotes_note': f'{len(learned)} ' + tr(f'of {len(emotes)} learned')}


def residents(save, a):
    c, out, missing = save.common, [], save.missing()
    for i in c.villagers():
        v = c.get_villager(i)
        out.append({'missing': i in missing, 'id': i, 'name': tr(v['name']), 'find': i18n.hay(v['name']), 'picture': face(i), 'friendship': v['friendship'],
                    'thanks': v['thank_points'], 'gift': v['present_level'], 'waiting': bool(v['waiting_present']),
                    'home': tr(v['home_area_name']) if v['home_area_name'] else '', 'area': v['home_area'] if v['home_type'] else -1,
                    'met': when(v['met']), 'tag': tr(ps.TAG_LABEL.get(ps.villager_tag(i), ''))})
    return {'residents': out, 'max': ps.FRIENDSHIP_MAX,
            'areas': [{'id': n, 'name': tr(ps.name_of(ps.AREA_NAMES, n, 'Area'))} for n in save.stage_files()]}


def resident(save, a):
    c, i = save.common, a['id']
    v = c.get_villager(i)
    slots = []
    for k, part in c.accessory_slots(i):
        n, _ = c.accessory(i, k)
        slots.append({'slot': k, 'part': tr(ps.body_part_name(part)), 'worn': n, 'name': tr(ps.accessory_name(n)) if n else '',
                      'picture': item_picture(ps.ACCESSORIES[n][0]) if n in ps.ACCESSORIES else None})
    return {'id': i, 'house': v['home_type'] not in (px.HOME_NONE, px.HOME_HABITAT), 'talked': bool(v['name_talk_done']), 'slots': slots, 'place': list(v['home_xyz']) if v['home_xyz'] else None,
            'met_playtime': ps.fmt_playtime(v['met_playtime']) if v['met_playtime'] is not None else ''}


def homes(save, a):
    """The empty habitats resident `id` can move into, by island."""
    i, name = a['id'], ps.name_of(ps.VILLAGER_NAMES, a['id'], 'Resident')
    t, uid, area = px.home_of(save.common, i)
    return {'title': tr(f'A home for {name}'), 'area': area, 'none': [tr(s) for s in px.home_notes(None)],
            'areas': [{'id': n, 'name': tr(ps.name_of(ps.AREA_NAMES, n, 'Area')), 'notes': [tr(s) for s in px.home_notes(living)],
                       'habitats': [{'id': h.uid, 'name': tr(h.name), 'find': i18n.hay(h.name), 'at': list(h.home),
                                     'own': (t, uid, area) == (px.HOME_HABITAT, h.uid, n)} for h in free]}
                      for n, (free, living) in px.home_choices(save, i).items()]}


def accessories(save, a):
    c = save.common
    return {'choices': [{'id': n, 'name': tr(ps.accessory_name(n)), 'find': i18n.hay(ps.accessory_name(n)),
                         'picture': item_picture(ps.ACCESSORIES[n][0])} for n in c.accessory_choices(a['id'], a['slot'])]}


def quests(save, a):
    c, mine = save.common, save.common.quest_ids()
    names = [n for _, _, n in ps.QUEST_AREAS]

    def area(q):
        return next((n for n, (lo, hi, _) in enumerate(ps.QUEST_AREAS) if lo <= q <= hi), None)

    def hay(q):
        return i18n.hay(' '.join((ps.quest_name(q), ps.quest_area(q), ps.quest_type(q), ps.quest_summary(q),
                                  ' '.join(ps.describe_effect(k, v) for k, v in ps.quest_effects(q) if k != 'other'))))
    rows = [{'id': q, 'area': area(q), 'state': c.quest_state(q), 'name': tr(quest_title(q)), 'named': bool(ps.quest_name(q)),
             'type': tr(ps.quest_type(q)), 'gives': tr(ps.quest_summary(q) or ''), 'find': hay(q)} for q in sorted(mine)]
    return {'areas': [tr(n) for n in names], 'quests': [r for r in rows if r['area'] is not None],
            'states': {st: tr(t) for st, t in ps.QUEST_STATES.items()}, 'done': ps.QUEST_DONE, 'open': list(OPEN),
            'new': ps.QUEST_NOT_STARTED}


def quest(save, a):
    """What completing these quests here gives, and what only the game can do."""
    c, ids = save.common, a['ids']
    states = [c.quest_state(q) for q in ids]
    gives, flags, left = [], [], 0
    for q, st in zip(ids, states):
        if st == ps.QUEST_DONE:
            continue
        for k, v in (ps.quest_effects(q, 'start') if st < ps.QUEST_ACTIVE else []) + ps.quest_effects(q):
            if k == 'move' and v in ps.PUBLIC_SKILLS:
                gives.insert(0, tr('Learn ' + ps.name_of(ps.SKILL_NAMES, v, 'move')))
            elif k == 'recipe':
                gives.append(tr(ps.describe_effect(k, v)))
            elif k in ('flag', 'unflag'):
                label = ps.KNOWN_FLAGS.get(v)
                flags.append(tr(f'Story flag {v} {"on" if k == "flag" else "off"}' + (f' ({label})' if label else '')))
            else:
                left += 1
    was = {q: c.quest_state_saved(q) for q in ids}
    note = {'player': 'Name mapped by a player, may be off.', '': 'The game files give this step no title.'}
    return {'gives': list(dict.fromkeys(gives + flags)), 'all_done': all(s == ps.QUEST_DONE for s in states),
            'left': tr(f'{left} step{"s" if left != 1 else ""} only the game can do (move-ins, buildings, scenes)  ·  '
                       f'Completing here skips {"it" if left == 1 else "them"}') if left else '',
            'note': tr(note.get(ps.quest_name_source(ids[0]), '')) if len(ids) == 1 else '',
            'changed': tr(f'Changed here from {state_text(was[ids[0]]).lower()}: save to keep it, or Undo.')
            if len(ids) == 1 and was[ids[0]] != states[0] else ''}


def advanced(save, a):
    c = save.common
    flags = []
    for i in range(1, ps.FLAG_COUNT):
        label, group, source = ps.FLAG_INFO.get(i, ('', f'Unused by the game ({ps.FLAG_UNUSED_FROM}–{ps.FLAG_COUNT - 1})' if i >= ps.FLAG_UNUSED_FROM else 'Not identified yet', ''))
        flags.append({'id': i, 'name': tr(label), 'group': tr(group), 'source': tr(ps.FLAG_SOURCES[source][0]) if source else '',
                      'on': bool(c.get_flag(i)), 'unused': i >= ps.FLAG_UNUSED_FROM, 'find': i18n.hay(f'{label} {group}')})
    order = {tr(g): n for n, g in enumerate(ps.FLAG_GROUPS)}
    flags.sort(key=lambda f: (order.get(f['group'], 99), f['id']))
    used = [f for f in flags if not f['unused']]
    known, on = sum(bool(f['name']) for f in used), sum(f['on'] for f in used)
    return {'filters': {'known': tr(f'With a description ({known})'), 'on': tr(f'Switched on ({on})'), 'all': tr(f'All used ({len(used)})')},
            'unused': tr(f'Show unused {ps.FLAG_UNUSED_FROM}–{ps.FLAG_COUNT - 1}'), 'flags': flags, 'residents': [{'id': i, 'name': tr(ps.name_of(ps.VILLAGER_NAMES, i, 'Resident')),
                                           'thanks': c.get_villager(i)['thank_points'], 'gift': c.get_villager(i)['present_level']}
                                          for i in c.villagers()]}


def compare(save, a):
    old = save.game_backup()
    if old is None:
        raise ValueError('This save has no readable B00 slot.')
    return {'lines': change_lines(ps.describe_changes(old, save.common))}


def review(save, a):
    return {'lines': change_lines(save.pending_changes())}


def items(save, a):
    """Every item of the game version, once per save: the lists of the bag and of the map's Items tool."""
    c = save.common
    ids = [i for i in pi.browsable_ids() if c.knows('item', i)]
    # a slot may hold an item the list does not show
    ids += sorted({c.get_slot(s)[0] for s in c.filled_slots()} - set(ids))
    return {'categories': [{'id': k, 'name': f'{glyph}  {tr(label)}'} for k, label, _, glyph in pi.CATEGORIES],
            'items': [{'id': i, 'name': tr(ps.item_name(i)), 'find': f'{i18n.hay(ps.item_name(i))} #{i}', 'category': pi.category(i),
                       'picture': item_picture(i), 'glyph': pi.CAT_GLYPH[pi.category(i)], 'first': pi.is_first_of_name(i),
                       'same': pi.duplicate_count(i), 'tag': tr(ps.TAG_LABEL.get(ps.item_tag(i), '')), 'kind': ps.item_tag(i) or '',
                       'parts': (pi.paint_parts(i) or 3) if pi.dyeable(i) else 0, 'note': tr(pi.note(i))} for i in ids],
            'colours': colours(), 'dlc': ps.TAG_DLC}


def colours():
    return [{'id': 0, 'name': tr('Own colour (no paint)'), 'colour': None}] + \
        [{'id': v, 'name': tr(n.capitalize()), 'colour': col} for v, (n, col) in ps.PAINT_COLORS.items()]


def bag(save, a):
    c = save.common
    return {'slots': [[i, n, list(ps.unpack_paint(raw)) if raw & ps.PAINT_BITS else None]
                      for i, n, raw in (c.get_slot(s) for s in range(ps.INV_COUNT))],
            'main': ps.INV_MAIN, 'filled': tr(f'{len(c.filled_slots())} / {ps.INV_COUNT} filled'),
            'obtained': sorted(c.catalog_items())}


def slot_name(s):
    return f'Slot {s}' if s < ps.INV_MAIN else f'Second bar {s - ps.INV_MAIN + 1}'


def about_item(save, a):
    """{slot} or {item}: the title and the lines about it."""
    c, s = save.common, a.get('slot')
    i, n, raw = c.get_slot(s) if s is not None else (a['item'], 0, 0)
    if not i:
        return {'title': tr(f'{slot_name(s)}: empty'), 'lines': [tr('Drag an item here, or choose one above and press Put.')]}
    dye, parts = pi.dyeable(i), pi.parts_text(pi.paint_parts(i) or None).lower()
    if s is not None:
        paint = ps.describe_paint(ps.unpack_paint(raw))
        facts = [slot_name(s), f'Item ID {i}', pi.CAT_LABEL[pi.category(i)]]
        colour = f'Dyed {paint} · {parts}' if paint and dye else f'Dyeable · own colour · {parts}' if dye else 'Can’t be dyed'
    else:
        size, have = pi.placeable(i), sum(c.get_slot(k)[1] for k in c.filled_slots() if c.get_slot(k)[0] == i)
        facts = [f'ID {i}', pi.CAT_LABEL[pi.category(i)], f'{size[0]} × {size[2]} blocks, {size[1]} high' if size else 'not placeable',
                 'in your catalog' if c.catalog_state(i) else 'not in your catalog yet'] + ([f'{have} in your bag'] if have else [])
        colour = f'Dyeable · {parts}' if dye else 'Can’t be dyed'
    note, tag = pi.note(i), ps.item_tag(i)
    lines = [' · '.join(tr(f) for f in facts), tr(colour)] + ([tr(note)] if note else []) + ([tr(ps.TAG_LONG[tag])] if tag else [])
    return {'title': tr(ps.item_name(i)) + (f'  ×{n}' if n else ''), 'lines': lines}


PAGES = {'bag': bag, 'items': items, 'about_item': about_item, 'overview': overview, 'collection': collection, 'habitats': habitats, 'wardrobe': wardrobe, 'moves': moves, 'residents': residents,
         'resident': resident, 'accessories': accessories, 'homes': homes, 'quests': quests, 'quest': quest, 'advanced': advanced,
         'compare': compare, 'review': review}


# ---------------------------------------------------------------- edits
EDITS = {}


def edit(f):
    EDITS[f.__name__] = f
    return f


def whole(f):
    """An edit that has to know the islands: gets the save folder instead of the common save."""
    f.whole = True
    return edit(f)


def _each(ids, work):
    return lambda: [work(i) for i in ids]


@edit
def rename(c, a):
    return 'Rename player', lambda: setattr(c, 'player_name', str(a['name']))


@edit
def max_friends(c, a):
    low = [i for i in c.villagers() if c.get_villager(i)['friendship'] < ps.FRIENDSHIP_MAX]
    return f'Max friendship for {len(low)} residents', _each(low, lambda i: c.set_friendship(i, ps.FRIENDSHIP_MAX))


@edit
def fill_stacks(c, a):
    low = [s for s in c.filled_slots() if c.get_slot(s)[1] < 99]
    return f'{len(low)} bag stacks to 99', _each(low, lambda s: c.set_count(s, 99))


def _slots(ids):
    return f'{len(ids)} slot{"s" if len(ids) != 1 else ""}'


def item_label(i, paint=None):
    p = ps.describe_paint(paint or ())
    return f'{ps.item_name(i)} ({p})' if p else ps.item_name(i)


def _filled(c, a):
    ids = [s for s in a['slots'] if c.get_slot(s)[0]]
    if not ids:
        raise ValueError('Select at least one filled slot.')
    return ids


def _new_item(a):
    i = int(a['item'])
    return i, int(a['count']), pi.paint_for(i, a.get('paint') or (0, 0, 0))


@edit
def put(c, a):
    """{slots, item, count, paint}; stack: more of the same goes on top"""
    (i, n, paint), ids = _new_item(a), a['slots']
    if a.get('stack') and len(ids) == 1 and c.get_slot(ids[0])[0] == i and c.get_paint(ids[0]) == paint:
        now = c.get_slot(ids[0])[1]
        if now >= 255:
            raise ValueError(f'{item_label(i, paint)} is already a full stack (255).')
        return f'{item_label(i, paint)} stack {now} → {min(255, now + n)}', lambda: c.set_count(ids[0], min(255, now + n))
    name = item_label(i, paint)
    label = f'{name} ×{n} into slot {ids[0]}' if len(ids) == 1 and a.get('stack') else f'{name} ×{n} into {_slots(ids)}'
    return label, _each(ids, lambda s: c.set_slot(s, i, n, paint))


@edit
def add_item(c, a):
    i, n, paint = _new_item(a)
    return f'Add {item_label(i, paint)} ×{n}', lambda: c.add_item(i, n, paint)


@edit
def move_slot(c, a):
    """{from, to, copy}"""
    src, dst = a['from'], a['to']
    if a.get('copy'):
        i, n, _ = c.get_slot(src)
        paint = c.get_paint(src)
        return f'Copy slot {src} to {dst}', lambda: c.set_slot(dst, i, n, paint)
    return f'Swap slots {src} and {dst}', lambda: c.swap_slots(src, dst)


@edit
def empty_slots(c, a):
    ids = _filled(c, a)
    return f'Remove {_slots(ids)} from the bag', _each(ids, lambda s: c.set_slot(s, 0, 0))


@edit
def amount(c, a):
    """{slots or None for all filled, count or by}"""
    ids = c.filled_slots() if a.get('slots') is None else _filled(c, a)
    if a.get('by'):
        d = 1 if a['by'] > 0 else -1
        return f'Amount {"+" if d > 0 else "−"}1 for {_slots(ids)}', _each(ids, lambda s: c.set_count(s, max(1, min(255, c.get_slot(s)[1] + d))))
    n = int(a['count'])
    return f'All stacks to {n}' if a.get('slots') is None else f'Amount {n} for {_slots(ids)}', _each(ids, lambda s: c.set_count(s, n))


@edit
def paint_slots(c, a):
    ids = [s for s in _filled(c, a) if pi.dyeable(c.get_slot(s)[0])]
    if not ids:
        raise ValueError('None of the selected items can be dyed.')
    new = {s: pi.paint_for(c.get_slot(s)[0], a['paint']) for s in ids}
    return f'Paint {_slots(ids)} {ps.describe_paint(new[ids[0]]) or "own colour"}', _each(ids, lambda s: c.set_paint(s, *new[s]))


@edit
def sort_bag(c, a):
    if a['by'] == 'id':
        return 'Sort bag by ID', c.sort_main
    return 'Sort bag by name', lambda: c.sort_main(i18n.sort_key)


@edit
def duplicate(c, a):
    ids = _filled(c, a)
    return f'Copy {_slots(ids)} into empty slots', _each(ids, lambda s: c.add_item(*c.get_slot(s)[:2], c.get_paint(s)))


@edit
def paste(c, a):
    """{at, clip: [[item, count, paint]]}"""
    pairs = list(zip(range(a['at'], ps.INV_COUNT), a['clip']))
    return f'Paste {_slots(pairs)} at slot {a["at"]}', _each(pairs, lambda p: c.set_slot(p[0], p[1][0], p[1][1], tuple(p[1][2] or (0, 0, 0))))


@edit
def preset(c, a):
    """{entries}: the whole bag, as export_bag writes it"""
    entries = a['entries']
    if not isinstance(entries, list) or not all(isinstance(e, dict) and {'slot', 'id', 'count'} <= e.keys() and c.knows('item', int(e['id']))
                                                for e in entries):
        raise ValueError(f'Cannot read preset: {"not a bag preset"}')
    return f'Load bag preset ({len(entries)} items)', lambda: c.import_bag(entries)


@edit
def collect(c, a):
    """{kind, ids or None for all, half}"""
    kind, ids = a['kind'], a.get('ids')
    if ids is None:
        return f'Complete {ps.COLLECTION_INFO[kind][0]}', lambda: c.unlock_collection(kind)
    what = collection_name(kind, ids[0]) if len(ids) == 1 else f'{len(ids)} entries'
    half = bool(a.get('half'))
    return f'{KINDS[kind][3 if half else 2]}: {what}', lambda: c.unlock_collection(kind, ids, half)


@edit
def lock(c, a):
    kind, ids = a['kind'], a['ids']
    what = collection_name(kind, ids[0]) if len(ids) == 1 else f'{len(ids)} entries'
    return f'Lock: {what}', lambda: c.lock_collection(kind, ids)


@edit
def collect_everything(c, a):
    return 'Unlock everything', _each(ps.COLLECTION, c.unlock_collection)


@edit
def upgrade(c, a):
    return f'{ps.UPGRADES[a["id"]][0]}: {"on" if a["on"] else "off"}', lambda: c.set_upgrade(a['id'], bool(a['on']))


@edit
def all_upgrades(c, a):
    return 'Switch all upgrades on', _each(c.upgrade_keys(), c.set_upgrade)


@edit
def coins(c, a):
    n = int(a['coins'])
    return f'Life Coins: {n:,}', lambda: setattr(c, 'coins', n)


@edit
def clothes(c, a):
    """{ids, name} or {} for everything"""
    kinds = {i: f'{n} {k}' for k, e in (('outfit', ps.OUTFITS), ('hairstyle', ps.HAIRSTYLES)) for i, n in e if i}
    if a.get('group'):
        title, entries = {'outfits': ('outfits', ps.OUTFITS), 'hair': ('hairstyles', ps.HAIRSTYLES)}[a['group']]
        return f'Unlock all {title}', lambda: c.unlock_wardrobe([i for i, _ in entries if i and c.knows('wardrobe', i)])
    i = a.get('id')
    if i is None:
        return 'Unlock all outfits & hairstyles', c.unlock_wardrobe
    if c.wardrobe_owned(i):
        return f'Remove {kinds[i]}', lambda: c.lock_wardrobe([i])
    return f'Unlock {kinds[i]}', lambda: c.unlock_wardrobe([i])


@edit
def move(c, a):
    i = a['id']
    if c.skill(i)[1]:
        return f'Unlearn {move_name(i)}', lambda: c.forget_skill(i)
    return f'Learn {move_name(i)}', lambda: c.learn_skill(i)


@edit
def extra(c, a):
    return f'{ps.EXTRAS[a["id"]][0]} {"on" if a["on"] else "off"}', lambda: c.set_extra(a['id'], bool(a['on']))


@edit
def wheel(c, a):
    k, i = a['slot'], a['id']
    return f'Move wheel slot {k + 1}: {move_name(i) if i else "empty"}', lambda: c.set_skill_slot(k, i)


@edit
def emote(c, a):
    i = a['id']
    if c.reaction_learned(i):
        return f'Unlearn emote {emote_name(i)}', lambda: c.forget_reaction(i)
    return f'Learn emote {emote_name(i)}', lambda: c.learn_reaction(i)


@edit
def all_emotes(c, a):
    return 'Learn all emotes', _each(c.emote_ids(), c.learn_reaction)


@edit
def emote_wheel(c, a):
    k, i = a['slot'], a['id']
    return f'Emote wheel slot {k + 1}: {emote_name(i) if i else "empty"}', lambda: c.set_reaction_slot(k, i)


@edit
def friendship(c, a):
    ids, n = a['ids'], max(0, min(ps.FRIENDSHIP_MAX, int(a['value'])))
    who = c.get_villager(ids[0])['name'] if len(ids) == 1 else f'{len(ids)} residents'
    return f'{who}: friendship {n}', _each(ids, lambda i: c.set_friendship(i, n))


@edit
def talked(c, a):
    ids, on = a['ids'], bool(a['on'])
    return f'Name conversation {"done" if on else "not done"}' + (f' ({len(ids)} residents)' if len(ids) > 1 else ''), \
        _each(ids, lambda i: c.set_name_talk_done(i, on))


@whole
def home(save, a):
    i, area = a['id'], a['area']
    h = next((h for h in px.home_choices(save, i).get(area, ((),))[0] if h.uid == a['habitat']), None)
    if h is None:
        raise ValueError(px.home_notes(None)[0])
    missing = i in save.missing()
    return f'Moved {ps.name_of(ps.VILLAGER_NAMES, i, "Resident")} into the {h.name}', lambda: px.move_resident(save.common, i, area, h, {}, missing)


@edit
def wear(c, a):
    i, k, n = a['id'], a['slot'], a['wear']
    part = ps.body_part_name(dict(c.accessory_slots(i))[k])
    return f'{c.get_villager(i)["name"]}: {part.lower()} accessory {ps.accessory_name(n) if n else "nothing"}', \
        lambda: c.set_accessory(i, k, n)


@edit
def undress(c, a):
    i = a['id']
    return f'{c.get_villager(i)["name"]}: accessories off', _each([k for k, _ in c.accessory_slots(i)], lambda k: c.set_accessory(i, k, 0))


def _quests(ids):
    return f'quest {ids[0]} ({quest_title(ids[0])})' if len(ids) == 1 else f'{len(ids)} quests'


@edit
def quest_done(c, a):
    return f'Complete {_quests(a["ids"])}', _each(a['ids'], lambda q: c.complete_quest(q, bool(a.get('rewards', True))))


@edit
def quest_start(c, a):
    return f'Mark {_quests(a["ids"])} in progress', _each(a['ids'], c.start_quest)


@edit
def quest_reset(c, a):
    return f'Mark {_quests(a["ids"])} not started', _each(a['ids'], lambda q: c.set_quest_state(q, ps.QUEST_NOT_STARTED))


@edit
def flag(c, a):
    return f'Flag {a["id"]} {"on" if a["on"] else "off"}', lambda: c.set_flag(a['id'], bool(a['on']))


@edit
def resident_values(c, a):
    i, t, g = a['id'], int(a['thanks']), int(a['gift'])

    def work():
        c.set_thank_points(i, t)
        c.set_present_level(i, g)
    return f'{ps.name_of(ps.VILLAGER_NAMES, i, "Resident")}: thank points {t}, gift level {g}', work


def run(save, name, a):
    """Does one edit as an undo step. Returns its label, or None when nothing changed; ValueError: taken back."""
    c = save.common
    make = EDITS[name]
    label, work = make(save if hasattr(make, 'whole') else c, a)
    try:
        work()
        c.check()
    except Exception:
        c.rollback()
        raise
    if not c.commit(label):
        return None
    save.note_commit('c')
    return label
