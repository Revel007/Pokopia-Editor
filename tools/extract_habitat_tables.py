"""Build the habitat data from your own Pokopia RomFS dump (nothing is downloaded).

Usage: py tools\\extract_habitat_tables.py ROMFS_DIR

Writes:
  data/habitat_pokemon.json  {habitat: [Pokédex slot, ...]}: the Pokémon that can come to each habitat
  data/habitat_groups.json   {group: {"name": ..., "variations": [...]}}: what counts for "Seat (any)" and the rest
  data/habitat_recipes.json  what each habitat needs, rebuilt from the game's own table (liquids and notes the
                             table does not hold are kept from the file)

Own findings (2026-12-15, game 2.0.1 code and both dumps):
- Habitat pieces: entry habitat_items, 2048 x 16 bytes: u16 piece, u16 0, u16 habitat, u16 picture size, u16 kind
  (high byte 1 = an object variation, 3 = a group; low byte = content pack), 3 x u16, u16 shown (0 = not needed).
- Groups: entry habitat_groups, u16 variation, u16 0x100 | group. A variation can be in several groups.
  Group names: text entry habitat_group_names, entry g = group g.
  Entries 71 and up are the names of liquids and places, not of groups.
- Rules: entry habitat_rules, 1250 x 24 bytes, what the game really checks (2.0.1 main+0x9AE760): u16 piece, u16 +6
  the rule's own habitat number, u16 +8 the row number of the piece it stands on, u8 +16 how many, u8 +17 kind (1 variation, 2 another habitat, 3 group, 5 liquid,
  6 place), u8 +19 state (1 = switched on: lit, powered, with food on it), u8 +21 set (one of the sets is enough).
- Spawns: entry habitat_spawns, 2048 x 40 bytes: u16 +4 Pokémon table row, u16 +10 habitat. The Pokémon table's u16
  +18 is the creature (Pokédex table row), whose u16 +40 is the Pokédex slot. The game's SetHabitatHintsAll
  (2.0.1 main+0xA97360) walks the same chain.
"""
import json
import os
import re
import struct
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rom_tables as rt  # noqa: E402
from build_habitat_recipes import OUT as RECIPES, placeable, ps, px  # noqa: E402
from extract_item_tags import read_entry  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
VARIATION, GROUP = 1, 3
NAMED = 71                       # groups with a name of their own
# groups the game's text table leaves without a name
UNNAMED = {34: 'Table (large)', 41: 'Table (any)'}

# pieces that only count in one arrangement: {habitat: [(variation, x, z, direction, 1 = a block above the ground)]}. The
# barrier closes over the track on its left (seven real ones). The bones of a fossil join up as in LINKDATA 1059 (3.0.0:
# u16 variation, u8 fossil, s8 x y z from the body); most heads belong a block higher, on the pedestal.
JOINED = {'railroad crossing': [(2880, 0, 0, 0, 0), (2877, 1, 0, 0, 0)],
          'headbutt fossil display': [(755, 0, 0, 0, 0), (3103, 1, 0, 0, 0), (3104, 2, 0, 0, 0), (3102, 0, 0, 0, 1)],
          'tundra fossil display': [(755, 0, 0, 0, 0), (3042, 1, 0, 0, 0), (2811, 0, 0, 0, 1), (3043, 2, 0, 0, 1)],
          'despot fossil display': [(755, 0, 0, 0, 0), (755, 0, 1, 0, 0), (3039, 1, 1, 0, 0), (3040, 2, 1, 0, 0),
                                    (2810, 0, 1, 0, 1), (3041, 3, 1, 0, 1)],
          'wing fossil display': [(755, 0, 2, 0, 0), (3051, 1, 2, 0, 0), (3052, 2, 2, 0, 0), (3048, 0, 2, 0, 1),
                                  (3049, 1, 1, 0, 1), (3050, 1, 4, 0, 1)]}
# a fishing rod is only cast with the water behind it
JOINED |= {f'{w} fishing spot': [(2380, 0, 1, 0, 0), (1391, 1, 1, 0, 0)] for w in ('ocean', 'marsh', 'hot-spring', 'magma')}
JOINED['fishing pond'] = JOINED['ocean fishing spot']
# members of a group to use: {group: variation} or {(habitat, group): variation}. The seat is one that is no "Seat (any)",
# else the game takes the table and one bench for a Tantalizing dining set.
PICK = {44: 853, 21: 2330, ('dinner table surprise', 10): 236}


