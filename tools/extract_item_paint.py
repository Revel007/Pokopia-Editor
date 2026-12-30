"""Build data/item_paint.bin from a RomFS dump: one byte per item ID.

    0           the item cannot be dyed
    low 4 bits  1-3: the item can be dyed and has that many paint parts
    high bits   which area of the model's paint mask part 1 covers, minus 1 (0 for most items)

Usage: py tools\\extract_item_paint.py ROMFS_DIR (game 3.0.0)

The game's own rule (2026-12-30, main+0xB1E8DC in 3.0.0: item ID -> number of paint parts + 1, 2 to 4 = can be dyed).
It goes by the item's category byte, and the u32 at +12 of its record:
    2 furniture and other objects   a variation; its part row's byte +70 is the number of paint parts plus one
    1 blocks                        a block ID; the block's row (16 bytes, u16 +8) names a part row, same byte
    5 accessories                   an accessory number; byte +57 of its row: 1 to 4 = one colour, else none
    anything else                   cannot be dyed
Until 2026-12-30 this file only had the objects, so accessories and blocks counted as "can't be dyed".

The part byte agrees with what was checked in game (plate 2 parts, sign none) and with the colour pairs in the game's 3D
models. The byte two before it (+68) is 1 to 3: the mask area part 1 goes to. Seen in game 2026-12-21: with 1 the parts
follow the mask's areas in order (plain chair, arched barrier), with 2 the first two change places (resort chair, iron
bed: part 1 is the cushion and the mattress), and 3 is for a few beds.
data/map_parts.bin (tools/extract_map_parts.py) must be current: placed objects of items without a category (1502-1504)
get their parts through it. Nothing is downloaded.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rom_tables as rt  # noqa: E402
from extract_catalog_tables import table, u16  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'item_paint.bin')
PAINT_AT, MAIN_AT = 70, 68          # in a part row
ACCESSORY_PAINT_AT = 57             # in an accessory's row
BLOCK, OBJECT, ACCESSORY = 1, 2, 5  # item categories


def main():
    if len(sys.argv) != 2 or not os.path.isfile(os.path.join(sys.argv[1], 'LI_C0_R.IDX')):
        sys.exit(__doc__)
    romfs = sys.argv[1]
    if rt.version(romfs) != '3.0.0':
        sys.exit('This needs a dump of game 3.0.0: the places of the paint bytes are only known there.')
    parts = table(romfs, 'parts', 4096, rt.PART_SIZE['3.0.0'])
    variations = table(romfs, 'variations', 4096, 16)
    blocks = table(romfs, 'blocks', 2048, 16)
    accessories = table(romfs, 'accessories', 100, 68)
    items, f = rt.items(romfs)

    def of_part(row):
        n = min(3, max(0, parts[row][PAINT_AT] - 1)) if 0 < row < 4096 else 0
        return n | max(0, min(2, parts[row][MAIN_AT] - 1)) << 4 if n else 0

    out = bytearray(len(items))
    for i, rec in enumerate(items):
        kind, ref = rec[f['category']], struct.unpack_from('<I', rec, 12)[0]
        if kind == OBJECT and 0 < ref < len(variations):
            out[i] = of_part(u16(variations[ref], 4))
        elif kind == BLOCK and 0 < ref < len(blocks):
            out[i] = of_part(u16(blocks[ref], 8))
        elif kind == ACCESSORY and 0 < ref & 0xFF < len(accessories):
            out[i] = 1 <= accessories[ref & 0xFF][ACCESSORY_PAINT_AT] <= 4
    with open(os.path.join(DATA, 'map_parts.bin'), 'rb') as f_:
        for row, item, *_ in struct.iter_unpack('<HHBBBB', f_.read()):
            if 0 < item < len(out) and not items[item][f['category']]:
                out[item] = max(out[item], of_part(row))
    with open(OUT, 'wb') as f:
        f.write(out)
    print(f'{len(out)} items -> {OUT}: {sum(1 for v in out if v)} dyeable; '
          + ', '.join(f'{n} part{"s" if n > 1 else ""}: {sum(v & 15 == n for v in out)}' for n in (1, 2, 3)))


if __name__ == '__main__':
    main()
