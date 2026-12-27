"""The parts of a blueprint and which of them are kept, for its clean-up window (gui/bpclean.py) and the launcher version."""
import pokopia_blueprint as pbp
import pokopia_island as pi
import pokopia_save as ps
from gui import boxgrips as grips


def obj_key(o):
    return ('obj', o['item'] or -o['var'])


def block_key(c):
    return ('block', c & pi.ID_MASK)


class Parts:
    """The blueprint's parts and which are kept: taken away one by one (gone), by kind (off_kinds) or by height
    (off_heights; an object counts at the height it stands on)."""

    def __init__(self, bp):
        self.bp = bp
        self.parts = []             # (kind 'obj' / 'block', index, (x0, y0, z0, x1, y1, z1), group key, y)
        for i, o in enumerate(bp.objects):
            _, w, h, dp = pi.part_size(o['var'])
            x0, z0, x1, z1 = pi.box_of(o['x'], o['z'], o['dir'], w, dp)
            self.parts.append(('obj', i, (x0, o['y'], z0, x1, o['y'] + max(1, h) - 1, z1), obj_key(o), o['y']))
        for i, (x, y, z, c) in enumerate(bp.blocks):
            self.parts.append(('block', i, (x, y, z, x, y, z), block_key(c), y))
        self.gone, self.off_kinds, self.off_heights = set(), set(), set()
        self.undo = []
        self.version = 0

    def snapshot(self):
        self.undo.append((set(self.gone), set(self.off_kinds), set(self.off_heights)))
        del self.undo[:-200]

    def changed(self):
        self.version += 1

    def back(self):
        if not self.undo:
            return False
        self.gone, self.off_kinds, self.off_heights = self.undo.pop()
        self.changed()
        return True

    def kept(self, p):
        return (p[0], p[1]) not in self.gone and p[3] not in self.off_kinds and p[4] not in self.off_heights

    def kept_parts(self):
        return [p for p in self.parts if self.kept(p)]

    def in_box(self, box, whole):
        """The kept parts in a box: all of them inside (whole), or touching it."""
        return [p for p in self.parts if self.kept(p) and grips.inside(p[2], box, whole)]

    def take(self, parts):
        """Take parts away, as one step to undo. False if there are none."""
        if not parts:
            return False
        self.snapshot()
        self.gone.update((p[0], p[1]) for p in parts)
        self.changed()
        return True

    def bounds(self, parts=None):
        """(x0, y0, z0, x1, y1, z1) around the parts (default: all of them), or None."""
        parts = self.parts if parts is None else parts
        if not parts:
            return None
        bs = [p[2] for p in parts]
        return (min(b[0] for b in bs), min(b[1] for b in bs), min(b[2] for b in bs),
                max(b[3] for b in bs), max(b[4] for b in bs), max(b[5] for b in bs))

    def result(self, name):
        """A new Blueprint of what is kept, cut down to it (None if nothing is left)."""
        kept = self.kept_parts()
        if not kept:
            return None
        x0, _, z0, x1, _, z1 = self.bounds(kept)
        objs = [dict(self.bp.objects[i], x=self.bp.objects[i]['x'] - x0, z=self.bp.objects[i]['z'] - z0)
                for k, i, *_ in kept if k == 'obj']
        blocks = [(x - x0, y, z - z0, c) for k, i, *_ in kept if k == 'block' for x, y, z, c in (self.bp.blocks[i],)]
        return pbp.Blueprint(name, x1 - x0 + 1, z1 - z0 + 1, objs, blocks, self.bp.source, self.bp.created)

    def name(self, p):
        if p[0] == 'obj':
            o = self.bp.objects[p[1]]
            return ps.item_name(o['item']) if o['item'] else 'Object'
        return pi.block_name(self.bp.blocks[p[1]][3] & pi.ID_MASK)

    def describe(self, q, gone):
        _, y0, _, _, y1, _ = q[2]
        where = f'Y {y0}' if y0 == y1 else f'Y {y0} to {y1}'
        return f'{self.name(q)}  ·  {where}  ·  ' + ('right-click: put it back' if gone else 'click: take it away')
