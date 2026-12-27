// The pointer over the map: which button does what, and the talk with the tools behind it. The left button is the tool's; what it does
// not use turns the camera (or moves the flat map). The middle button turns, the right one moves the view, and a click with it is the
// tool's second action. The tools get one message at a time: while one is on its way only the newest place is kept, so a slow edit
// never leaves a queue behind.
export class Pointer {
  constructor(o) {
    Object.assign(this, o);           // canvas, map(), labels(), tool(), send(message), home(args), tag(tag, tip, at)
    this.at = [0, 0];                 // where it is, in the window
    this.inside = false;
    this.down = new Map();            // pointers that are down: id -> [x, y]
    this.drag = null;                 // { mode: 'asking', 'tool', 'camera' or 'home', button, from, last, moved, who }
    this.number = 0;
    this.reset();
    this.events = ['pointerdown', 'pointermove', 'pointerup', 'pointercancel', 'pointerleave', 'contextmenu', 'dblclick', 'wheel', 'pad-pointer'];
    this.canvas.style.touchAction = 'none';
    for (const n of this.events) this.canvas.addEventListener(n, this, n === 'wheel' ? { passive: false } : undefined);
  }

  dispose() { for (const n of this.events) this.canvas.removeEventListener(n, this); clearTimeout(this.resting); clearTimeout(this.settling); }

  /** A new area: nothing is on its way any more. */
  reset() {
    this.waiting = null;              // the number of the message that is not answered yet
    this.queue = [];
    this.move = null;
    this.seen = null;
    clearTimeout(this.resting);
  }

  cancel() { if (this.drag?.mode === 'home') { this.drag = null; this.home({ drop: true }); } }

  handleEvent(e) { this[`on_${e.type.replace('-', '_')}`]?.(e); }

  place(x, y) { const r = this.canvas.getBoundingClientRect(); return [(x - r.left) / r.width, (y - r.top) / r.height]; }

  // ---------------------------------------------------------------- messages
  tell(kind, e = null) {
    // a page that is not shown has no size: then only 'leave' can be told, and that needs no place
    const ray = kind === 'leave' || !this.canvas.getBoundingClientRect().width ? null : this.map()?.sight(...this.place(...this.at));
    if (!ray && kind !== 'leave') return;
    const m = { kind, ray, shift: !!e?.shiftKey, ctrl: !!(e?.ctrlKey || e?.metaKey) };
    if (kind === 'move') this.move = m;
    else {
      if (this.move && kind !== 'leave') this.queue.push(this.move);
      this.move = null;
      this.queue.push(m);
    }
    this.pump();
  }

  pump() {
    if (this.waiting != null || !this.map()) return;
    const m = this.queue.shift() ?? this.move;
    if (!m) return;
    if (m === this.move) this.move = null;
    this.waiting = ++this.number;
    this.send({ ...m, n: this.waiting });
  }

  /** What came back. Messages without a number are about something else (a button, an undo). */
  answer(m) {
    if (m.n === this.waiting && m.n != null) {
      this.waiting = null;
      if (m.taken != null && this.drag?.mode === 'asking') {
        this.drag.mode = m.taken ? 'tool' : 'camera';
        if (!m.taken) this.steer(...this.drag.from, ...this.drag.last, this.drag);
      }
    }
    if (this.inside || this.drag) this.tag(m.tag, m.tip, this.at);
    else this.tag(null, null, this.at);
    const mode = this.drag?.mode, tool = this.tool();
    this.canvas.style.cursor = m.grip ? 'pointer' : mode === 'camera' ? 'grabbing' : tool === 'select' ? '' : 'crosshair';
    clearTimeout(this.resting);
    if (m.rest) this.resting = setTimeout(() => this.tell('rest'), 60);
    this.pump();
  }

  /** The picture was drawn: when the camera moved, the pointer is over something else once it is still. */
  drawn(viewProj) {
    const s = viewProj.join();
    if (s === this.seen) return;
    this.seen = s;
    clearTimeout(this.settling);
    if (this.padHeld) return this.tell('move');
    if (this.inside && !this.drag) this.settling = setTimeout(() => this.tell('move'), 90);
  }

  // ---------------------------------------------------------------- the camera
  steer(x0, y0, x1, y1, d) {
    const map = this.map(), dx = x1 - x0, dy = y1 - y0;
    if (!map || (!dx && !dy)) return;
    map.camera.speed = 14;
    if (d.pan) map.camera.pan(dx, dy); else map.camera.turn(dx, dy);
    map.draw();
  }

