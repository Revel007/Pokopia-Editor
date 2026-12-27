"""One area of an island as data for the page's 3D view (launcher/web/map3d.js): the same meshes, textures and models as
the editor's own 3D view (gui/view3d.py), sent whole. The page shows nothing before all of it is there."""
import functools
import io
import struct

import pages
import pokopia_extras as px
import pokopia_island as pi
from gui import maprender as mr
from gui import mapwork as mw
from gui import mesh3d as m3
from gui import models3d as md
from gui import scene3d as s3
from gui.i18n import tr

PORTRAIT = 64
ARROW = struct.Struct('<7f')        # a facing arrow on the flat map: its tip, size and direction (x, z), the top of its object


class Stopped(Exception):
    """Another scene was asked for, or the editor closes."""


def used_rows(atlas, size):
    """How many rows of the icon picture hold something (it has room for 676 items, most islands use a few)."""
    end = len(atlas.rstrip(b'\0'))
    return min(size, max(1, -(-end // (size * 4))))


def arrows(isl, zone):
    """Which way furniture, lights and buildings face, as small triangles inside their footprints (gui/pages/map.py,
    draw_arrow)."""
    ox, oz = zone.box[:2]
    out = bytearray()
    for o in isl.objects:
        if (o.x >> 5, o.z >> 5) not in zone.chunks or not mw.faces(o) or mr.object_style(o) in ('fence', 'plant', 'flat'):
            continue
        x0, z0, x1, z1 = o.box
        w, d = x1 - x0 + 1, z1 - z0 + 1
        fx, fz = pi.FRONT[o.dir & 3]
        far, side = (w / 2, d) if fx else (d / 2, w)
        size = max(0.22, min(0.55, min(far, side / 2) * 0.62))
        # above the model, or the icon lying there when it has none
        y = o.y + max(o.h, 0.65 * max(w, d)) + 0.4
        out += ARROW.pack(x0 - ox + w / 2 + fx * (far - 0.06), y, z0 - oz + d / 2 + fz * (far - 0.06), size, fx, fz, o.y + o.h)
    return bytes(out)


class Models:
    """The game models sent so far, for gui.mesh3d.object_meshes: the ones on the island when it was opened, then a small
    set more each time an item of a new kind is placed. A model's number counts through all sets."""

    def __init__(self, lib):
        self.lib, self.sets, self.of = lib, [], {}      # of: item -> (set, number of the set's first model)
        self.models = []

    def add(self, items):
        """The set with the models of those of these items that have none yet, or None."""
        new = {i for i in items if i in self.lib.items and i not in self.of}
        if not new:
            return None
        lib = self.lib.subset(new)
        self.of.update((i, (lib, len(self.models))) for i in new)
        self.sets.append(lib)
        self.models += [(len(self.sets) - 1, m[1]) for m in lib.models]
        return lib

    def instance(self, o, ox, oz):
        hit = self.of.get(o.item)
        if hit is None:
            return None
        m, data = hit[0].instance(o, ox, oz)
        return hit[1] + m, data


class Scene:
    """An area as the page has it. all() is everything for its first picture, changes() what an edit made different; both give
    (buffers {name: bytes}, info)."""

    def __init__(self, isl, zone, lib):
        self.isl, self.zone = isl, zone
        self.mesher = m3.Mesher(isl)
        self.lut, self.slots = s3.new_lut(), {}         # slots: block id -> its place among the block textures
        self.models = Models(lib) if lib is not None else None
        self.chunks = set(m3.zone_chunks(zone))

    def _terrain(self, chunks, step=lambda f: None):
        """The faces of these chunks, and the textures of blocks that were not there before."""
        opaque, water, parts, layers, first = [], [], [], [], len(self.slots) + 1
        for n, ci in enumerate(chunks):
            step(n / len(chunks))
            m = self.mesher.mesh(ci)
            opaque.append(m.opaque)
            water.append(m.water)
            parts.append([ci, len(m.opaque) // 8, len(m.water) // 8])
            for b in sorted(m.bids - self.slots.keys()):
                faces, slot = s3.block_textures(b), len(self.slots) + 1
                if slot * 3 + 2 >= s3.LAYERS:
                    slot = 0
                else:
                    layers.append(b''.join(faces))
                self.slots[b] = slot
                s3.lut_set(self.lut, b, slot, *s3.paint_base(b, faces))
        bufs = {'blocks': b''.join(opaque), 'water': b''.join(water)}
        if layers:
            bufs.update(block_textures=b''.join(layers), lut=bytes(self.lut))
        return bufs, {'chunks': parts, 'first_layer': first * 3, 'layers': 3 * len(layers)}

    def _objects(self):
        """draws has one entry per model in use: its set, the detailed index range (first, count, first vertex), the light
        one, where its instances begin and how many there are. models: the set of models that is new."""
        isl, zone, bufs, info = self.isl, self.zone, {}, {}
        if self.models is not None:
            lib = self.models.add({o.item for o in isl.objects if o.item and (o.x >> 5, o.z >> 5) in zone.chunks})
            if lib is not None and lib.models:
                bufs.update(model_vertices=lib.vertices, model_indices=lib.indices, model_textures=lib.textures)
                info['models'] = {'set': len(self.models.sets) - 1, 'size': lib.tex_size, 'layers': lib.layers}
        om = m3.object_meshes(isl, zone, 0, self.models)
        draws, inst = [], bytearray()
        for m, data in om.models:
            k, lods = self.models.models[m]
            draws.append([k, *lods[0], *lods[-1], len(inst), len(data) // md.INSTANCE.size])
            inst += data
        rows = used_rows(om.atlas, om.atlas_size) if om.cards else 1
        bufs.update(boxes=om.boxes, cards=om.cards, atlas=om.atlas[:rows * om.atlas_size * 4], instances=bytes(inst),
                    arrows=arrows(isl, zone))
        return bufs, {'draws': draws, 'atlas_rows': rows, **info}

    def _heights(self):
        return s3.ground_heights(self.isl, self.zone)

    def all(self, step):
        """step(fraction) may raise Stopped."""
        zone = self.zone
        bufs, info = self._terrain(m3.zone_chunks(zone), lambda f: step(f * 0.7))
        step(0.7)
        bufs.setdefault('lut', bytes(self.lut))
        b, i = self._objects()
        bufs.update(b)
        info.update(i)
        step(0.95)
        bufs['heights'], w, d = self._heights()
        return bufs, {**info, 'origin': list(zone.box[:2]), 'size': [w, d], 'ground': ground(self.isl, zone), 'ocean': zone.kind != 'center',
                      'block_size': m3.TEX, 'max_layers': s3.LAYERS, 'atlas_size': m3.ATLAS,
                      'strides': {'box': m3.BOX, 'card': m3.CARD, 'vertex': md.VERTEX, 'instance': md.INSTANCE.size, 'arrow': ARROW.size}}

    def changes(self, cols, objects):
        """Blocks changed in these world columns, and the placed objects if `objects`."""
        chunks = set()
        for x, z in cols:
            for dx in ((-1, 0) if x & 31 == 0 else (0, 1) if x & 31 == 31 else (0,)):       # the faces of the chunk beside it too
                for dz in ((-1, 0) if z & 31 == 0 else (0, 1) if z & 31 == 31 else (0,)):
                    chunks.add(((z >> 5) + dz) * 64 + (x >> 5) + dx)
        bufs, info = {}, {}
        if chunks:
            self.mesher.forget(chunks)
            bufs, info = self._terrain(sorted(chunks & self.chunks))
            bufs['heights'] = self._heights()[0]
        if objects:
            b, i = self._objects()
            bufs.update(b)
            info.update(i)
        return bufs, info


class Small(Scene):
    """A scene of its own beside the island: one item, or a blueprint (gui/sandbox.py). Nothing new comes into it later."""

    def __init__(self, sandbox, lib):
        super().__init__(sandbox, sandbox.zones[0], lib)

    def all(self, step=lambda f: None):
        bufs, info = super().all(step)
        info.update(max_layers=3 * (len(self.slots) + 1), fit=list(self.isl.fit_box))
        return bufs, info


@functools.lru_cache(maxsize=None)
def portrait(path):
    """A resident's picture as PNG, trimmed, or None."""
    from PIL import Image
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
    icons, out, pics = pages.icons(), [], bytearray()

    def add(kind, text, x, y, z, png=None, who=None):
        if (int(x) >> 5, int(z) >> 5) in zone.chunks:
            at = len(pics)
            pics.extend(png or b'')
            out.append({'kind': kind, 'who': who, 'text': text, 'x': x - x0 + 0.5, 'y': y, 'z': z - z0 + 0.5,
                        'picture': [at, len(pics)] if png else None})
    for i, name, x, y, z in px.homes_on(common, area):
        add('home', tr(name), x, y + 1.2, z, portrait(icons.villager_path(i)), i)
    for h in isl.habitats:
        (ax, ay, az), (bx, by, bz) = h.min, h.max
        add('habitat', tr(h.name), (ax + bx) / 2, by + 1.5, (az + bz) / 2)
    return out, bytes(pics)


def ground(isl, zone):
    """Height the camera looks at first: the ground in the middle of the zone."""
    x0, z0, x1, z1 = zone.box
    col = isl.column(x0 + (x1 - x0 + 1) // 2, z0 + (z1 - z0 + 1) // 2)
    return col[0] + 1 if col else 40


def lid(isl, zone, y):
    """(bytes, width, depth) of the lid over solid ground cut through at height y (looking inside)."""
    return m3.cut_layer(isl, zone, max(0, min(y, 127)))
