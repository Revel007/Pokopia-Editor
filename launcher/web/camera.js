// The 3D view's camera, without a page: matrices, the orbit camera with its smoothing, and the light of a time of day.
// The same numbers as gui/view3d.py (Camera, set_hour, _sky, _light_matrix). Matrices are Float32Array(16), column by column.

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const unit = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

export function mul(a, b) {
  const o = new Float64Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
  return o;
}

export function lookAt(eye, target, up) {
  const f = unit(sub(target, eye)), r = unit(cross(f, up)), u = cross(r, f);
  return new Float64Array([r[0], u[0], -f[0], 0, r[1], u[1], -f[1], 0, r[2], u[2], -f[2], 0, -dot(r, eye), -dot(u, eye), dot(f, eye), 1]);
}

export function perspective(fov, aspect, near, far) {
  const t = 1 / Math.tan((fov * Math.PI) / 360), o = new Float64Array(16);
  o[0] = t / aspect; o[5] = t; o[10] = (far + near) / (near - far); o[11] = -1; o[14] = (2 * far * near) / (near - far);
  return o;
}

export function ortho(l, r, b, t, n, f) {
  const o = new Float64Array(16);
  o[0] = 2 / (r - l); o[5] = 2 / (t - b); o[10] = -2 / (f - n);
  o[12] = -(r + l) / (r - l); o[13] = -(t + b) / (t - b); o[14] = -(f + n) / (f - n); o[15] = 1;
  return o;
}

/** The point p (x, y, z) through the matrix: [x, y, z, w], not divided. */
export const transform = (m, [x, y, z]) => [0, 1, 2, 3].map((r) => m[r] * x + m[4 + r] * y + m[8 + r] * z + m[12 + r]);

export function invert(m) {
  const a = Array.from({ length: 4 }, (_, r) => [0, 1, 2, 3].map((c) => m[c * 4 + r]).concat([0, 1, 2, 3].map((c) => (c === r ? 1 : 0))));
  for (let i = 0; i < 4; i++) {
    let p = i;
    for (let r = i + 1; r < 4; r++) if (Math.abs(a[r][i]) > Math.abs(a[p][i])) p = r;
    if (!a[p][i]) return null;
    [a[i], a[p]] = [a[p], a[i]];
    const d = a[i][i];
    for (let c = 0; c < 8; c++) a[i][c] /= d;
    for (let r = 0; r < 4; r++) if (r !== i) { const k = a[r][i]; if (k) for (let c = 0; c < 8; c++) a[r][c] -= k * a[i][c]; }
  }
  const o = new Float64Array(16);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) o[c * 4 + r] = a[r][4 + c];
  return o;
}

/** Orbits a point. set() gives it a goal, step() moves towards it. */
export class Camera {
  fov = 45;
  speed = 14;
  target = [0, 40, 0];
  yaw = 0.7;
  pitch = 0.75;
  dist = 200;
  closest = 4;       // smallest distance
  flat = false;      // straight from above without perspective: the map in 2D
  goal = null;

  aim() { return this.goal ?? { target: [...this.target], yaw: this.yaw, pitch: this.pitch, dist: this.dist }; }

  set({ target, yaw, pitch, dist }, now = false) {
    const g = { ...this.aim() };
    if (target) g.target = [...target];
    if (yaw != null) g.yaw = yaw;
    if (pitch != null) g.pitch = Math.max(-0.2, Math.min(1.53, pitch));
    if (dist != null) g.dist = Math.max(this.closest, Math.min(3000, dist));
    this.goal = g;
    if (now) Object.assign(this, { target: [...g.target], yaw: g.yaw, pitch: g.pitch, dist: g.dist });
  }

  /** Whether it is still moving. */
  step(dt) {
    const g = this.goal;
    if (!g) return false;
    const k = 1 - Math.exp(-dt * this.speed);
    this.target = this.target.map((a, i) => a + (g.target[i] - a) * k);
    this.yaw += (g.yaw - this.yaw) * k;
    this.pitch += (g.pitch - this.pitch) * k;
    this.dist *= (g.dist / this.dist) ** k;
    if (Math.abs(g.yaw - this.yaw) < 1e-4 && Math.abs(g.pitch - this.pitch) < 1e-4 && Math.abs(g.dist / this.dist - 1) < 1e-4
        && this.target.every((a, i) => Math.abs(a - g.target[i]) < 1e-3)) {
      Object.assign(this, { target: [...g.target], yaw: g.yaw, pitch: g.pitch, dist: g.dist, goal: null, speed: 14 });
      return false;
    }
    return true;
  }

  /** How many pixels a block is wide on the flat map, in a picture that is `height` pixels high. */
  scale(height) { return height / (2 * this.dist * Math.tan((this.fov * Math.PI) / 360)); }