def rows(romfs, name, size):
    t = read_entry(romfs, rt.entry(romfs, name))
    n = struct.unpack_from('<I', t)[0]
    return [t[rt.HEADER + i * size:rt.HEADER + (i + 1) * size] for i in range(n)]


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def group_names(romfs):
    t = read_entry(romfs, rt.entry(romfs, 'habitat_group_names'))
    n = struct.unpack_from('<I', t)[0]
    out = {}
    for g in range(min(n, NAMED)):
        field = rt.HEADER + g * 8
        if field + 4 > len(t):
            break
        start = field + struct.unpack_from('<I', t, field)[0]
        if not 0 <= start < len(t):
            continue
        text = t[start:t.index(b'\0', start)].decode('utf-8')
        m = re.search(r'\$iname\((\d+)\)', text)
        if m:
            text = ps.item_name(int(m.group(1)))
        text = re.sub(r'<[^<>]*>', '', text).strip()
        if text:
            out[g] = text
    return out


def fit(p, below, parts, groups, usable):
    """Pick other members of the groups when the piece on top is a tall one, when it is bigger than what it stands on, or
    when that is a piece the habitat needs as itself too (a step stool is also a table)."""
    def choose(part, good):
        var = next((v for v in groups.get(part.get('group'), ()) if v in usable and good(*px.map_part(v)[2:5])), None)
        if var:
            part['var'], part['item'] = var, px.map_part(var)[1]
    taken = [q['var'] for q in parts if q is not below and q.get('var')]
    if px.map_part(p['var'])[3] > 1:
        choose(p, lambda w, h, d: (w, h, d) == (1, 1, 1))
    w, _, d = px.map_part(p['var'])[2:5]
    size = px.map_part(below['var'])
    if below['var'] in taken or size[2] < w or size[4] < d:
        choose(below, lambda bw, bh, bd: bh == 1 and bw >= w and bd >= d)
    p['top_of'] = below['var']


