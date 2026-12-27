"""The Island Map's tools for the launcher version: gui/mapwork.py with a page instead of a window around it.

The page says where the pointer is as a ray (point) and what was pressed in its panels (the act_ methods); after each of
them `reply()` has what the page needs to show: the boxes of what a click would do, the words by the pointer, the panel, and
the parts of the island that changed (scene.Scene.changes).
"""
import base64
import datetime
import math
import os
import struct
from collections import Counter
from types import SimpleNamespace

import pages
import pokopia_blueprint as pbp
import pokopia_extras as px
import pokopia_island as pi
import pokopia_items as pit
import pokopia_save as ps
from cleaner import Cleaner
from gui import boxgrips as grips
from gui import i18n
from gui import mapwork as mw
from gui import mesh3d as m3
from gui import models3d as md
from gui.i18n import tr
from gui.sandbox import item_scene
from scene import Small

GHOST = struct.Struct('<6f8B')      # a box of the page's 3D view: lower corner, size, fill rgba, edge rgba
MAX_GHOSTS, MAX_MARKS, MAX_WALK = 60000, 20000, 150000
FOUND, WATER = mw.rgb('#f2c14e'), (0, 235, 255)


class Quiet:
    """Stands in for a part of the window that this version does not have."""

    def __getattr__(self, name):
        return lambda *a, **k: None


class App:
    """What the shared tools know as the program: messages, edits of the common save, the save itself."""

    def __init__(self, tools):
        self.tools, self.toast, self.do = tools, tools.say, tools.edit_common

    @property
    def save(self):
        return self.tools.session.save

    def update_chrome(self):
        pass


class LayerHit(m3.Hit):
    """A spot of the one layer shown: what is put there goes into that very cell."""

    def target(self):
        return self.x, self.y, self.z


def first_hit(isl, zone, ray, cut=127, objects=True, liquids=False):
    """What a ray meets first in a zone: an m3.Hit, or None."""
    o, d = ray
    b = m3.raycast(isl, o, d, cut=cut, liquids=liquids)
    ob = m3.pick_object(isl, o, d, b[4] if b else 3000.0, cut, zone) if objects else None
    if ob is not None:
        obj, t = ob
        p = tuple(o[i] + d[i] * t for i in range(3))
        x0, z0, x1, z1 = obj.box
        x, z = min(max(math.floor(p[0]), x0), x1), min(max(math.floor(p[2]), z0), z1)
        y, n = min(max(math.floor(p[1]), obj.y), obj.y + obj.h - 1), (0, 1, 0)
    elif b is not None:
        x, y, z, n, t = b
        obj, p = None, tuple(o[i] + d[i] * t for i in range(3))
    else:
        return None
    if (x >> 5, z >> 5) not in zone.chunks:
        return None             # another area of the file, far off and not drawn here
    c = isl.get_cell(x, y, z)
    return m3.Hit(x, z, (p[0], p[2]), y=y, n=n, bid=c & pi.ID_MASK if c is not None else None, obj=obj, p=p, ray=ray)