  on_pointerdown(e) {
    e.preventDefault();
    this.canvas.focus({ preventScroll: true });
    this.canvas.setPointerCapture(e.pointerId);
    this.down.set(e.pointerId, [e.clientX, e.clientY]);
    this.at = [e.clientX, e.clientY];
    if (!this.map()) return;
    if (this.drag) this.end(e);                    // a second button or finger: both together work the camera
    const both = this.down.size > 1 || (e.buttons & 3) === 3;
    const d = this.drag = { mode: 'camera', button: both ? -1 : e.button, from: this.at, last: this.at, moved: false, pan: !both && (e.button === 2 || e.shiftKey && e.button === 1) };
    if (d.button !== 0 || e.altKey) return;
    const r = this.canvas.getBoundingClientRect(), who = this.tool() === 'select' && !e.shiftKey && !e.ctrlKey ? this.labels()?.at(e.clientX - r.left, e.clientY - r.top) : null;
    if (who) Object.assign(d, { mode: 'home', who: who.who });
    else { d.mode = 'asking'; this.tell('down', e); }
  }

  on_pointermove(e) {
    this.inside = true;
    this.canvas.parentElement.classList.remove('pe-pad');
    const d = this.drag, wide = this.down.size === 2 ? this.spread() : 0;
    if (this.down.has(e.pointerId)) this.down.set(e.pointerId, [e.clientX, e.clientY]);
    this.at = [e.clientX, e.clientY];
    if (!d) return this.tell('move', e);
    const last = d.last;
    d.last = this.at;
    if (Math.hypot(e.clientX - d.from[0], e.clientY - d.from[1]) > 4) d.moved = true;
    if (d.mode === 'tool') this.tell('move', e);
    else if (d.mode === 'home') { if (d.moved) this.carry(d); }
    else if (d.mode === 'camera' && this.down.size === 2) {
      this.steer(...last, ...this.at, { pan: true });
      this.map()?.camera.zoom(Math.log(Math.max(1, wide) / Math.max(1, this.spread())) / Math.log(0.82));
    } else if (d.mode === 'camera' && (d.moved || d.button !== 2)) this.steer(...last, ...this.at, d);
  }

  spread() { const [a, b] = [...this.down.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); }

  /** A resident's picture pulled over the map, one message at a time as well. */
  async carry(d) {
    if (d.busy) return;
    d.busy = true;
    await this.home({ id: d.who, ray: this.map().sight(...this.place(...this.at)) });
    d.busy = false;
    if (this.drag === d && d.told !== String(this.at)) { d.told = String(this.at); this.carry(d); }
  }

  end(e) {
    const d = this.drag;
    this.drag = null;
    if (!d) return;
    if (d.mode === 'tool' || d.mode === 'asking') this.tell('up', e);
    else if (d.mode === 'home') { if (d.moved) this.home({ drop: true }); }
    else if (d.button === 2 && !d.moved) this.tell('right', e);
  }

  on_pointerup(e) {
    this.down.delete(e.pointerId);
    this.at = [e.clientX, e.clientY];
    if (e.buttons && this.drag?.button === -1) return;         // one of two buttons came up: the other keeps moving the camera
    this.end(e);
    if (!this.waiting) this.tell('move', e);
  }

  on_pointercancel(e) { this.down.delete(e.pointerId); this.end(e); }

  on_pointerleave() { this.inside = false; if (!this.drag) { this.tell('leave'); this.tag(null, null, this.at); } }

  on_contextmenu(e) { e.preventDefault(); }

  on_dblclick(e) {
    const map = this.map(), p = ['select', 'pick'].includes(this.tool()) && map?.pointAt(...this.place(e.clientX, e.clientY));
    if (!p) return;
    map.camera.set({ target: p, dist: Math.min(map.camera.aim().dist, 70) });
    map.draw();
  }

  on_wheel(e) {
    e.preventDefault();
    const map = this.map();
    if (!map || !e.deltaY) return;
    const steps = (-e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 600 : 1)) / 100;
    map.camera.speed = 14;
    map.camera.zoom(steps, steps > 0 ? map.pointAt(...this.place(e.clientX, e.clientY)) : null);
    map.draw();
  }

  /** The launcher's controller support: the tools work in the middle of the picture (a cross shows it). Left stick: move, right stick:
   *  turn, A: the left button, X: the right one, X with the right stick: zoom. */
  on_pad_pointer({ detail: { x, y, scrollX, scrollY, ms, down, up = [] } }) {
    const map = this.map();
    if (!map) return;
    const r = this.canvas.getBoundingClientRect();
    this.canvas.parentElement.classList.add('pe-pad');
    this.at = [r.left + r.width / 2, r.top + r.height / 2];
    this.inside = true;
    if (down.includes(2)) this.padZoom = 0;
    if (x || y) map.camera.pan(-x * ms * 0.6, -y * ms * 0.6);
    if ((scrollX || scrollY) && this.padZoom != null) { map.camera.zoom(-scrollY * ms * 0.008); this.padZoom++; }
    else if (scrollX || scrollY) map.camera.turn(-scrollX * ms * 0.35, scrollY * ms * 0.35);
    if (down.includes(0)) { this.padHeld = true; this.tell('down'); }
    if (up.includes(0) && this.padHeld) { this.padHeld = false; this.tell('up'); }
    if (up.includes(2)) { if (this.padZoom === 0) this.tell('right'); this.padZoom = null; }
    map.draw();
  }
}
