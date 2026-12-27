// The item picked in the Items tool as a small 3D scene in its colours, turned by dragging; and pictures of the items that have no icon,
// drawn from the same models. The scenes come from launcher/backend/tools.py (get_item_model).
import { Camera } from './camera.js';
import { Map3D } from './map3d.js';

const YAW = 0.42, PITCH = 0.36, SIZE = 80;
export const TEXTS = ['Drag: turn it  ·  Double-click: from the front'];

/** The background colour of an element as three numbers from 0 to 1. */
export function colourOf(el) {
  const paper = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d');
  paper.fillStyle = getComputedStyle(el).backgroundColor;
  paper.fillRect(0, 0, 1, 1);
  return [...paper.getImageData(0, 0, 1, 1).data.subarray(0, 3)].map((v) => v / 255);
}

const small = (canvas, colour) => {
  const v = new Map3D(canvas, colour);
  v.camera.closest = 0.5;
  v.show.water = false;
  return v;
};
const face = (v, yaw, pitch, now = true) => { v.fit(true); v.camera.set({ yaw, pitch, dist: v.camera.aim().dist * 0.88 }, now); v.draw(); };

export class Preview {
  shown = null;          // [variation, colours] that is or will be there
  has = null;            // the variation whose model the graphics card has
  number = 0;
  thumbs = new Map();    // variation -> picture (data: address), null when it has no model

  /** beside(what, args): asks for data that comes with bytes (map.js); redraw(): there is a new picture for the list. */
  constructor(app, beside, redraw) { Object.assign(this, { app, beside, redraw }); }

  /** Puts itself into the panel; `item` is what the list has of it. */
  show(box, variation, extra, item) {
    if (!box) return;
    if (!this.canvas) this.make();
    if (this.canvas.parentElement !== box) box.replaceChildren(this.canvas, this.flat);
    const want = `${variation} ${extra}`;
    if (want === this.shown) return;
    this.shown = want;
    this.load(variation, extra, item, ++this.number);
  }

  make() {
    this.canvas = Object.assign(document.createElement('canvas'), { title: this.app.T(TEXTS[0]) });
    this.flat = Object.assign(document.createElement('div'), { hidden: true });
    let from = null;
    const c = this.canvas;
    c.addEventListener('pointerdown', (e) => { if (e.button > 1 || !this.view) return; e.preventDefault(); c.setPointerCapture(e.pointerId); from = [e.clientX, e.clientY, this.yaw, this.pitch]; });
    c.addEventListener('pointermove', (e) => { if (from) this.turn(from[2] - (e.clientX - from[0]) * 0.012, from[3] + (e.clientY - from[1]) * 0.009); });
    for (const n of ['pointerup', 'pointercancel']) c.addEventListener(n, () => { from = null; });
    c.addEventListener('dblclick', () => this.turn(YAW, PITCH));
  }

  turn(yaw, pitch) {
    this.yaw = yaw;
    this.pitch = Math.max(-0.15, Math.min(1.45, pitch));
    this.view.camera.set({ yaw: this.yaw, pitch: this.pitch }, true);
    this.view.draw();
  }

  async load(variation, extra, item, mine) {
    let info = null, data = null;
    try { if (variation) [info, data] = await this.beside('item_model', { var: variation, extra, have: this.has }); } catch (e) { console.error('save editor preview', e); }
    if (mine !== this.number || this.gone) return;
    const model = info && !info.none;
    this.canvas.hidden = !model;
    this.flat.hidden = model;
    if (!model) { this.flat.innerHTML = item ? this.app.itemPicture(item, 'big') : ''; return; }
    try {
      if (!this.view) {
        this.view = small(this.canvas, colourOf(this.canvas.parentElement));
        this.view.onLost = () => { this.has = null; this.load(variation, extra, item, ++this.number); };
      }
      if (info.changes) return this.view.change(info.changes, data);
      const other = this.has !== variation;
      this.view.setScene(info, data);
      this.has = variation;
      if (other) { this.yaw = YAW; this.pitch = PITCH; }
      face(this.view, this.yaw, this.pitch);
    } catch (e) {          // no more 3D graphics: its picture has to do
      console.error('save editor preview', e);
      this.canvas.hidden = true;
      this.flat.hidden = false;
      this.flat.innerHTML = item ? this.app.itemPicture(item, 'big') : '';
    }
  }

  /** Draws the pictures the list still lacks, one after the other: `wanted()` gives the next variation, or null when all are there. */
  async fill(wanted) {
    this.wanted = wanted;
    if (this.filling) return;
    this.filling = true;
    for (let id; !this.gone && (id = this.wanted()) != null;) {
      let picture = null;
      try {
        const [info, data] = await this.beside('item_model', { var: id, plate: false });
        if (this.gone) return;
        if (!info.none) picture = this.draw(info, data);
      } catch (e) { console.error('save editor pictures', e); }
      this.thumbs.set(id, picture);
      if (picture) this.redraw();
      await new Promise((r) => setTimeout(r, 0));
    }
    this.filling = false;
  }

  /** One picture with a clear background: drawn on black and on white, as what is behind the model tells the two apart. */
  draw(info, data) {
    this.press ??= small(Object.assign(document.createElement('canvas'), { width: SIZE, height: SIZE }), [0, 0, 0]);
    const v = this.press, c = new Camera(), of = (shade) => { v.studio = [shade, shade, shade]; const p = v.picture(c, SIZE, SIZE, false); return [p, p.getContext('2d').getImageData(0, 0, SIZE, SIZE)]; };
    v.setScene(info, data);
    v.show.shadows = false;
    face(v, YAW, PITCH);
    c.closest = 0.5;
    c.set(v.camera.aim(), true);
    const [paper, dark] = of(0), [, light] = of(1);
    for (let i = 0; i < dark.data.length; i += 4) {
      const a = 255 - (light.data[i + 1] - dark.data[i + 1]);
      for (let k = 0; k < 3; k++) dark.data[i + k] = a ? Math.min(255, (dark.data[i + k] * 255) / a) : 0;
      dark.data[i + 3] = a;
    }
    paper.getContext('2d').putImageData(dark, 0, 0);
    return paper.toDataURL();
  }

  dispose() { this.gone = true; this.view?.dispose(); this.press?.dispose(); }
}