def main():
    if len(sys.argv) != 2 or not os.path.isfile(os.path.join(sys.argv[1], 'LI_C0_R.IDX')):
        sys.exit(__doc__)
    romfs = sys.argv[1]
    print('Game', rt.version(romfs))

    # ---- Pokémon per habitat
    pokemon = rows(romfs, 'pokemon', 48)
    slot_of = {u16(r, 24): u16(r, 40) for r in rows(romfs, 'dex', 104) if u16(r, 40)}
    hab_pokemon = defaultdict(list)
    for r in rows(romfs, 'habitat_spawns', 40):
        row, habitat = u16(r, 4), u16(r, 10)
        if not (0 < row < len(pokemon) and 0 < habitat < 512):
            continue
        slot = slot_of.get(u16(pokemon[row], 18))
        if slot and slot not in hab_pokemon[habitat]:
            hab_pokemon[habitat].append(slot)
    with open(os.path.join(DATA, 'habitat_pokemon.json'), 'w', encoding='utf-8') as f:
        json.dump({h: sorted(v) for h, v in sorted(hab_pokemon.items())}, f, separators=(',', ':'))
    print(f'{len(hab_pokemon)} habitats with Pokémon')

    # ---- groups
    names = group_names(romfs)
    groups = defaultdict(list)
    for r in rows(romfs, 'habitat_groups', 4):
        var, kind = u16(r, 0), u16(r, 2)
        if var and kind >> 8 == 1 and var not in groups[kind & 0xFF]:
            groups[kind & 0xFF].append(var)
    with open(os.path.join(DATA, 'habitat_groups.json'), 'w', encoding='utf-8') as f:
        json.dump({g: dict(name=names.get(g) or UNNAMED.get(g, ''), variations=v) for g, v in sorted(groups.items())}, f,
                  ensure_ascii=False, separators=(',', ':'))
    print(f'{len(groups)} groups, {sum(1 for g in groups if g in names)} named')

    # ---- pieces that only count while they are on
    on, rules = set(), defaultdict(list)
    for i, r in enumerate(rows(romfs, 'habitat_rules', 24)):
        if r[19] == 1:
            on.add((r[17], u16(r, 0)))
        if u16(r, 0) and u16(r, 6):
            rules[u16(r, 6), r[21]].append((i, r))

    def stands_on(pieces):
        """{piece: the piece it has to stand on}, from the rule with the same pieces."""
        for rule in rules.values():
            have = Counter()
            for _, r in rule:
                if r[17] in (VARIATION, GROUP):
                    have[r[17], u16(r, 0)] += r[16]
            if have == pieces:
                row = {i: (r[17], u16(r, 0)) for i, r in rule}
                return {(r[17], u16(r, 0)): row[u16(r, 8)] for _, r in rule if u16(r, 8) in row}
        return {}

    # ---- recipes
    need = defaultdict(list)
    for r in rows(romfs, 'habitat_items', 16):
        piece, _, habitat, _, kind, _, _, shown = struct.unpack('<8H', r)
        if piece and habitat and shown:
            need[habitat].append((kind >> 8, piece))
    with open(RECIPES, encoding='utf-8') as f:
        old = {r['type']: r for r in json.load(f) if r.get('type')}
    table = placeable()
    placeable_vars = {var for _, var in table.values()}
    out, changed = [], 0
    for habitat in sorted(set(need) | set(old)):
        prev = old.get(habitat)
        if habitat not in need:
            out.append(prev)
            continue
        prev_items = [p for p in prev['parts'] if p['kind'] == 'item'] if prev else []
        parts, under, var_of = [], stands_on(Counter(need[habitat])), {}
        for (kind, piece), count in Counter(need[habitat]).items():
            if kind == VARIATION:
                m = px.map_part(piece)
                if m and m[1]:
                    parts.append(dict(kind='item', label=ps.item_name(m[1]), count=count, item=m[1], var=piece))
                    var_of[kind, piece] = piece
                    if (kind, piece) in on:
                        parts[-1]['on'] = 1
                else:
                    parts.append(dict(kind='note', label='', count=count, note='the editor cannot place this one'))
                continue
            members = groups.get(piece, [])
            # keep the old choice when the game accepts it, else the first member the editor can place
            keep = next((p for p in prev_items if p.get('var') in members), None)
            can = [v for v in members if v in placeable_vars] + [v for v in members if (px.map_part(v) or (0, 0))[1]]
            pick = PICK.get((ps.HABITAT_NAMES[habitat].lower(), piece), PICK.get(piece))
            var = pick if pick in members else keep['var'] if keep else next(iter(can), None)
            label = names.get(piece) or UNNAMED.get(piece)
            if not label:
                label = keep['label'] if keep else f'{ps.item_name(px.map_part(var)[1])} or similar' if var else ''
            elif re.fullmatch(r'[a-z].*', label) and '(' not in label:
                label += ' (any colour)'
            if var is None:
                parts.append(dict(kind='note', label=label, count=count, note='the editor cannot place this one'))
                continue
            p = dict(kind='item', label=label, count=count, item=px.map_part(var)[1], var=var, group=piece)
            if keep and keep['label'].lower() == 'plated food':
                p['label'] = 'Plated food'
            var_of[kind, piece] = var
            if (kind, piece) in on:
                p['on'] = 1
            parts.append(p)
        for p in parts:
            key = next((k for k in under if var_of.get(k) == p.get('var')), None)
            if key and under[key] in var_of:
                p['top_of'] = var_of[under[key]]
        for p in [p for p in parts if p.get('top_of')]:
            below = next(q for q in parts if q.get('var') == p['top_of'] and q is not p and
                         (q.get('group') or sum(x.get('var') == q['var'] for x in parts) == 1))
            fit(p, below, parts, groups, placeable_vars)
        if prev:
            parts += [p for p in prev['parts'] if p['kind'] in ('liquid', 'note') and 'cannot' not in p.get('note', '')]
        name = ps.HABITAT_NAMES[habitat] if habitat < len(ps.HABITAT_NAMES) else ''
        if not prev and not name.strip():
            continue
        r = dict(name=prev['name'] if prev else name[0].upper() + name[1:],
                 dex=prev['dex'] if prev else f'G{habitat:03}', type=habitat, parts=parts)
        if r['name'] == 'Marine shop' and not any(p['kind'] == 'note' for p in parts):
            parts.append(dict(kind='note', label='', count=1, note='put the tables in water (in the game)'))
        if r['name'].lower() in JOINED:
            r['joined'] = JOINED[r['name'].lower()]
            if r['joined'][0][0] == 2380:
                r['pool'] = [(0, 0)]
        before = sorted((p.get('var'), p['count']) for p in prev['parts'] if p['kind'] == 'item') if prev else None
        if before != sorted((p.get('var'), p['count']) for p in parts if p['kind'] == 'item'):
            changed += 1
            print(f'{r["dex"]} {r["name"]}: ' + '; '.join(
                f'{p["count"]} x {ps.item_name(p["item"]) if "item" in p else p.get("note", p["label"])}'
                + (f' [{p["label"]}]' if p.get('group') else '') for p in parts))
        out.append(r)
    out += [r for t, r in old.items() if t not in {x['type'] for x in out}]
    with open(RECIPES, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    print(f'{len(out)} recipes, {changed} changed')


if __name__ == '__main__':
    main()