  eye() {
    if (this.flat) return [this.target[0], this.target[1] + this.dist, this.target[2]];
    const c = Math.cos(this.pitch), [x, y, z] = this.target;
    return [x + this.dist * c * Math.sin(this.yaw), y + this.dist * Math.sin(this.pitch), z + this.dist * c * Math.cos(this.yaw)];
  }

  matrix(aspect) {
    if (this.flat) {
      const h = this.dist * Math.tan((this.fov * Math.PI) / 360), [, ahead] = this.basis(), [x, , z] = this.target;
      return mul(ortho(-h * aspect, h * aspect, -h, h, 1, 1100), lookAt([x, 1000, z], [x, 0, z], ahead));
    }
    return mul(perspective(this.fov, aspect, Math.max(0.05, this.dist * 0.004), 6000), lookAt(this.eye(), this.target, [0, 1, 0]));
  }

  /** Unit vectors to the right and, on the ground, forward. */
  basis() { return [[Math.cos(this.yaw), 0, -Math.sin(this.yaw)], [-Math.sin(this.yaw), 0, -Math.cos(this.yaw)]]; }

  turn(dx, dy) {
    if (this.flat) return this.pan(dx, dy);
    const g = this.aim();
    this.set({ yaw: g.yaw - dx * 0.008, pitch: g.pitch + dy * 0.006 });
  }

  pan(dx, dy) {
    const g = this.aim(), [r, f] = this.basis(), s = g.dist * 0.0016;
    this.set({ target: [g.target[0] - r[0] * dx * s + f[0] * dy * s, g.target[1], g.target[2] - r[2] * dx * s + f[2] * dy * s] });
  }

  /** Zooms by `steps` of a wheel, in towards `point` when there is one. */
  zoom(steps, point = null) {
    const g = this.aim(), f = 0.82 ** steps;
    this.set({ dist: g.dist * f, target: point && steps > 0 ? g.target.map((a, i) => a + (point[i] - a) * (1 - f)) : g.target });
  }

  /** Flies with keys held: side, up and ahead are -1, 0 or 1. */
  fly(side, up, ahead, dt, fast) {
    const g = this.aim(), [r, f] = this.basis(), s = Math.max(12, g.dist * 0.9) * dt * (fast ? 3 : 1);
    this.set({ target: [g.target[0] + (r[0] * side + f[0] * ahead) * s, g.target[1] + up * s, g.target[2] + (r[2] * side + f[2] * ahead) * s] }, true);
  }
}

const linear = (c) => c.map((v) => (v / 255) ** 2.2);
const mix = (a, b, w) => a.map((v, i) => v + (b[i] - v) * w);

/** The line of sight through a point of the picture (x and y from -1 to 1): [x, y, z, dx, dy, dz], from the matrix the picture was drawn with. */
export function sight(viewProj, x, y) {
  const back = invert(viewProj);
  if (!back) return null;
  const [a, b] = [-1, 0.5].map((z) => { const p = transform(back, [x, y, z]); return [p[0] / p[3], p[1] / p[3], p[2] / p[3]]; });
  return [...a, ...unit(sub(b, a))];
}

/** The light at an hour, 6 (sunrise) to 19 (sunset): the sun's direction and the colours of sun, sky and ground (linear). */
export function daylight(hour) {
  const t = Math.max(0, Math.min(1, (hour - 6) / 13));
  const height = Math.max(4, 64 * Math.sin(Math.PI * t)), e = (height * Math.PI) / 180, a = ((90 + 180 * t) * Math.PI) / 180;
  let w = 1 - Math.max(0, Math.min(1, (height - 6) / 26));
  w = w * w * (3 - 2 * w);
  const dim = (c, k) => linear(c).map((v) => v * k);
  return {
    sun: [Math.cos(e) * Math.sin(a), Math.sin(e), -Math.cos(e) * Math.cos(a)],
    colour: mix(linear([255, 240, 214]), linear([255, 168, 96]), w),
    top: mix(dim([128, 170, 232], 0.75), dim([96, 118, 186], 0.6), w),
    horizon: mix(linear([190, 214, 240]), linear([236, 196, 170]), w),
    ground: mix(dim([170, 150, 118], 0.4), dim([180, 130, 100], 0.35), w),
    exposure: 1 + 0.1 * w,
  };
}

/** The sun's view of an area of w by d blocks, for its shadows. */
export function lightMatrix(sun, w, d) {
  const c = [w / 2, 48, d / 2];
  const view = lookAt(c.map((v, i) => v + sun[i] * 1000), c, Math.abs(sun[1]) < 0.98 ? [0, 1, 0] : [0, 0, 1]);
  const at = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => transform(view, [i & 1 ? w : 0, i & 2 ? 128 : 0, i & 4 ? d : 0]));
  const lo = [0, 1, 2].map((k) => Math.min(...at.map((p) => p[k]))), hi = [0, 1, 2].map((k) => Math.max(...at.map((p) => p[k])));
  return mul(ortho(lo[0], hi[0], lo[1], hi[1], -hi[2] - 2, -lo[2] + 2), view);
}
