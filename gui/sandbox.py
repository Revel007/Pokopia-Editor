"""Small scenes that are shown in 3D like an island, without a window: a blueprint (gui/bpstage.py) or one item.

Sandbox is an island in memory, just big enough for the scene; the mesher and the 3D views take it like a real one.
"""
import pokopia_island as pi

SEA = pi.SEA_LEVEL + 2          # the scene stands above sea level: the mesher leaves out side walls below it


class _Cells:
    """The voxel grid of a Sandbox, read at the same offsets as an island file's (which has 37 MB before the grid)."""

    def __init__(self, n):
        self.b = bytearray(n)

    def __getitem__(self, k):
        if isinstance(k, slice):
            return self.b[k.start - pi.GRID:k.stop - pi.GRID]
        return self.b[k - pi.GRID]

    def __setitem__(self, k, v):
        self.b[k - pi.GRID] = v


class Sandbox(pi.Island):
    """w x d columns with nothing in them; put_cell and put_object fill it. Nothing here is ever saved."""

    def __init__(self, w, d, name=''):
        self.path, self.area, self.name = None, 0, name
        self.original = b''
        cw, cd = max(1, -(-w // 32)), max(1, -(-d // 32))
        self.cmap = [0xFFFF] * 4096
        self.alloc = [(cz * 64 + cx, cz * cw + cx) for cz in range(cd) for cx in range(cw)]
        for ci, s in self.alloc:
            self.cmap[ci] = s
        self.slot_chunk = {s: i for i, s in self.alloc}
        self.d = _Cells(len(self.alloc) * pi.CHUNK_BYTES)
        self.x0 = self.z0 = 0
        self.width, self.height, self.chunks = cw * 32, cd * 32, len(self.alloc)
        self._undo, self._redo, self._op = [], [], []
        self._dirty_cols, self.last_dirty = set(), set()
        self._objs_dirty = self._hab_dirty = self._relearn = False
        self._counts, self.cut = {}, 127
        self.objects, self.by_handle, self._buckets, self.objects_version = [], {}, None, 1
        self.habitats, self.plate, self.fit_box = [], (), None
        self._learn_proxies()
        self._scan()
        # kind 'center': no sea around it
        self.zones = [pi.Zone('center', name, '', {(c & 63, c >> 6) for c, _ in self.alloc},
                              (0, 0, self.width - 1, self.height - 1), 0)]

    def put_cell(self, x, y, z, cell):
        o = self.cell_ofs(x, y, z)
        if o is not None:
            self.d[o], self.d[o + 1], self.d[o + 2] = cell & 255, cell >> 8 & 255, cell >> 16 & 255

    def make_object(self, handle, var, x, y, z, d, extra=0, cells=None):
        """A placed object (not in the scene yet: set_objects)."""
        o = pi.PlacedObject()
        o.index = o.handle = handle
        o.link, o.var, o.flag12, o.x, o.y, o.z, o.dir = pi.FREE_LINK, var, 0, x, y, z, d & 3
        o.kind, o.flags, o.extra, o.chunk = 4, 0, extra, (z >> 5) * 64 + (x >> 5)
        o.item, o.w, o.h, o.dp = pi.part_size(var)
        o.box = pi.box_of(x, z, o.dir, o.w, o.dp)
        if cells and var not in self.templates:
            self.templates[var] = dict(cells)
        return o

    def set_objects(self, objs):
        self.objects = list(objs)
        self.by_handle = {o.handle: o for o in self.objects}
        self._buckets = None
        self.objects_version += 1


def grid_plate(x0, z0, w, d, y, base, line):
    """Boxes for the plate a scene stands on: top at y, with a line around every block (every 8 when it is big)."""
    out = [(x0 - 0.5, y - 0.16, z0 - 0.5, w + 1, 0.16, d + 1) + base]
    step = 1 if w * d <= 4096 else 8
    t = 0.03 if step == 1 else 0.08
    out += [(x0 + i - t / 2, y, z0, t, 0.004, d) + line for i in range(0, w + 1, step)]
    out += [(x0, y, z0 + j - t / 2, w, 0.004, t) + line for j in range(0, d + 1, step)]
    return tuple(out)


def item_scene(var, extra, model, base, line, plate=True):
    """An object of variation var in the colours `extra`, on a plate. model: (width, height, depth) of its game model."""
    _, ow, oh, od = pi.part_size(var)
    sb = Sandbox(ow + 4, od + 4)
    sb.set_objects([sb.make_object(1, var, 2, SEA, 2 + od - 1, 0, extra)])
    sw, sh, sd = model
    if plate:
        sb.plate = grid_plate(2, 2, ow, od, SEA, base, line)
    cx, cz = 2 + ow / 2, 2 + od / 2
    rx, rz = max(sw, 0.3) / 2, max(sd, 0.3) / 2
    sb.fit_box = (cx - rx, SEA, cz - rz, cx + rx, SEA + max(sh, 0.15), cz + rz)
    return sb
