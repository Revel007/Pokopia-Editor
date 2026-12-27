"""Cleaning up a blueprint in the launcher version: gui/bpstage.py with a dialog of the page (launcher/web/cleaner.js)
around it. Nothing of the save changes here; what is kept becomes a blueprint only when the page asks for it."""
from collections import Counter

import pages
import pokopia_island as pi
import pokopia_items as pit
import scene
from gui import boxgrips as grips
from gui.bpparts import Parts
from gui.bpstage import Stage
from gui.i18n import tr


class Cleaner(Stage):
    def __init__(self, bp, lib):
        super().__init__(Parts(bp))
        self.bp = bp
        self.put_up()
        self.small = scene.Small(self.isl, lib)
        self.size = 1.0                 # of the grips, from how far away the camera is
        self.ray = None
        self.stale = False              # parts came or went since the page was told
        self.over = ''                  # what the pointer is on, in words
        self.sent = None

    def edited(self):
        self.stale = True

    def tell(self, text):
        self.over = text

    # ---------------------------------------------------------------- what the page does
    def do(self, a, hit_at):
        """One thing of the dialog: {do, ...}. hit_at(isl, zone, ray, plane): what a ray meets first."""
        self.hit_at = hit_at
        getattr(self, 'do_' + a['do'])(a)

    def hit(self):
        return self.hit_at(self.isl, self.isl.zones[0], self.ray, self.plane())

    def do_point(self, a):
        """{kind, ray, shift, distance}, as on the map (tools.Tools.point)"""
        kind, ray = a['kind'], a.get('ray')
        self.size = grips.handle_size(float(a.get('distance') or 20))
        self.taken = None
        if ray is None or kind == 'leave':
            if not self.drag:
                self.ray = self.hover = self.hot = None
                self.over = ''
            return
        x, y, z, dx, dy, dz = map(float, ray)
        self.ray = (x, y, z), (dx, dy, dz)
        if kind == 'down':
            self.taken = self.press(self.hit(), self.ray, self.size, bool(a.get('shift')))
        elif kind == 'right':
            self.put_back(self.hit(), self.ray)
        elif kind == 'up':
            self.release()
        if not self.stale:
            self.move(self.hit(), self.ray, self.size)

    def do_group(self, a):
        """A whole kind or height on or off: {group: kinds or heights, id, on}"""
        off, key = self._group(a)
        self.st.snapshot()
        (off.discard if a['on'] else off.add)(key)
        self.st.changed()
        self.edited()

    def _group(self, a):
        if a['group'] == 'heights':
            return self.st.off_heights, int(a['id'])
        return self.st.off_kinds, next(p[3] for p in self.st.parts if str(p[3]) == a['id'])

    def do_show(self, a):
        """Shows where a kind or height is, or nothing: {group, id or None}"""
        if a.get('id') is None:
            self.highlight = None
            return
        n, key = (4 if a['group'] == 'heights' else 3), self._group(a)[1]
        self.highlight = lambda p: p[n] == key

    def do_gone(self, a):
        self.show_gone, self.hover = bool(a['on']), None

    def do_area(self, a):
        """{box in blocks of the blueprint, or None for everything} or {whole}"""
        if 'whole' in a:
            self.whole = bool(a['whole'])
            return
        if a.get('box') is None:
            return self.set_area(None)
        box = [max(self.all[i % 3], min(self.all[i % 3 + 3], int(v))) for i, v in enumerate(a['box'])]
        self.set_area([min(box[i], box[i + 3]) for i in range(3)] + [max(box[i], box[i + 3]) for i in range(3)])

    def do_take(self, a):
        self.use_area(bool(a.get('keep')))

    def do_undo(self, a):
        if self.st.back():
            self.edited()

    def do_reset(self, a):
        st = self.st
        st.snapshot()
        for s in (st.gone, st.off_kinds, st.off_heights):
            s.clear()
        st.changed()
        self.edited()

    taken = None

    # ---------------------------------------------------------------- what the page shows
    def ghosts(self, pack):
        return b''.join(pack(x, y, z, w, h, d, *f, *e) for x, y, z, w, h, d, f, e in self.boxes(self.size))

    def lists(self):
        """What is in the blueprint and what of it is kept: made again only when that changed."""
        st, bp = self.st, self.bp
        if self._lists and self._lists[0] == st.version:
            return self._lists[1]
        keeps = st.kept_parts()
        total, kept, first = Counter(p[3] for p in st.parts), Counter(p[3] for p in keeps), {}
        for p in st.parts:
            first.setdefault(p[3], p)
        kinds = []
        for k, n in sorted(total.items(), key=lambda t: (t[0][0] != 'obj', -t[1], st.name(first[t[0]]).lower())):
            p = first[k]
            item = bp.objects[p[1]]['item'] if k[0] == 'obj' else pi.block_item(k[1])
            kinds.append({'id': str(k), 'name': tr(st.name(p)), 'picture': pages.item_picture(item), 'glyph': pit.CAT_GLYPH[pit.category(item)] if item else '▦',
                          'count': n, 'kept': kept[k], 'on': k not in st.off_kinds})
        ys, still = Counter(p[4] for p in st.parts), Counter(p[4] for p in keeps)
        note = lambda y: '  ' + tr('(the ground)' if y == 0 else '(under the ground)') if y <= 0 else ''
        heights = [{'id': str(y), 'name': f'Y {y}{note(y)}', 'count': n, 'kept': still[y], 'on': y not in st.off_heights}
                   for y, n in sorted(ys.items(), reverse=True)]
        n = sum(p[0] == 'obj' for p in keeps)
        res = st.result(bp.name)
        size = f'{res.w} × {res.d}' if res else 'nothing left'
        self._lists = st.version, {
            'kinds': kinds, 'heights': heights, 'undo': bool(st.undo), 'left': res is not None, 'kept': len(keeps),
            'info': tr(f'Keeps {n:,} of {len(bp.objects):,} objects, {len(keeps) - n:,} of {len(bp.blocks):,} blocks  ·  {size}')}
        return self._lists[1]

    _lists = None

    def state(self):
        """The lists and the numbers beside the view."""
        now, inside = self.lists(), len(self.in_area())
        return {**now, 'area': {'box': list(self.area_box()), 'limits': list(self.all), 'on': self.area is not None, 'whole': self.whole},
                'take': inside, 'keep': 0 < inside < now['kept'], 'gone': self.show_gone}

    def reply(self, pack):
        """(buffers, answer) since the last one."""
        bufs, m = {}, {'taken': self.taken, 'grip': self.hot is not None, 'over': tr(self.over)}
        self.taken = None
        if self.stale:
            self.stale, self.hover, self.over = False, None, ''
            bufs, m['changes'] = self.small.changes(self.put_up(), True)
            if self.ray:                # something else is under the pointer now
                self.move(self.hit(), self.ray, self.size)
            m['over'] = tr(self.over)
        bufs['ghosts'] = self.ghosts(pack)
        now = self.state()
        if now != self.sent:
            self.sent = m['state'] = now
        return bufs, m
