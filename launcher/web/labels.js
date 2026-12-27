// Names and portraits over the 3D view: homes of residents, and habitats. As in gui/view3d.py (_Labels): the nearest first,
// and one that would cover another is left out.
import { transform } from './camera.js';

const PAD = 7, HIGH = 19;
const overlap = (a, b) => a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3];

export class Labels {
  show = { home: true, habitat: true };
  items = [];
  shown = [];        // what the last picture has, for at()

  constructor(canvas) { this.canvas = canvas; this.paper = canvas.getContext('2d'); }

  /** `labels` and the bytes of their pictures, as scene.py makes them. Done when the pictures can be drawn. */
  async set(labels, pictures) {
    const items = await Promise.all(labels.map(async (l) => {
      let image = null;
      if (l.picture) {
        try { image = await createImageBitmap(new Blob([pictures.subarray(...l.picture)], { type: 'image/png' })); } catch { /* the name alone */ }
      }
      return { ...l, image };
    }));
    this.clear();
    this.items = items;
  }

  clear() { this.items.forEach((i) => i.image?.close()); this.items = []; }

  draw(viewProj, camera, cut) {
    const { canvas, paper: p } = this, r = canvas.getBoundingClientRect(), k = window.devicePixelRatio || 1;
    const w = r.width, h = r.height;
    if (canvas.width !== Math.round(w * k) || canvas.height !== Math.round(h * k)) { canvas.width = Math.round(w * k); canvas.height = Math.round(h * k); }
    p.setTransform(k, 0, 0, k, 0, 0);
    p.clearRect(0, 0, w, h);
    this.shown = this.paint(p, viewProj, camera, cut, w, h);
  }

  /** Puts them on any paper of w by h pixels; returns the ones there was room for. away: as if all were this far away. */
  paint(p, viewProj, camera, cut, w, h, away = null) {
    const eye = camera.eye(), seen = [];
    p.font = `600 12px ${getComputedStyle(this.canvas).fontFamily}`;
    p.textAlign = 'center';
    p.textBaseline = 'middle';
    for (const l of this.items) {
      if (!this.show[l.kind] || l.y > cut + 2) continue;
      const c = transform(viewProj, [l.x, l.y, l.z]);
      if (c[3] <= 0.1) continue;
      const x = (c[0] / c[3] / 2 + 0.5) * w, y = (0.5 - c[1] / c[3] / 2) * h, far = away ?? Math.hypot(eye[0] - l.x, eye[1] - l.y, eye[2] - l.z);
      if (x < -60 || x > w + 60 || y < -60 || y > h + 60 || (l.kind === 'habitat' && far > 170)) continue;
      seen.push({ l, x, y, far });
    }
    seen.sort((a, b) => (a.l.kind !== 'home') - (b.l.kind !== 'home') || a.far - b.far);
    const taken = [], shown = [];
    for (const s of seen) {
      const { l, x, y, far } = s, face = l.image && l.kind === 'home';
      const size = face ? Math.round(Math.max(22, Math.min(44, 2600 / Math.max(far, 1)))) : 0;
      const wide = (l.wide ??= p.measureText(l.text).width) + 2 * PAD;
      const name = [x - wide / 2, face ? y + 4 : y, wide, HIGH], round = [x - size / 2 - 2, y - size - 8, size + 4, size + 8];
      const free = (b) => !taken.some((t) => overlap(t, b));
      const named = (!face || far < 120) && free(name);
      if (face ? !free(round) : !named) continue;
      if (face) taken.push(round);
      if (named) taken.push(name);
      shown.push({ ...s, face, size, name: named ? name : null });
    }
    for (const { l, x, y, far, face, size, name } of [...shown].reverse()) {
      p.globalAlpha = Math.max(0.4, Math.min(1, 1.6 - far / 500));
      if (face) this.face(p, l.image, x, y, size);
      if (name) this.name(p, l, name);
    }
    p.globalAlpha = 1;
    return shown;
  }

  /** The resident whose picture is at a point of the canvas (in CSS pixels), or null. */
  at(px, py) { return this.shown.find(({ x, y, face, size }) => face && Math.hypot(px - x, py - (y - size / 2 - 6)) <= size / 2 + 2)?.l ?? null; }

  face(p, image, x, y, size) {
    const cy = y - size / 2 - 6, f = (size * 0.92) / Math.max(image.width, image.height);
    p.fillStyle = '#0a1018c8';
    p.beginPath();
    p.arc(x, cy, size / 2 + 2, 0, 2 * Math.PI);
    p.moveTo(x - 5, y - 8);
    p.lineTo(x + 5, y - 8);
    p.lineTo(x, y);
    p.fill();
    p.save();
    p.beginPath();
    p.arc(x, cy, size / 2, 0, 2 * Math.PI);
    p.clip();
    p.drawImage(image, x - (image.width * f) / 2, cy - (image.height * f) / 2, image.width * f, image.height * f);
    p.restore();
  }

  name(p, l, [x, y, w, h]) {
    const home = l.kind === 'home';
    p.fillStyle = home ? '#0a1018be' : '#1a5c48c8';
    p.beginPath();
    p.roundRect(x, y, w, h, h / 2);
    p.fill();
    p.fillStyle = home ? '#e9eff5' : '#f0fff8';
    p.fillText(l.text, x + w / 2, y + h / 2 + 0.5);
  }
}
