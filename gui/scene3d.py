"""What both 3D views need besides the meshes (gui/mesh3d.py), without Qt: gui/view3d.py draws it with Qt, and
launcher/web/map3d.js draws it in the Recompia launcher.

The look-up table is a 2048 x 4 RGBA picture:
  row 0   per block id: its first texture layer (r + g * 256), its paint blend (b: 0 dark, 100 mid, 200 light block),
          a: 255 when it takes paint
  rows 1, 2   shallow and deep colour of each liquid
  row 3   the game's shades of each paint colour: column n the middle shade, 32 + n the deep one
"""
import pokopia_island as pi
from gui import maprender as mr
from gui import mesh3d as m3

LAYERS = 3 * 256            # texture array: top, side, bottom for up to 255 block kinds (slot 0 = plain grey)


def paint_base(bid, faces):
    """(255 for a block that takes paint else 0, paint blend 0-200): the blend picks the game's shade for the block from
    its side texture (pokopia_island.paint_blend: dark, mid or light block). Building blocks (walls, floors,
    pillars) keep a paint colour 1-18 in cell bits 11-15."""
    if not faces or not pi.takes_paint(bid):
        return 0, 0
    lum, contrast = m3.paint_stats(faces[1])
    return 255, round(pi.paint_blend(lum, contrast) * 100)


def block_textures(bid):
    """(top, side, bottom) of a block, RGBA bytes of m3.TEX x m3.TEX."""
    return tuple(im.convert('RGBA').tobytes() for im in m3.block_faces(bid))


def new_lut():
    lut = bytearray(2048 * 4 * 4)
    for bid in range(2048):
        if pi.block_kind(bid) == pi.K_LIQUID:
            sh, dp = mr.LIQUID_STYLE.get(bid, mr.LIQUID_STYLE[389])
            o1, o2 = (2048 + bid) * 4, (4096 + bid) * 4
            lut[o1:o1 + 4] = bytes(sh) + b'\xff'
            lut[o2:o2 + 4] = bytes(dp) + b'\xff'
    for n in pi.PAINT_MID:
        for x, v in ((n, pi.PAINT_MID[n]), (32 + n, pi.PAINT_DEEP[n])):
            o = (3 * 2048 + x) * 4
            lut[o:o + 4] = bytes(pi._rgb(v)) + b'\xff'
    return lut


def lut_set(lut, bid, slot, base=0, blend=0):
    """Tell the table which texture slot a block uses (base and blend from paint_base)."""
    layer = slot * 3
    lut[bid * 4:bid * 4 + 4] = bytes((layer & 255, layer >> 8, blend, base))


def ground_heights(isl, zone):
    """(bytes, width, depth): the ground height of each column of a zone, 255 where the island has no data."""
    x0, z0, x1, z1 = zone.box
    w, d = min(2048, x1 - x0 + 1), min(2048, z1 - z0 + 1)
    px, pz = x0 - isl.x0, z0 - isl.z0
    return bytes(mr._region_bytes(isl.floor_h, isl.width, px, pz, px + w, pz + d)), w, d
