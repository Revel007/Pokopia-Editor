// The small map in the corner of the flat map: the whole area, with a frame around what is on the screen. A click or a drag goes there.
const LATER = 300;

export class MiniMap {
  /** map(): the Map3D, or null while there is none. */
  constructor(canvas, map) {
    this.canvas = canvas;
    this.map = map;
    this.on = false;
    const go = (e) => {
      const m = this.map(), r = canvas.getBoundingClientRect();
      if (!m || !this.area) return;
      const [x0, z0, w, d] = this.area, [, y] = m.camera.aim().target;
      m.camera.speed = 30;
      m.camera.set({ target: [x0 + ((e.clientX - r.left) / r.width) * w, y, z0 + ((e.clientY - r.top) / r.height) * d] });
      m.draw();
    };
    canvas.addEventListener('pointerdown', (e) => { if (e.button) return; e.preventDefault(); canvas.setPointerCapture(e.pointerId); go(e); });
    canvas.addEventListener('pointermove', (e) => { if (canvas.hasPointerCapture(e.pointerId)) go(e); });
  }

  /** How big it may be on this map. */
  size() { return Math.round(Math.max(96, Math.min(176, this.map().canvas.clientHeight * 0.3))); }

  show(on) {
    this.on = on;
    this.canvas.hidden = !on;
    if (on && this.old) this.make();
  }

  /** The island looks different: a new picture, in a moment (edits follow each other quickly). now: at once. */
  stale(now = false) {
    this.old = true;
    clearTimeout(this.timer);
    if (now) this.make(); else this.timer = setTimeout(() => this.make(), LATER);
  }

  make() {
    const m = this.map();
    if (!this.on || !m?.scene) return;
    this.old = false;
    const SIZE = this.made = this.size(), margin = 8, [w, d] = m.scene.info.size, k = window.devicePixelRatio || 1;
    this.area = [-margin, -margin, w + 2 * margin, d + 2 * margin];
    const scale = (SIZE * k) / Math.max(this.area[2], this.area[3]);
    this.image = m.picture(...m.above(scale, margin), false);
    Object.assign(this.canvas, { width: this.image.width, height: this.image.height });
    Object.assign(this.canvas.style, { width: `${this.image.width / k}px`, height: `${this.image.height / k}px` });
    this.frame();
  }

  /** Draws the frame where the map looks now. */
  frame() {
    const m = this.map(), c = this.canvas;
    if (!this.on || !this.image || !m) return;
    if (this.made !== this.size()) this.stale();
    const p = c.getContext('2d'), k = window.devicePixelRatio || 1, [x0, z0, w] = this.area, f = c.width / w;
    p.drawImage(this.image, 0, 0);
    const { width, height } = m.canvas, s = m.camera.scale(height), [x, , z] = m.camera.target;
    const a = [Math.max(k, (x - width / s / 2 - x0) * f), Math.max(k, (z - height / s / 2 - z0) * f)];
    const b = [Math.min(c.width - k, (x + width / s / 2 - x0) * f), Math.min(c.height - k, (z + height / s / 2 - z0) * f)];
    if (b[0] <= a[0] || b[1] <= a[1]) return;
    p.fillStyle = '#ffffff1e';
    p.strokeStyle = '#ffffff';
    p.lineWidth = 1.5 * k;
    p.fillRect(a[0], a[1], b[0] - a[0], b[1] - a[1]);
    p.strokeRect(a[0], a[1], b[0] - a[0], b[1] - a[1]);
  }

  dispose() { clearTimeout(this.timer); }
}
