"""A blueprint in 3D for its clean-up, without a window: what stands there, and what the pointer does with its parts.

Stage is the blueprint on a small island (gui/sandbox.py). A click takes away the part under the pointer, a drag everything
it passes over, Shift + drag draws the area, whose sides can be dragged by their grips, and a right click puts a part back.
The editor's window (gui/bpclean.py) and the launcher version (launcher/backend/cleaner.py) both build on it.
"""
from gui import boxgrips as grips
from gui.sandbox import SEA, Sandbox, grid_plate

MARGIN = 2                                  # free columns around it
PLATE, LINE = (29, 79, 134), (96, 142, 196)
MAX_GONE = 12000                            # outlines of parts taken away


class Stage:
    """st: the blueprint's Parts. Whoever uses it keeps area, show_gone and highlight, and hears of changes by
    set_area(box), edited() and tell(text)."""
    area = None                             # (x0, y0, z0, x1, y1, z1) in blocks of the blueprint, None: everything
    show_gone = True                        # outlines of the parts taken away one by one
    highlight = None                        # a function: which parts to show in gold
    look = dict(accent='#3ecf8e', danger='#f0616d', gold='#f2c14e', sky='#5aa9f0')

    def __init__(self, st):
        self.st = st
        bp, m = st.bp, MARGIN
        x0, y0, z0, x1, y1, z1 = self.all = st.bounds() or (0, 0, 0, bp.w - 1, 0, bp.d - 1)
        tall = y1 - y0
        self.off = (m - x0, (SEA if tall <= 126 - SEA else max(1, 126 - tall)) - y0, m - z0)
        ox, oy, oz = self.off
        w, d = x1 - x0 + 1, z1 - z0 + 1
        self.isl = isl = Sandbox(w + 2 * m, d + 2 * m, bp.name)
        isl.plate = grid_plate(m, m, w, d, y0 + oy, PLATE, LINE)
        isl.fit_box = (m, y0 + oy, m, m + w, y1 + 1 + oy, m + d)
        self.objs = [isl.make_object(i + 1, o['var'], o['x'] + ox, o['y'] + oy, o['z'] + oz, o['dir'], o['extra'], o['cells'])
                     for i, o in enumerate(bp.objects)]
        self.at = {(x, y, z): i for i, (x, y, z, _) in enumerate(bp.blocks)}
        self.part = {(p[0], p[1]): p for p in st.parts}
        self.shown = {}                     # block index -> True while its block is in the scene
        self.hover, self.drag, self.hot = None, None, None

    def set_area(self, box):
        self.area = tuple(box) if box and tuple(box) != self.all else None

    def edited(self):
        """Parts were taken away or put back."""

    def tell(self, text):
        """What the pointer is on."""

    def area_box(self):
        return self.area or self.all

    def put_up(self):
        """Makes the scene show what is kept now; returns the columns whose blocks changed."""
        st, isl, cols = self.st, self.isl, set()
        ox, oy, oz = self.off
        for p in st.parts:
            if p[0] == 'block':
                on = st.kept(p)
                if self.shown.get(p[1], False) != on:
                    self.shown[p[1]] = on
                    x, y, z, c = st.bp.blocks[p[1]]
                    isl.put_cell(x + ox, y + oy, z + oz, c if on else 0)
                    cols.add((x + ox, z + oz))
        isl.set_objects(self.objs[p[1]] for p in st.parts if p[0] == 'obj' and st.kept(p))
        isl._rescan(cols)
        return cols

    # ---------- what the pointer is on ----------
    def part_of(self, hit):
        if hit is None or hit.y is None:
            return None
        if hit.obj is not None:
            return self.part.get(('obj', hit.obj.handle - 1))
        i = self.at.get((hit.x - self.off[0], hit.y - self.off[1], hit.z - self.off[2]))
        return self.part.get(('block', i))

    def box3(self, b):
        """A part's box in the scene: lower and upper corner."""
        ox, oy, oz = self.off
        return b[0] + ox, b[1] + oy, b[2] + oz, b[3] + 1 + ox, b[4] + 1 + oy, b[5] + 1 + oz

    def ghost_at(self, hit, ray):
        """The nearest part taken away one by one that the pointer is on, in front of what is still there."""
        from gui.mesh3d import _ray_box
        if not self.show_gone or not self.st.gone or not ray:
            return None
        far = sum((a - b) ** 2 for a, b in zip(hit.p, ray[0])) ** 0.5 if hit is not None and hit.p else 1e9
        best = None
        for k in self.st.gone:
            b = self.box3(self.part[k][2])
            t = _ray_box(ray[0], ray[1], b[:3], b[3:])
            if t is not None and t < far - 1e-3 and (best is None or t < best[0]):
                best = (t, self.part[k])
        return best[1] if best else None

    def area3(self):
        return tuple(a + b for a, b in zip(self.area_box(), self.off * 2))

    def from3(self, b):
        return tuple(a - o for a, o in zip(b, self.off * 2))

    def grip_at(self, ray, size):
        return grips.pick_handle(ray, grips.handles(self.area3(), size)) if ray else None

    def plane(self):
        """The height a drag keeps to, or None."""
        return self.drag.get('plane') if self.drag else None

    # ---------- the pointer; size: of the grips (boxgrips.handle_size) ----------
    def press(self, hit, ray, size, shift=False):
        """The left button. False: nothing there, the camera may have it."""
        key = self.grip_at(ray, size)
        if key and not shift:
            self.drag = dict(kind='grip', grip=grips.Drag(self.area3(), key, ray, size, tuple(a + b for a, b in zip(self.all, self.off * 2))))
            return True
        if hit is None:
            return False
        if shift:
            self.drag = dict(kind='box', a=hit.pt, plane=hit.p[1] if hit.p else self.isl.fit_box[1])
            return True
        q = self.part_of(hit)
        if q is None:
            return False                    # the plate, the background: the camera turns
        self.drag = dict(kind='take', take={(q[0], q[1]): q})
        return True

    def put_back(self, hit, ray):
        """The right button: the part taken away under the pointer comes back."""
        g = self.ghost_at(hit, ray)
        if g:
            self.st.snapshot()
            self.st.gone.discard((g[0], g[1]))
            self.st.changed()
            self.edited()

    def move(self, hit, ray, size):
        """Whether something looks different now that set_area did not tell of."""
        d = self.drag
        if d and d['kind'] == 'grip':
            b = d['grip'].moved(ray)
            if b:
                self.set_area(self.from3(b))
            return False
        if d and d['kind'] == 'box':
            if hit is not None:
                ox, _, oz = self.off
                xs, zs = sorted((d['a'][0] - ox, hit.pt[0] - ox)), sorted((d['a'][1] - oz, hit.pt[1] - oz))
                a, c = self.all, self.area_box()
                b = (max(a[0], int(xs[0] // 1)), c[1], max(a[2], int(zs[0] // 1)),
                     min(a[3], int(xs[1] // 1)), c[4], min(a[5], int(zs[1] // 1)))
                if b[0] <= b[3] and b[2] <= b[5]:
                    self.set_area(b)
            return False
        q = self.part_of(hit)
        if d and d['kind'] == 'take':
            # what goes is only taken out when the button comes up, so a stroke does not dig into what is behind
            if q and (q[0], q[1]) not in d['take']:
                d['take'][q[0], q[1]] = q
                return True
            return False
        hot = self.grip_at(ray, size)
        g = self.ghost_at(hit, ray) if not hot else None
        h = None if hot else (g, True) if g else (q, False) if q else None
        if h == self.hover and hot == self.hot:
            return False
        self.hover, self.hot = h, hot
        self.tell(self.st.describe(*h) if h else 'Drag: move this side of the area' if hot else '')
        return True

    def release(self):
        d, self.drag = self.drag, None
        if d and d['kind'] == 'take':
            self.hover = None
            self.st.take(list(d['take'].values()))
            self.edited()

    def use_area(self, keep):
        """Takes away what is in the area, or (keep) everything else. False if that is nothing."""
        if not self.area:
            return False
        inside = self.in_area()
        if keep:
            ids = {(p[0], p[1]) for p in inside}
            inside = [p for p in self.st.kept_parts() if (p[0], p[1]) not in ids]
        if not self.st.take(inside):
            return False
        self.set_area(None)
        self.edited()
        return True

    whole = True                            # only objects entirely in the area count

    def in_area(self):
        return self.st.in_box(self.area, self.whole) if self.area else []

    # ---------- what to draw over the scene ----------
    def boxes(self, size):
        """[(x, y, z, w, h, d, fill rgba, edge rgba)] in the scene."""
        from gui.mapwork import rgb
        st, out = self.st, []

        def add(x0, y0, z0, x1, y1, z1, c, fill, edge, grow=0.0):
            e = tuple(min(255, int(v + (255 - v) * 0.55)) for v in c)
            out.append((x0 - grow, y0 - grow, z0 - grow, x1 - x0 + 2 * grow, y1 - y0 + 2 * grow, z1 - z0 + 2 * grow,
                        c + (fill,), e + (edge,)))
        acc, bad, gold, sky = (rgb(self.look[k]) for k in ('accent', 'danger', 'gold', 'sky'))
        if self.show_gone:
            for k in list(st.gone)[:MAX_GONE]:
                add(*self.box3(self.part[k][2]), (190, 205, 225), 10, 60)
        if self.highlight:
            for q in st.parts:
                if self.highlight(q) and st.kept(q):
                    add(*self.box3(q[2]), gold, 90, 240, 0.03)
        d = self.drag
        if d and d['kind'] == 'take':
            for q in d['take'].values():
                add(*self.box3(q[2]), bad, 120, 250, 0.04)
        elif self.hover:
            q, gone = self.hover
            add(*self.box3(q[2]), acc if gone else bad, 70, 245, 0.04)
        x0, y0, z0, x1, y1, z1 = area = self.area3()
        if self.area:
            add(x0, y0, z0, x1 + 1, y1 + 1, z1 + 1, sky, 34, 235, 0.03)
        kept = st.kept_parts()
        if kept and len(kept) < len(st.parts):
            add(*self.box3(st.bounds(kept)), acc, 0, 150, 0.06)
        if not d or d['kind'] != 'take':
            grips.handle_previews(area, size, self.hot, add)
        return out
