"""One area of an island as data for the page's 3D view (launcher/web/map3d.js): the same meshes, textures and models as
the editor's own 3D view (gui/view3d.py), sent whole. The page shows nothing before all of it is there."""
import io

import pokopia_extras as px
from gui import mesh3d as m3
from gui import models3d as md
from gui import scene3d as s3

PORTRAIT = 64


class Stopped(Exception):
    """Another scene was asked for, or the editor closes."""


def terrain(isl, zone, step):
    """The buffers of the blocks: {name: bytes}, and how many texture layers there are."""
    mesher, opaque, water = m3.Mesher(isl), [], []
    lut, layers, slots = s3.new_lut(), [b'\x96\x96\x96\xff' * (m3.TEX * m3.TEX) * 3], {}
    chunks = m3.zone_chunks(zone)
    for n, ci in enumerate(chunks):
        step(n / len(chunks))
        m = mesher.mesh(ci)
        opaque.append(m.opaque)
        water.append(m.water)
        for b in sorted(m.bids - slots.keys()):
            faces, slot = s3.block_textures(b), len(slots) + 1
            if slot * 3 + 2 >= s3.LAYERS:
                slot = 0
            else:
                layers.append(b''.join(faces))
            slots[b] = slot
            s3.lut_set(lut, b, slot, *s3.paint_base(b, faces))
    return {'blocks': b''.join(opaque), 'water': b''.join(water), 'lut': bytes(lut), 'block_textures': b''.join(layers)}, \
        3 * len(layers)


def used_rows(atlas, size):
    """How many rows of the icon picture hold something (it has room for 676 items, most islands use a few)."""
    end = len(atlas.rstrip(b'\0'))
    return min(size, max(1, -(-end // (size * 4))))


def objects(isl, zone, lib):
    """(buffers, draws, atlas rows): draws has one entry per model in use: detailed index range (first, count, first
    vertex), the light one, where its instances begin and how many there are."""
    om = m3.object_meshes(isl, zone, 0, lib)
    draws, inst = [], bytearray()
    for m, data in om.models:
        lods = lib.models[m][1]
        draws.append([*lods[0], *lods[-1], len(inst), len(data) // md.INSTANCE.size])
        inst += data
    rows = used_rows(om.atlas, om.atlas_size)
    return {'boxes': om.boxes, 'cards': om.cards, 'atlas': om.atlas[:rows * om.atlas_size * 4], 'instances': bytes(inst)}, \
        draws, rows


def portrait(icons, i):
    """A resident's picture as PNG, trimmed, or None."""
    from PIL import Image
    path = icons.villager_path(i)
    if not path:
        return None
    try:
        im = Image.open(path).convert('RGBA')
    except OSError:
        return None
    box = im.getchannel('A').getbbox()
    im = im.crop(box) if box else im
    im.thumbnail((PORTRAIT, PORTRAIT))
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


def labels(common, area, isl, zone):
    """([{kind, text, x, y, z, picture}], pictures): homes and habitats of the zone, in the zone's own cells; picture is
    [start, end] in pictures, or None."""
    x0, z0 = zone.box[:2]
    icons, out, pics = px.Icons(), [], bytearray()

    def add(kind, text, x, y, z, png=None):
        if (int(x) >> 5, int(z) >> 5) in zone.chunks:
            at = len(pics)
            pics.extend(png or b'')
            out.append({'kind': kind, 'text': text, 'x': x - x0 + 0.5, 'y': y, 'z': z - z0 + 0.5,
                        'picture': [at, len(pics)] if png else None})
    for i, name, x, y, z in px.homes_on(common, area):
        add('home', name, x, y + 1.2, z, portrait(icons, i))
    for h in isl.habitats:
        (ax, ay, az), (bx, by, bz) = h.min, h.max
        add('habitat', h.name, (ax + bx) / 2, by + 1.5, (az + bz) / 2)
    return out, bytes(pics)


def ground(isl, zone):
    """Height the camera looks at first: the ground in the middle of the zone."""
    x0, z0, x1, z1 = zone.box
    col = isl.column(x0 + (x1 - x0 + 1) // 2, z0 + (z1 - z0 + 1) // 2)
    return col[0] + 1 if col else 40


def build(isl, zone, common, area, lib, step):
    """(buffers {name: bytes}, info): everything the page needs to draw the zone. step(fraction) may raise Stopped."""
    bufs, layers = terrain(isl, zone, lambda f: step(f * 0.6))
    step(0.6)
    if lib is not None:
        lib = lib.subset({o.item for o in isl.objects if o.item and (o.x >> 5, o.z >> 5) in zone.chunks})
        if not lib.models:
            lib = None
    step(0.75)
    obj, draws, rows = objects(isl, zone, lib)
    bufs.update(obj)
    step(0.9)
    if lib is not None:
        bufs.update(model_vertices=lib.vertices, model_indices=lib.indices, model_textures=lib.textures)
    bufs['heights'], w, d = s3.ground_heights(isl, zone)
    names, bufs['portraits'] = labels(common, area, isl, zone)
    step(1.0)
    return bufs, {
        'origin': list(zone.box[:2]), 'size': [w, d], 'ground': ground(isl, zone), 'ocean': zone.kind != 'center',
        'block_size': m3.TEX, 'block_layers': layers, 'atlas_size': m3.ATLAS, 'atlas_rows': rows, 'draws': draws,
        'model_size': lib.tex_size if lib else 0, 'model_layers': lib.layers if lib else 0, 'labels': names,
        'strides': {'box': m3.BOX, 'card': m3.CARD, 'vertex': md.VERTEX, 'instance': md.INSTANCE.size}}


def lid(isl, zone, y):
    """(bytes, width, depth) of the lid over solid ground cut through at height y (looking inside)."""
    return m3.cut_layer(isl, zone, max(0, min(y, 127)))