class Tools(mw.MapWork):
    mode3d = True

    def __init__(self, session):
        self.session = session
        self.app = App(self)
        self.overlay = self.terrain = self.habitats_item = Quiet()
        self.fill_timer = SimpleNamespace(start=self._fill_later)
        self.flat_spin = SimpleNamespace(setValue=self._flatten_at)
        self.opts = dict(objects=True, habitats=True, tip=True, water=False, walk=False)
        self.area = self.zone = None
        self.whole_only, self.blocks_too, self.clearing = False, True, True
        self.distance = 100.0
        self.matches, self.only, self.stops, self.at, self.query = [], None, [], -1, ''
        self.start_work()
        self.said, self.menu, self.menu_does, self.fill_wanted, self.goto = [], None, {}, False, None
        self.cols, self.objects, self.taken = set(), False, None
        self.walks = {}             # (chunk, height shown) -> its plates (walk_chunk)
        self._forget_sent()

    # ---------------------------------------------------------------- the island shown
    def show(self, scene, area):
        """An area was opened: the tools work on it from now on."""
        isl, same = scene.isl, self.view_data is not None and self.view_data.isl is scene.isl
        self.scene, self.zone, self.area = scene, scene.zone, area
        self.view_data = SimpleNamespace(isl=isl, objects_seen=isl.objects_version)
        isl.take_dirty()
        self.cols, self.objects, self.walks = set(), False, {}
        if not same:
            self.selection, self.sel_box, self.sel_habitat = [], None, None
            self.view_mode, self.view_y = 'all', None
            self.fill_preview = self.last_brush = None
            isl.set_cut(127)
            self._broken = None, 0
        self.drag = self.home_drag = None
        self.hover_none()
        self.close_find()
        self._forget_sent()
        n = isl.needs_repair()
        if n and not same:
            self.say(f'{n} object{"s do" if n != 1 else " does"} not work in the game. Island > Repair fixes that (so does any other edit).')

    def _forget_sent(self):
        self.sent = {'ghosts': b'', 'marks': b'', 'panel': None}
        self.marks = b''

    def isl(self):
        return self.view_data.isl if self.view_data else None

    @property
    def c(self):
        return self.session.save.common

    # ---------------------------------------------------------------- what the shared tools ask of the window
    def say(self, text, kind='ok'):
        self.said.append((text, kind))

    def edit_common(self, label, work):
        c = self.c
        try:
            work()
            c.check()
        except (ValueError, ps.FormatError) as e:
            c.rollback()
            self.say(str(e), 'err')
            return False
        if c.commit(label):
            self.session.save.note_commit('c')
            self.say(label)
        return True

    def whole(self):
        return self.whole_only

    def with_blocks(self):
        return self.blocks_too

    def clear_first(self):
        return self.clearing

    def view_distance(self):
        return self.distance

    def layer_erase_mode(self):
        return self.op3d == 'erase'

    def nothing(self, *a, **k):
        """Parts of the window with nothing to do here: the reply says it all."""
    overlay_changed = set_busy = set_cursor = start_carry_cursor = update_hint = update_inspector = show_area = nothing
    show_tip = show_preview = update_markers = update_side = hover_info = nothing

    def _fill_later(self):
        self.fill_wanted = True

    def _flatten_at(self, y):
        self.flatten_y = max(1, min(126, int(y)))

    def hover_none(self):
        self.brush_at = self.brush_y = self.ghost = self.hover_obj = self.hover_cell = self.stamp_ghost = self.face_at = None
        self.hover_handle = self.last_hit = self.paste_plan = None

    def hover_grip(self, key):
        self.hover_handle = key

    def grip_at(self, hit):
        return None

    def after_edit(self):
        v, isl = self.view_data, self.isl()
        self.cols_changed(isl.take_dirty())
        if v.objects_seen != isl.objects_version:
            v.objects_seen, self.objects = isl.objects_version, True
            self.walks = {}
        self.selection = [h for h in self.selection if h in isl.by_handle]
        if self.sel_habitat is not None and self.sel_habitat not in isl.habitats:
            self.sel_habitat = next((h for h in isl.habitats if h.uid == self.sel_habitat.uid), None)
        self._sel_cells = None
        self.fill_preview = None
        if self.matches:
            self.find(self.query, keep=True)
        elif self.opts['water'] or self.opts['walk']:
            self.remark()

    def cols_changed(self, cols, objects=False):
        self.cols |= set(cols)
        self.objects = self.objects or objects
        old = {(x + a >> 5, z + b >> 5) for x, z in cols for a in (-1, 1) for b in (-1, 1)} if self.walks else ()
        for key in [k for k in self.walks if k[0] in old]:
            del self.walks[key]

    def after_edit_light(self):
        isl = self.isl()
        self.cols_changed(isl.take_dirty(), True)
        self.view_data.objects_seen = isl.objects_version

    def set_tool(self, key):
        if self.drag and self.drag.get('carry'):
            self.cancel_carry()
        self.tool, self.drag = key, None
        self.hover_none()
        self.fill_preview = None
        self.pick_cut = False

    def set_dye_only(self, on):
        self.dye_only = bool(on)
        self.ghost = self.hover_obj = None

    def set_repaint(self, on):
        self.repaint, self.fill_preview = bool(on), None

    def set_block_color(self, n):
        self.block_color = n if n in pi.PAINT_COLORS else 0

    def set_view(self, mode=None, y=None):
        isl = self.isl()
        if mode is not None:
            self.view_mode = mode
        if y is not None:
            self.view_y = max(1, min(126, int(y)))
        if self.view_mode != 'all' and self.view_y is None:
            self.view_y = max(1, min(126, self.ground_here()))
        isl.set_cut(127 if self.view_mode == 'all' else self.view_y)
        self.fill_preview = None
        if self.matches or self.opts['water'] or self.opts['walk']:
            self.remark()

    def ground_here(self):
        """The height of the ground in the middle of what the page shows."""
        x, z = self.looking
        col = self.isl().column(math.floor(x), math.floor(z))
        return col[2] if col else 40

    looking = (0, 0)

    # ---------------------------------------------------------------- the pointer
    def place_y(self, var, hit, x, z, top):
        if isinstance(hit, LayerHit):
            return self.stand_y(var, x, z, self.place_dir)
        return super().place_y(var, hit, x, z, top)

    def in_layer(self):
        return self.view_mode == 'layer' and (self.tool == 'paint' or self.tool == 'place' and not self.dye_only)

    def hit_at(self, ray, objects=True, liquids=False):
        """What a ray (world cells, unit direction) meets first, as gui/view3d.py finds it: a Hit, or None for the sky."""
        isl, cut = self.isl(), self.isl().cut
        if self.in_layer():
            h = m3.plane_hit(ray, self.view_y + (0 if self.op3d == 'put' or self.tool == 'place' else 1))
            if h is None or (h.x >> 5, h.z >> 5) not in self.zone.chunks:
                return None
            c = isl.get_cell(h.x, self.view_y, h.z)
            return LayerHit(h.x, h.z, h.pt, y=self.view_y, n=(0, 1, 0), bid=c & pi.ID_MASK if c is not None else None,
                            p=(h.pt[0], self.view_y, h.pt[1]), ray=ray)
        return first_hit(isl, self.zone, ray, cut, objects, liquids)

    def drag_hit(self, ray):
        """For a drag: on its plane when it keeps to one height, else what the pointer is on."""
        plane = self.plane3d()
        if plane is None or self.in_layer() and self.tool == 'paint':
            return self.hit_at(ray, *self.pick_mode())
        return m3.plane_hit(ray, plane)

    def grip(self, ray):
        return grips.pick_handle(ray, grips.handles(self.area_full(), grips.handle_size(self.distance))) if self.area_shown() else None

    def point(self, kind, ray=None, shift=False, ctrl=False):
        """The pointer: 'move', 'down' and 'up' of the left button, 'right' for a click with the right one, 'rest' when it
        stayed where it is, 'leave'. taken: whether the tool uses the press; the page's camera does otherwise."""
        self.taken = None
        self.last_ray = ray if kind != 'leave' else None
        if kind == 'leave' or ray is None:
            if not self.drag:
                self.hover_none()
        elif kind == 'rest':        # a fill is worked out only now, as it takes a moment
            self.fill_wanted = False
            self.look_fill()
        elif kind == 'move':
            self.pointer_to(ray)
        elif kind == 'down':
            key = self.grip(ray) if not ctrl and not self.drag else None
            if key:
                self.drag = dict(kind='edge', grip=grips.Drag(self.area_full(), key, ray, grips.handle_size(self.distance), self.area_limits()))
                self.hover_handle, self.taken = key, True
            else:
                self.taken = self.press(self.hit_at(ray, *self.pick_mode()), 'left', shift, ctrl)
        elif kind == 'up':
            self.release(self.drag_hit(ray))
            self.pointer_to(ray)
        elif kind == 'right':
            hit = self.hit_at(ray, *self.pick_mode())
            if self.press(hit, 'right', shift, ctrl):
                self.release(hit)
            if self.menu is None:
                self.pointer_to(ray)

    def pointer_to(self, ray):
        if self.drag and self.drag['kind'] == 'edge':
            box = self.drag['grip'].moved(ray)
            if box:
                self.drag_area(box, self.drag['grip'].key[0] == 1)
            return
        key = self.grip(ray) if not self.drag else None
        self.hover_grip(key)
        if key:
            return self.hover_none() or self.hover_grip(key)
        self.move(self.drag_hit(ray))

    def look_again(self):
        """What is under the pointer, after the tool or the island changed."""
        if self.last_ray is not None and self.view_data and not self.drag:
            self.hover_none()
            self.pointer_to(self.last_ray)

    last_ray = None

    # ---------------------------------------------------------------- menus by the right button
    def ask_menu(self, entries):
        """[(name, text, what it does)] or None for a line between."""
        self.menu = [e and [e[0], tr(e[1])] for e in entries]
        self.menu_does = {e[0]: e[2] for e in entries if e}

    def act_menu(self, a):
        does = self.menu_does.get(a['name'])
        self.menu_does = {}
        if does:
            does()

    def object_menu(self, o, hit):
        if o.handle not in self.selection:
            self.selection, self.sel_box, self.sel_habitat = [o.handle], None, None
        n = len(self.selection)
        what = o.name if n == 1 else f'{n} objects'
        out = [('grab', f'Grab {what}', lambda: self.start_carry('grab', o, hit)), ('copy', f'Copy {what}', lambda: self.start_carry('copy', o, hit)),
               None, ('layer', f'Go to this layer (Y {o.y})', lambda: self.set_view('layer', o.y))]
        if self.view_mode != 'all':
            out.append(('all', 'Show all heights', lambda: self.set_view('all')))
        if o.item:
            out.append(('find', f'Find every {o.name}', lambda: self.find(o.name, exact=True)))
        self.ask_menu(out)

    def ground_menu(self, hit):
        if hit is None or self.tool not in ('select', 'pick') or self.drag:
            return
        out, b = [], self.block_under(hit)
        if b:
            x, y, z, bid = b
            name, kind = pi.block_name(bid), pi.block_kind(bid)
            out.append(('layer', f'Go to this layer (Y {y})', lambda: self.set_view('layer', y)))
        if self.view_mode != 'all':
            out.append(('all', 'Show all heights', lambda: self.set_view('all')))
        if b and kind != pi.K_NONE:
            solid = kind in (pi.K_TERRAIN, pi.K_BUILD)
            out.append(None)
            if solid:
                out.append(('build', f'Build with {name}', lambda: self.use_block(bid, pi.cell_paint(self.isl().get_cell(x, y, z)))))
            out.append(('find', f'Find every {name}', lambda: self.find(name, exact=True)))
            if solid:
                out.append(('replace', f'Replace every {name}…', lambda: setattr(self, 'goto', {'replace': bid})))
        if out:
            self.ask_menu(out)

    # ---------------------------------------------------------------- what the panels do
    def act_tool(self, a):
        self.set_tool(a['tool'])
        if a['tool'] == 'stamp' and self.paste_bp is None and self.clip:
            self.paste_bp = self.clip

    def act_set(self, a):
        """The options of the tools."""
        whole = {'brush': (1, 9), 'height_brush': (1, 9), 'flatten_y': (1, 126), 'place_dir': (0, 3), 'stamp_rot': (0, 3)}
        for k, v in a.items():
            if k in whole:
                setattr(self, k, max(whole[k][0], min(whole[k][1], int(v))))
            elif k == 'shape':
                self.brush_shapes[self.tool] = v if v in ('square', 'box', 'fill') else 'square'
            elif k == 'op3d' and v in ('put', 'erase', 'paint'):
                self.op3d = v
            elif k == 'height_mode' and v in ('raise', 'lower', 'flatten'):
                self.height_mode = v
            elif k == 'block':
                self.paint_block = int(v) & pi.ID_MASK
            elif k == 'block_color':
                self.set_block_color(int(v))
            elif k == 'item_paint':
                self.item_paint = [int(n) if int(n) in pi.PAINT_COLORS else 0 for n in v][:3]
            elif k == 'item_part':
                self.item_part = v
            elif k == 'recipe':
                self.load_recipes()
                self.recipe = self.recipes.get(str(v))
            elif k in ('repaint', 'dye_only'):
                getattr(self, 'set_' + k)(v)
            elif k in ('fill_same_height', 'paste_level', 'clearing', 'blocks_too', 'pick_cut'):
                setattr(self, k, bool(v))
            elif k in ('water', 'walk'):
                self.opts[k] = bool(v)
                self.remark()
            elif k == 'var':
                item = pi.part_size(int(v))[0]
                self.place_var, self.place_copies = int(v), self.copy_vars(item)
        self.fill_preview = None

    def act_view(self, a):
        self.set_view(a.get('mode'), a.get('y'))

    def act_step(self, a):
        """One layer up or down."""
        self.set_view('layer') if self.view_mode == 'all' else self.set_view(y=(self.view_y or 40) + a['by'])

    def act_turn(self, a):
        by = -1 if a.get('back') else 1
        if self.tool == 'place':
            self.place_dir = (self.place_dir + by) % 4
        elif self.tool == 'habitat':
            self.stamp_rot = (self.stamp_rot + by) % 4
        elif self.tool == 'stamp':
            self.paste_rot = (self.paste_rot + by) % 4
        elif self.tool == 'select':
            self.sel_action('rotate')

    def act_lift(self, a):
        if self.tool == 'stamp':
            self.paste_lift = 0 if a['by'] == 0 else self.paste_lift + a['by']
        else:
            self.sel_action('up' if a['by'] > 0 else 'down')

    def act_selection(self, a):
        """{do}: rotate, up, down, ground, dup, delete, copy, cut, none"""
        if a['do'] == 'none':
            self.selection, self.sel_box, self.sel_habitat = [], None, None
        elif a['do'] == 'cut':
            self.copy_selection(cut=True)
        else:
            self.sel_action(a['do'])

    def act_nudge(self, a):
        why = self.check_move(a['dx'], a['dz'])
        if why:
            return self.say(f'Not moved: {why}', 'err')
        self.do_move(a['dx'], a['dz'], label='Nudged')

    def act_dye(self, a):
        """The colour of the selected objects: {part or None, colour}"""
        self.paint_part = a.get('part')
        self.paint_selection(int(a['colour']))

    def act_area(self, a):
        """{box}: exact ends; {all}: every height, or only the ones it reaches now; {whole}: only objects entirely in it"""
        if self.sel_box is None:
            return
        if 'whole' in a:
            self.whole_only = bool(a['whole'])
            self.set_area(self.sel_box, self.sel_ys)
        elif 'all' in a:
            self.set_area(self.sel_box, None if a['all'] else self.area_full()[1::3])
        else:
            lim, box = self.area_limits(), [int(v) for v in a['box']]
            box = [max(lim[i % 3], min(lim[i % 3 + 3], v)) for i, v in enumerate(box)]
            lo, hi = [min(box[i], box[i + 3]) for i in range(3)], [max(box[i], box[i + 3]) for i in range(3)]
            ys = (lo[1], hi[1]) if self.sel_ys or (lo[1], hi[1]) != self.area_full()[1::3] else None
            self.set_area((lo[0], lo[2], hi[0], hi[2]), ys)

    def act_paste(self, a):
        self.paste_clip()

    def act_escape(self, a):
        """Esc: ends what is going on, one step at a time."""
        if self.home_drag:
            self.home_drag = None
        elif self.drag and self.drag.get('carry'):
            self.cancel_carry()
        elif self.pick_cut:
            self.pick_cut = False
        elif self.drag and self.drag.get('kind') == 'rect':
            self.drag = None
        elif self.drag:
            pass
        elif self.tool != 'select':
            self.set_tool('select')
        else:
            self.act_selection({'do': 'none'})

    def act_repair(self, a):
        self.repair_objects()

    # ---------------------------------------------------------------- finding and replacing
    def shown_chunks(self):
        return self.zone.chunks

    def find(self, text, exact=False, keep=False):
        only = (self.only.kind, self.only.name) if keep and self.only else None
        self.query = text
        self.at = self.at if keep else -1
        self.matches = mw.search(self, text)
        self.only = next((m for m in self.matches if (m.name == text if exact else (m.kind, m.name) == only)), None)
        self.remark()

    def close_find(self):
        self.matches, self.only, self.stops, self.query = [], None, [], ''
        self.remark()

    def remark(self):
        """The boxes that stay: the matches and the water sources."""
        boxes = []
        if self.matches:
            cols, objs, _, _, stops = mw.found(self, [self.only] if self.only else self.matches, self.zone.chunks)
            boxes += mw.found_boxes(cols, objs, FOUND)
            x, z = self.looking
            self.stops = sorted(stops, key=lambda s: math.hypot((s[0] + s[2]) / 2 - x, (s[1] + s[3]) / 2 - z))[:3000]
        else:
            self.stops = []
        self.at = min(self.at, len(self.stops) - 1)
        if self.opts['water'] and self.view_data:
            isl = self.isl()
            boxes += [(x, y, z, 1, 1, 1, WATER) for ci, mask in isl.water_sources(self.zone.chunks).items()
                      for (x, z), y in isl.mask_columns(ci, mask).items()]
        if len(boxes) > MAX_MARKS:
            cx, cz = self.looking
            boxes = sorted(boxes, key=lambda b: (b[0] - cx) ** 2 + (b[2] - cz) ** 2)[:MAX_MARKS]
        e = 0.03        # a little bigger than the block, so its faces do not flicker
        ox, oz = self.zone.box[:2] if self.zone else (0, 0)
        self.marks = b''.join(GHOST.pack(x - ox - e, y - e, z - oz - e, w + 2 * e, h + 2 * e, d + 2 * e, *c, 95, *c, 255)
                              for x, y, z, w, h, d, c in boxes)
        if self.opts['walk'] and self.view_data:
            self.marks += b''.join(self.walk_chunk(ci) for ci in sorted(self.zone.chunks))[:MAX_WALK * GHOST.size]

    def walk_chunk(self, chunk):
        """Where the player can walk (green), swim (blue) and not go (red) in a chunk, as thin plates on the ground, with a
        red bar along every step too high to jump. Kept until the chunk or the height shown changes."""
        isl, (cx, cz) = self.isl(), chunk
        key = chunk, isl.cut
        if key not in self.walks:
            from gui.maprender import W_SWIM, W_WALK, WALK_RGBA, walk_region, walk_tile
            tx, tz = cx - isl.x0 // 32, cz - isl.z0 // 32
            code, stand, _ = walk_region(isl, tx * 32, tz * 32, tx * 32 + 32, tz * 32 + 32)
            ox, oz = cx * 32 - self.zone.box[0], cz * 32 - self.zone.box[1]
            out = bytearray()
            for z in range(32):
                x = 0
                while x < 32:
                    i = z * 32 + x
                    n = 1
                    while x + n < 32 and (code[i + n], stand[i + n]) == (code[i], stand[i]):       # a row of the same is one plate
                        n += 1
                    c = WALK_RGBA[code[i]]
                    if c[3]:
                        y = stand[i] if code[i] in (W_WALK, W_SWIM) else isl.top_h[(tz * 32 + z) * isl.width + tx * 32 + x] + 1
                        out += GHOST.pack(ox + x, y, oz + z, n, 0.05, 1, *c[:3], 105, *c[:3], 0)
                    x += n
            for x0, z0, x1, z1 in walk_tile(isl, tx, tz)[1]:
                x, z = x0 - tx * 32, z0 - tz * 32
                a = max(stand[min(1023, max(0, k))] for k in ((z * 32 + min(31, x)), (min(31, z) * 32 + max(0, x - 1)), (max(0, z - 1) * 32 + min(31, x))))
                out += GHOST.pack(ox + x - 0.06, a, oz + z - 0.06, x1 - x0 + 0.12, 0.12, z1 - z0 + 0.12, 255, 70, 70, 235, 255, 70, 70, 0)
            self.walks[key] = bytes(out)
        return self.walks[key]

    def act_find(self, a):
        self.find(a['text']) if a['text'].strip() else self.close_find()

    def act_find_pick(self, a):
        n = a.get('n')
        self.only, self.at = self.matches[n] if n is not None and n < len(self.matches) else None, -1
        self.remark()
        if self.only:
            self.act_find_step({'by': 1})

    def act_find_step(self, a):
        """To the next (or the one before) of the matches."""
        n = len(self.stops)
        if n:
            self.at = (0 if a['by'] > 0 else n - 1) if self.at < 0 else (self.at + a['by']) % n
            x0, z0, x1, z1, y = self.stops[self.at]
            self.look_at(x0, y, z0, x1, z1)

    def look_at(self, x0, y, z0, x1=None, z1=None):
        """The page's camera goes there."""
        ox, oz = self.zone.box[:2]
        x1, z1 = x0 if x1 is None else x1, z0 if z1 is None else z1
        self.goto = {'look': [(x0 + x1 + 1) / 2 - ox, y + 0.5, (z0 + z1 + 1) / 2 - oz], 'size': max(x1 - x0, z1 - z0) + 1}

    def act_find_select(self, a):
        isl = self.isl()
        handles = [h for m in ([self.only] if self.only else self.matches) for h in m.handles if h in isl.by_handle]
        self.set_tool('select')
        self.selection, self.sel_box, self.sel_habitat = handles, None, None

    def _where(self, a):
        """The arguments of Replace: {zone or None for all of them, where: 'all', 'surface', 'area', 'layer'}"""
        zones, k = self.isl().zones, a.get('zone')
        out = {'chunks': zones[k].chunks if k is not None else None}
        if a.get('where') == 'surface':
            out['surface'] = True
        elif a.get('where') == 'area' and self.sel_box:
            out['box'] = self.sel_box
            if self.sel_ys:
                out.update(y0=self.sel_ys[0], y1=self.sel_ys[1])
        elif a.get('where') == 'layer' and self.view_mode == 'layer':
            out.update(y0=self.view_y, y1=self.view_y)
        return out

    def get_replace(self, a):
        """What Replace shows: the blocks that are there, the ones that can take their place, and how many would change."""
        isl, where = self.isl(), self._where(a)
        kinds = {b: it for b, it, _ in pi.paintable_blocks()}
        here = [{'id': b, 'count': n} for b, n in isl.block_counts(where['chunks']).most_common() if b in kinds and isl.cls_table[b] == pi.C_SOLID]
        places = [['all', tr('Everywhere in it')], ['surface', tr('Only on the surface')]]
        if self.sel_box:
            x0, z0, x1, z1 = self.sel_box
            ys = f', Y {self.sel_ys[0]} to {self.sel_ys[1]})' if self.sel_ys else ')'
            places.append(['area', tr(f'Only in the selected area ({x1 - x0 + 1} × {z1 - z0 + 1}' + ys)])
        if self.view_mode == 'layer':
            places.append(['layer', tr(f'Only at Y {self.view_y}')])
        src, dst = a.get('src'), a.get('dst')
        n = isl.count_replace(src, **where) if src is not None else 0
        text = 'Pick the block to replace' if src is None else 'Pick the new block' if dst is None else 'Pick two different blocks' if src == dst \
            else f'{n:,} block{"s" if n != 1 else ""} will change' if n else 'None there'
        return {'here': here, 'places': places, 'zone': isl.zones.index(self.zone), 'text': tr(text), 'can': n > 0 and dst is not None and src != dst}

    def act_replace(self, a):
        self.replace_all(int(a['src']), int(a['dst']), self._where(a))

    # ---------------------------------------------------------------- the lists of the panels
    def get_items(self, a):
        """What can be placed, once per save."""
        out = []
        for item, var, (w, h, d) in self.placeable():
            if not self.knows('variation', var) or pit.copy_of(item):
                continue
            name, note = ps.item_name(item), pit.note(item)
            out.append({'id': var, 'item': item, 'name': tr(name), 'note': tr(note), 'find': f'{i18n.hay(name)} {i18n.hay(note or "")}',
                        'category': pit.catalogue_category(item), 'picture': pages.item_picture(item), 'glyph': pit.CAT_GLYPH[pit.category(item)],
                        'parts': pi.paint_parts(item) or 0, 'quest': pit.quest_only(item), 'size': tr(f'{w} × {d}, {h} high')})
        return {'items': out, 'categories': [{'id': k, 'name': tr(n)} for k, n in pit.CATALOGUE], 'colours': pages.colours()}

    def get_blocks(self, a):
        rows = sorted(pi.paintable_blocks(), key=lambda t: (t[2], i18n.sort_key(ps.item_name(t[1]))))
        return {'blocks': [{'id': b, 'name': tr(ps.item_name(it)), 'find': i18n.hay(ps.item_name(it)), 'picture': pages.item_picture(it),
                            'glyph': pit.CAT_GLYPH[pit.category(it)], 'paint': bool(pi.takes_paint(b)), 'ground': k == pi.K_TERRAIN}
                           for b, it, k in rows if self.knows('item', it)]}

    def get_recipes(self, a):
        self.load_recipes()
        have = {h.type for h in self.isl().habitats}
        out = []
        for key, r in self.recipes.items():
            if not self.knows('habitat', r.get('type')):
                continue
            needs = self.recipe_needs(r)
            item = next((p['item'] for p in r['parts'] if p['kind'] == 'item'), 0)
            notes = self.recipe_notes(r)
            out.append({'id': key, 'name': tr(r['name']), 'find': '\n'.join([i18n.hay(r['name']), *map(i18n.hay, needs)]), 'have': r.get('type') in have,
                        'picture': pages.item_picture(item), 'needs': [tr(n) for n in needs] + ([tr(f'Also: {"; ".join(notes)}')] if notes else [])})
        return {'recipes': out}

    def get_blueprints(self, a):
        def row(bp, key):
            items = ', '.join(f'{n} × {tr(ps.item_name(i))}' for i, n in bp.top_items())
            return {'id': key, 'name': bp.name, 'about': tr(bp.describe()), 'items': items, 'source': bp.source, 'picture': self.thumb(bp)}
        self._saved = {bp.path: bp for bp in pbp.list_saved()}
        out = [row(self.clip, 'clip')] if self.clip else []
        return {'blueprints': out + [row(bp, p) for p, bp in self._saved.items()], 'folder': pbp.folder()}

    _saved = {}

    def thumb(self, bp, size=64):
        """A blueprint from above as a small PNG (data: address): its highest blocks, then its objects."""
        import io
        from PIL import Image
        from gui.maprender import look, paint_rgb
        cache = self.__dict__.setdefault('_thumbs', {})
        key = (bp.path, bp.name, len(bp.objects), len(bp.blocks), bp.w, bp.d)
        if key in cache:
            return cache[key]
        im = Image.new('RGBA', (bp.w, bp.d), (29, 79, 134, 255))
        lk, top, px_ = look(), {}, im.load()
        for x, y, z, c in bp.blocks:
            if (x, z) not in top or y > top[x, z]:
                top[x, z] = y
                px_[x, z] = (*lk.color(c & pi.ID_MASK), 255)
        for o in sorted(bp.objects, key=lambda o: o['y']):
            _, w, _, d = pi.part_size(o['var'])
            x0, z0, x1, z1 = pi.box_of(o['x'], o['z'], o['dir'], w, d)
            c = paint_rgb(pi.unpack_paint(o['extra'])[0]) or (lk.item_color(o['item']) if o['item'] else (176, 166, 150))
            for x in range(max(0, x0), min(bp.w - 1, x1) + 1):
                for z in range(max(0, z0), min(bp.d - 1, z1) + 1):
                    px_[x, z] = (*c, 255)
        k = size / max(bp.w, bp.d)
        im = im.resize((max(1, round(bp.w * k)), max(1, round(bp.d * k))), Image.NEAREST)
        f = io.BytesIO()
        im.save(f, 'PNG')
        cache[key] = 'data:image/png;base64,' + base64.b64encode(f.getvalue()).decode('ascii')
        return cache[key]

    def _blueprint(self, key):
        bp = self.clip if key == 'clip' else self._saved.get(key)
        if bp is None:
            raise ValueError('That blueprint is gone.')
        return bp

    def act_blueprint(self, a):
        """{do: choose, save, rename, delete, import, clean; id; name...}"""
        do = a['do']
        if do == 'choose':
            self.paste_bp, self.paste_rot, self.paste_lift = self._blueprint(a['id']), 0, 0
            return
        if do == 'save':            # the selection, or the copy
            bp = self.clip if a.get('id') == 'clip' else self.capture_selection()
            bp = pbp.Blueprint(a['name'].strip(), bp.w, bp.d, bp.objects, bp.blocks, bp.source, bp.created)
            pbp.save_new(bp)
            return self.say(f'Blueprint saved: {bp.name}')
        if do == 'import':
            bp = pbp.Blueprint.from_dict(a['data'])
            pbp.save_new(bp)
            return self.say(f'Imported blueprint: {bp.name}')
        bp = self._blueprint(a['id'])
        if do == 'rename' and bp.path:
            bp.name = a['name'].strip()
            bp.save(bp.path)
        elif do == 'delete' and bp.path:
            os.remove(bp.path)
            if self.paste_bp is bp:
                self.paste_bp = self.paste_plan = None
        elif do == 'clean':         # {how: new (with a name), over or copy}: what its clean-up keeps
            how, res = a['how'], self.cleaner and self.cleaner.bp is bp and self.cleaner.st.result((a.get('name') or '').strip() or bp.name)
            if not res:
                raise ValueError('Nothing would be left')
            if how == 'copy':
                self.clip = res
                self.say(f'Copy cleaned: {res.describe()}. Ctrl+V to paste.', 'info')
            else:
                res.save(bp.path) if how == 'over' and bp.path else pbp.save_new(res)
                self.say(f'Blueprint saved: {res.name}  ({res.describe()})')
            self.paste_bp, self.paste_plan, self.cleaner = res, None, None

    # ---------------------------------------------------------------- small scenes beside the map
    def library(self):
        """The game models, or None: not built, or damaged."""
        models = self.scene.models
        return models.lib if models is not None else md.library() if md.built() else None

    def get_item_model(self, a):
        """One item for the preview of the Items tool: {tag, var, extra, have: the variation the page still has from the
        last time}. {none}: it has no game model."""
        var, extra, lib = int(a['var']), int(a.get('extra') or 0), self.library()
        item = pi.part_size(var)[0]
        if lib is None or item not in lib.items:
            return {'none': True}
        plate = ((62, 80, 102), (88, 112, 140)) if a.get('plate', True) else (None, None)
        sb = item_scene(var, extra, lib.models[lib.items[item][0]][0], *plate, plate=plate[0] is not None)
        old = self._item_model
        if old is not None and old[0] == var == a.get('have') and old[1].models.lib is lib:
            small = old[1]
            small.isl.set_objects(sb.objects)
            bufs, info = small.changes((), True)
            info = {'changes': info}
        else:
            small = Small(sb, lib)
            bufs, info = small.all()
        if a.get('plate', True):
            self._item_model = var, small
        self.session.beside(a['tag'], bufs)
        return info

    _item_model = None          # (variation, its scene) that the page's preview shows

    def get_clean(self, a):
        """The clean-up of a blueprint (cleaner.py): {open: id} starts it, {do: ...} is something in its dialog, {close} ends it."""
        if a.get('close'):
            self.cleaner = None
            return {}
        info = {}
        if a.get('open'):
            self.cleaner = Cleaner(self._blueprint(a['open']), self.library())
            bufs, info = self.cleaner.small.all()
            self.session.beside(a['tag'], bufs)
        elif self.cleaner is None:
            raise ValueError('That blueprint is gone.')
        else:
            self.cleaner.do(a, self._hit_beside)
        bufs, m = self.cleaner.reply(GHOST.pack)
        self.session.beside(a['tag'], bufs)
        return {**info, **m}

    cleaner = None

    @staticmethod
    def _hit_beside(isl, zone, ray, plane):
        return first_hit(isl, zone, ray, liquids=True) if plane is None else m3.plane_hit(ray, plane)

    # ---------------------------------------------------------------- residents and their homes
    def get_residents(self, a):
        """Who lives on this island, and who can move into the chosen habitat (movers)."""
        c, mine = self.c, self.habitats_by_area().get(self.area, {})
        ox, oz = self.zone.box[:2]
        here = [{'id': i, 'name': tr(name), 'picture': pages.face(i), 'at': [x - ox + 0.5, y, z - oz + 0.5]} for i, name, x, y, z in px.homes_on(c, self.area)
                if (x >> 5, z >> 5) in self.zone.chunks]
        out, h = [], self.habitat_shown()
        if h is not None:
            for i in c.villagers():
                t, uid, area = px.home_of(c, i)
                if i == px.occupant(c, self.area, h.uid) or t not in (px.HOME_NONE, px.HOME_HABITAT):
                    continue
                none = t == px.HOME_NONE or not uid
                where = 'Without a habitat' if none else mine[uid].name if area == self.area and uid in mine else ps.name_of(ps.AREA_NAMES, area, 'another island')
                name = ps.name_of(ps.VILLAGER_NAMES, i, 'Resident')
                out.append({'id': i, 'name': f'{tr(name)}  ·  {tr(where)}', 'find': f'{i18n.hay(name)} {i18n.hay(where)}', 'picture': pages.face(i), 'order': 0 if none else 1 if area == self.area else 2})
        return {'here': here, 'movers': out}

    def habitat_shown(self):
        """The habitat the panel is about: the one chosen, or the one the only chosen object belongs to."""
        isl = self.isl()
        if len(self.selection) == 1 and self.selection[0] in isl.by_handle:
            o = isl.by_handle[self.selection[0]]
            return self.habitat_at(o.x, o.z)
        return self.sel_habitat if not self.selection and self.sel_box is None else None

    def act_move_in(self, a):
        h = self.habitat_shown()
        if h is not None:
            self.move_resident(int(a['id']), h)

    def act_home(self, a):
        """A resident's pin dragged over the map: {id, ray} while it moves, {drop} at the end."""
        if a.get('drop'):
            hd, self.home_drag = self.home_drag, None
            if hd and hd['target'] is not None and not hd['why']:
                self.move_resident(hd['index'], hd['target'])
            return
        hit = self.hit_at(self.to_world(a['ray']), False, True)
        i, h = int(a['id']), hit and self.habitat_at(hit.x, hit.z)
        name = ps.name_of(ps.VILLAGER_NAMES, i, 'Resident')
        hd = self.home_drag = dict(index=i, target=h, why='none', text=f'Drop {name} on a habitat')
        if h is None:
            return
        occ = px.occupant(self.c, self.area, h.uid)
        if h.home == (0, 0, 0):
            hd['text'] = 'Not complete: nobody can live here'
        elif occ == i:
            hd['text'] = f'{name} already lives here'
        else:
            hd['why'] = None
            hd['text'] = f'Move {name} into the {h.name}' if occ is None else f'Swap homes with {ps.name_of(ps.VILLAGER_NAMES, occ, "them")}'

    # ---------------------------------------------------------------- whole islands
    def act_layout_save(self, a):
        isl = self.isl()
        blob = isl.to_bytes()
        isl.validate(blob)
        name = f'{isl.name} {datetime.datetime.now():%Y-%m-%d %H%M}.pkisland'
        with open(os.path.join(a['folder'], name), 'wb') as f:
            f.write(blob)
        self.say(f'Layout saved: {name}')

    def get_layout_text(self, a):
        return {'text': tr(f'Replace all of {self.isl().name} with this layout?\n\n'
                           '•  Ground, buildings, objects and habitats are replaced\n'
                           '•  Residents keep their homes: move them if a habitat is gone\n'
                           '•  Undo puts the island back\n'
                           '•  Not tested in the game yet')}

    def act_layout_load(self, a):
        """{data: the file in base64, name}. Everything may change: the page opens the area again (goto)."""
        isl = self.isl()
        try:
            n = isl.load_layout(base64.b64decode(a['data']))
        except (ps.FormatError, ValueError, struct.error) as e:
            isl.rollback()
            raise ValueError(f'Cannot load the layout: {e}') from None
        if not n:
            return self.say('That layout is the same as the island now.')
        self.selection, self.sel_habitat, self.sel_box = [], None, None
        self.commit(f'Loaded layout {os.path.splitext(a["name"])[0]}')
        self.goto = {'open': True}

    def act_picture(self, a):
        """{folder, data}: what the page's map shows, as a PNG."""
        path = os.path.join(a['folder'], f'{self.isl().name} {datetime.datetime.now():%Y-%m-%d %H%M%S}.png')
        with open(path, 'wb') as f:
            f.write(base64.b64decode(a['data']))
        self.say(f'Map exported: {path}')

    # ---------------------------------------------------------------- what the page shows
    def to_world(self, ray):
        """The page's ray [x, y, z, dx, dy, dz], in blocks of the area shown, as (origin, unit direction) in world cells."""
        ox, oz = self.zone.box[:2]
        x, y, z, dx, dy, dz = map(float, ray)
        n = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        return (x + ox, y, z + oz), (dx / n, dy / n, dz / n)

    def tip(self):
        """What the pointer is on, for the box beside it."""
        hit = self.last_hit
        if hit is None or hit.y is None or self.drag or self.pick_cut or self.tool not in ('select', 'pick'):
            return None
        isl, o = self.isl(), hit.obj
        if o:
            colour, note = None, pit.note(o.item)
            if pi.dyeable(o.item) or o.paint[0] in pi.PAINT_COLORS:
                colour = [tr(self.paint_words(o.paint, pi.paint_parts(o.item) or 1)), pi.PAINT_COLORS[o.paint[0]][1] if o.paint[0] in pi.PAINT_COLORS else None]
            return {'name': tr(o.name) + (f'  ·  {tr(note)}' if note else ''), 'at': [o.x, o.y, o.z], 'colour': colour}
        if not hit.bid:
            return None
        n = pi.cell_paint(isl.get_cell(hit.x, hit.y, hit.z)) if pi.takes_paint(hit.bid) else 0
        return {'name': tr(pi.block_name(hit.bid)), 'at': [hit.x, hit.y, hit.z],
                'colour': [tr(pi.paint_label(n)), pi.PAINT_COLORS[n][1] if n else None] if pi.takes_paint(hit.bid) else None}

    def about(self):
        """The selection in words, and what can be done with it."""
        isl, c = self.isl(), self.c
        sel = [isl.by_handle[h] for h in self.selection if h in isl.by_handle]
        lines, picture, name, dye = [], None, 'Nothing selected', None
        if sel:
            if len(sel) == 1:
                o = sel[0]
                name, picture, note = o.name, pages.item_picture(o.item), pit.note(o.item)
                col = isl.column(o.x, o.z)
                above = o.y - (col[2] + 1) if col else 0
                hab = self.habitat_at(o.x, o.z)
                lines = [note, (f'Item ID {o.item}  ·  ' if o.item else '') + f'{o.w} × {o.dp} blocks, {o.h} high',
                         f'X {o.x}   Y {o.y}   Z {o.z}   ·   faces {pi.DIR_NAMES[o.dir]}',
                         f'{above} block{"s" if above != 1 else ""} above the ground' if above > 0 else '',
                         f'Part of the habitat "{hab.name}"' if hab else '']
            else:
                cnt = Counter(o.name for o in sel)
                name = f'{len(sel)} objects'
                lines = [', '.join(f'{n} × {tr(k)}' for k, n in cnt.most_common(3)) + ('…' if len(cnt) > 3 else ''),
                         'Moves, turns and deletes apply to all of them.']
            dyes = [o for o in sel if pi.dyeable(o.item)]
            if dyes:
                n = max(pi.paint_parts(o.item) or 1 for o in dyes)
                same = [{o.paint[k] for o in dyes if k < (pi.paint_parts(o.item) or 1)} for k in range(n)]
                dye = {'parts': n, 'paint': [next(iter(v)) if len(v) == 1 else None for v in same],
                       'note': tr(f'Applies to {len(dyes)} of {len(sel)}: the others cannot be dyed.') if len(dyes) < len(sel) else ''}
        elif self.sel_box is not None:
            x0, z0, x1, z1 = self.sel_box
            name, lines = f'Area {x1 - x0 + 1} × {z1 - z0 + 1}', ['No objects in it']
        elif self.sel_habitat is not None:
            h = self.sel_habitat
            name, lines = h.name, [f'Habitat  ·  {h.max[0] - h.min[0] + 1} × {h.max[2] - h.min[2] + 1} blocks']
        else:
            lines = ['Click an object or the ground to use it' if self.tool == 'pick' else 'Click an object or habitat  ·  Shift-drag a box']
        area = None
        if self.sel_box is not None:
            lines += self.area_text().split('\n')
            area = {'box': self.area_full(), 'limits': self.area_limits(), 'all': self.sel_ys is None, 'whole': self.whole_only, 'blocks': self.blocks_too}
        habitat, h = None, self.habitat_shown()
        if h is not None:
            i, ok = px.occupant(c, self.area, h.uid), h.home != (0, 0, 0)
            who = ps.name_of(ps.VILLAGER_NAMES, i, 'Resident') if i is not None else None
            habitat = {'text': tr(f'Home of {who}' if who else 'Nobody lives here yet' if ok else 'Not complete: nobody can live here'), 'can': ok,
                       'move': tr('Swap in another resident…' if who else 'Move a resident in…')}
        return {'name': tr(name), 'glyph': self.glyph('item', sel[0].item) if len(sel) == 1 else '', 'lines': [tr(s) for s in lines if s], 'picture': picture, 'count': len(sel), 'area': area, 'dye': dye, 'habitat': habitat}

    @staticmethod
    def glyph(kind, item):
        """What stands for something without a picture."""
        return '⌂' if kind in ('habitat', 'resident') else pit.CAT_GLYPH[pit.category(item)] if item else '▦'

    def broken(self):
        """How many objects do not work in the game; counted again only after an edit."""
        isl = self.isl()
        key = len(isl.history), isl.objects_version
        if getattr(self, '_broken', (None,))[0] != key:
            self._broken = key, isl.needs_repair()
        return self._broken[1]

    def panel(self):
        """All the page's panels show about the tools."""
        t, isl = self.tool, self.isl()
        out = {'tool': t, 'hint': tr(self.hint_text()), 'view': {'mode': self.view_mode, 'y': self.view_y}, 'pick_cut': self.pick_cut,
               'carry': bool(self.drag and self.drag.get('carry')), 'clip': self.clip is not None, 'water': self.opts['water'], 'repair': self.broken(),
               'shape': self.shape(), 'thing': None, 'about': self.about() if t in ('select', 'pick') else None}
        if t == 'place':
            var = self.place_var
            item = pi.part_size(var)[0] if var else 0
            self.previewed = list(self.preview_of(self.previewed))
            out['thing'] = {'var': var, 'dir': self.place_dir, 'paint': self.item_paint, 'part': self.item_part, 'dye': self.dye_only,
                            'parts': 3 if self.dye_only else pi.paint_parts(item) or 0 if item else 0, 'preview': self.previewed}
        elif t == 'paint':
            out['thing'] = {'block': self.paint_block, 'colour': self.block_color, 'paints': bool(pi.takes_paint(self.paint_block)), 'op': self.op3d,
                            'size': self.brush, 'repaint': self.repaint, 'same': self.fill_same_height}
        elif t == 'height':
            out['thing'] = {'mode': self.height_mode, 'y': self.flatten_y, 'size': self.height_brush}
        elif t == 'habitat':
            out['thing'] = {'recipe': str(self.recipe['dex']) if self.recipe else None, 'turn': self.stamp_rot}
        elif t == 'stamp':
            bp = self.paste_bp
            out['thing'] = {'id': None if bp is None else 'clip' if bp is self.clip else bp.path, 'turn': self.paste_rot, 'lift': self.paste_lift,
                            'level': self.paste_level, 'clear': self.clearing}
        if self.matches or self.query:
            ch = [self.only] if self.only else self.matches
            blocks = [m for m in ch if m.kind == 'block' and any(pi.block_kind(b) in (pi.K_TERRAIN, pi.K_BUILD) for b in m.bids)]
            words = {'resident': lambda m: 'home', 'habitat': lambda m: f'{m.n} habitat{"s" if m.n != 1 else ""}', 'item': lambda m: f'{m.n:,} placed',
                     'block': lambda m: f'{m.n:,} block{"s" if m.n != 1 else ""}'}
            counts = isl.block_counts() if len(blocks) == 1 else {}
            out['find'] = {'text': self.query, 'matches': [{'name': tr(m.name), 'what': tr(words[m.kind](m)), 'kind': m.kind, 'picture': pages.face(m.item)
                           if m.kind == 'resident' else pages.item_picture(m.item), 'glyph': self.glyph(m.kind, m.item)} for m in self.matches[:200]],
                           'only': self.matches.index(self.only) if self.only else None, 'select': sum(len(m.handles) for m in ch),
                           'block': max((b for b in blocks[0].bids), key=lambda b: counts[b]) if len(blocks) == 1 else None, 'stops': len(self.stops), 'at': self.at}
        return out

    previewed = (None, 0)

    def ghosts(self):
        boxes, tag = self.previews3d()
        ox, oz = self.zone.box[:2]
        if self.home_drag:
            h, tag = self.home_drag['target'], (self.home_drag['text'], self.look['danger' if self.home_drag['why'] else 'accent'])
            if h is not None:
                (x0, y0, z0), (x1, y1, z1) = h.min, h.max
                c = mw.rgb(tag[1])
                boxes = boxes + [(x0, y0, z0, x1 - x0 + 1, y1 - y0 + 1, z1 - z0 + 1, c + (60,), c + (250,))]
        return b''.join(GHOST.pack(x - ox, y, z - oz, w, h, d, *f, *e) for x, y, z, w, h, d, f, e in boxes[:MAX_GHOSTS]), \
            [tr(tag[0]), tag[1]] if tag and tag[0] else None

    def reply(self):
        """(buffers, message) since the last reply. Only what is different is in it."""
        bufs, m = {}, {'tag': None, 'tip': None, 'taken': self.taken, 'rest': self.fill_wanted, 'grip': self.hover_handle is not None}
        if self.cols or self.objects:
            cols, objects, self.cols, self.objects = self.cols, self.objects, set(), False
            bufs, m['changes'] = self.scene.changes(cols, objects)
            m['edited'] = True
        ghosts, m['tag'] = self.ghosts()
        for name, data in (('ghosts', ghosts), ('marks', self.marks)):
            if data != self.sent[name]:
                self.sent[name] = bufs[name] = data
        m['tip'] = self.tip() if not m['tag'] else None
        panel = self.panel()
        if panel != self.sent['panel']:
            self.sent['panel'] = m['panel'] = panel
        if self.said:
            m['said'], self.said = [[tr(t), k] for t, k in self.said], []
        if self.menu:
            m['menu'], self.menu = self.menu, None
        if self.goto:
            m['goto'], self.goto = self.goto, None
        return bufs, m
