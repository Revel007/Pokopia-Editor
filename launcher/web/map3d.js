// Draws one area of an island with WebGL 2: the buffers of launcher/backend/scene.py, with the shaders and in the order of the
// editor's own 3D view (gui/view3d.py). Draws only when something moved.
import { Camera, daylight, invert, lightMatrix, mul, transform } from './camera.js';
import { SHADERS } from './shaders.js';

const UNITS = { lut: 1, tex: 2, shadowMap: 3, heights: 4, modelTex: 5, atlas: 6, capLayer: 7 };
const SHADOW = 4096;
const FRAME = 80;          // floats of the shaders' Frame block
const ALL = 127;           // the look-inside height that hides nothing
const FACE = [[0, 1, 'u', 0], [1, 1, 'u', 4]];
const BOX = [[0, 3, 'f', 0], [1, 3, 'f', 12], [2, 4, 'c', 24], [3, 1, 'u', 28]];
const CARD = [[0, 3, 'f', 0], [1, 2, 'f', 12], [2, 4, 'f', 20], [3, 4, 'c', 36], [4, 1, 'u', 40]];
const VERTEX = [[0, 3, 'f', 0], [1, 4, 'c', 12], [2, 2, 'f', 16], [3, 1, 'u', 24]];
const INSTANCE = [[4, 3, 'f', 0], [5, 2, 'f', 12], [6, 4, 'c', 20], [7, 4, 'c', 24], [8, 4, 'c', 28], [9, 4, 'c', 32]];
// how far away a pixel is, as a colour: what the pointer is over (Map3D.pointAt)
const DEPTH = `${SHADERS['terrain.frag'].split('in vec3 v_uvl')[0]}in vec3 v_pos;
out vec4 colour;
void main() {
  if (v_pos.y > f.groundCol.w + 0.001) discard;
  vec4 v = fract(gl_FragCoord.z * vec4(1.0, 255.0, 65025.0, 16581375.0));
  colour = v - v.yzww * vec4(1.0 / 255.0, 1.0 / 255.0, 1.0 / 255.0, 0.0);
}`;

export class Map3D {
  camera = new Camera();
  show = { objects: true, shadows: true, water: true, turning: false };
  onDraw = null;           // called after each picture (the labels follow it)
  onLost = null;           // the graphics card dropped everything: the scene has to come again

  constructor(canvas) {
    this.canvas = canvas;
    const gl = canvas.getContext('webgl2', { antialias: true, alpha: false, powerPreference: 'high-performance' });
    if (!gl) throw new Error('WebGL 2 is not available');
    this.gl = gl;
    this.hour = 10.5;
    this.cut = ALL;
    this.lidCut = ALL;     // the height the lid on the graphics card is for
    this.detail = 1;       // share of the pixels that are drawn: less on a slow graphics card
    this.slow = 0;
    this.simple = false;   // even that is too much: the water stands still and the models are the light ones
    this.keys = new Set();
    this.scene = null;
    this.request = 0;
    this.last = 0;
    this.lost = (e) => { e.preventDefault(); this.scene = null; };
    this.restored = () => { this.programs = null; this.onLost?.(); };
    canvas.addEventListener('webglcontextlost', this.lost);
    canvas.addEventListener('webglcontextrestored', this.restored);
    this.sizes = new ResizeObserver(() => { this.resize(); this.draw(); });   // at once: a new size clears the picture
    this.sizes.observe(canvas);
    this.resize();
  }

  dispose() {
    cancelAnimationFrame(this.request);
    this.disposed = true;
    this.sizes.disconnect();
    this.canvas.removeEventListener('webglcontextlost', this.lost);
    this.canvas.removeEventListener('webglcontextrestored', this.restored);
    this.gl.getExtension('WEBGL_lose_context')?.loseContext();       // gives the memory back now, not some day
  }

  resize() {
    const r = this.canvas.getBoundingClientRect(), k = Math.min(2, window.devicePixelRatio || 1) * this.detail;
    const w = Math.max(1, Math.round(r.width * k)), h = Math.max(1, Math.round(r.height * k));
    if (w !== this.canvas.width || h !== this.canvas.height) { this.canvas.width = w; this.canvas.height = h; }
  }

  // ---------------------------------------------------------------- what goes to the graphics card once
  program(name, vertex = name, fragment = SHADERS[`${name}.frag`]) {
    const { gl } = this, p = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, SHADERS[`${vertex}.vert`]], [gl.FRAGMENT_SHADER, fragment]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, source);
      gl.compileShader(s);
      gl.attachShader(p, s);
      gl.deleteShader(s);
    }
    gl.linkProgram(p);
    return p;
  }

  makePrograms() {
    const { gl } = this, P = {};
    for (const n of ['sky', 'terrain', 'ocean', 'water', 'shadow', 'boxes', 'boxshadow', 'cards', 'cap', 'models', 'modelshadow']) P[n] = this.program(n);
    for (const n of ['terrain', 'water', 'boxes', 'models']) P[`${n}Depth`] = this.program(n, n, DEPTH);
    for (const [name, p] of Object.entries(P)) {        // asked for only now, so the driver can build them side by side
      if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) {
        const why = [...gl.getAttachedShaders(p).map((s) => gl.getShaderInfoLog(s)), gl.getProgramInfoLog(p)].join(' ').trim();
        throw new Error(`${name}: ${why}`);
      }
      gl.useProgram(p);
      for (const [n, unit] of Object.entries(UNITS)) { const at = gl.getUniformLocation(p, n); if (at) gl.uniform1i(at, unit); }
      const block = gl.getUniformBlockIndex(p, 'Frame');
      if (block !== gl.INVALID_INDEX) gl.uniformBlockBinding(p, block, 0);
    }
    this.programs = P;
    this.empty = gl.createVertexArray();
    this.frame = gl.createBuffer();
    gl.bindBufferBase(gl.UNIFORM_BUFFER, 0, this.frame);
    gl.bufferData(gl.UNIFORM_BUFFER, FRAME * 4, gl.DYNAMIC_DRAW);

    this.shadow = this.texture('shadowMap', gl.TEXTURE_2D, gl.LINEAR, gl.LINEAR, gl.CLAMP_TO_EDGE);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT32F, SHADOW, SHADOW);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, gl.LESS);
    this.shadowFrame = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowFrame);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, this.shadow, 0);
    gl.drawBuffers([gl.NONE]);
    gl.readBuffer(gl.NONE);

    this.pickFrame = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.pickFrame);
    for (const [at, format] of [[gl.COLOR_ATTACHMENT0, gl.RGBA8], [gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24]]) {
      const b = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, b);
      gl.renderbufferStorage(gl.RENDERBUFFER, format, 1, 1);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, at, gl.RENDERBUFFER, b);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  texture(name, target, min, mag, wrap) {
    const { gl } = this, t = gl.createTexture();
    gl.activeTexture(gl.TEXTURE0 + UNITS[name]);
    gl.bindTexture(target, t);
    gl.texParameteri(target, gl.TEXTURE_MIN_FILTER, min);
    gl.texParameteri(target, gl.TEXTURE_MAG_FILTER, mag);
    gl.texParameteri(target, gl.TEXTURE_WRAP_S, wrap);
    gl.texParameteri(target, gl.TEXTURE_WRAP_T, wrap);
    return t;
  }

  /** Shows a scene: `info` and `data` (name -> Uint8Array) as scene.py makes them. Takes the place of the one before. */
  setScene(info, data, keepCamera = false) {
    const { gl } = this;
    if (!this.programs) this.makePrograms();
    this.dropScene();
    const s = { info, textures: [], buffers: [], arrays: [] };
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    const flat = (name, inner, w, h, format, bytes, min = gl.NEAREST, mag = gl.NEAREST) => {
      s.textures.push(this.texture(name, gl.TEXTURE_2D, min, mag, gl.CLAMP_TO_EDGE));
      gl.texImage2D(gl.TEXTURE_2D, 0, inner, w, h, 0, format, gl.UNSIGNED_BYTE, bytes);
    };
    const layers = (name, size, count, bytes) => {
      s.textures.push(this.texture(name, gl.TEXTURE_2D_ARRAY, gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR, gl.REPEAT));
      gl.texImage3D(gl.TEXTURE_2D_ARRAY, 0, gl.SRGB8_ALPHA8, size, size, count, 0, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
      gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
    };
    flat('lut', gl.RGBA8, 2048, 4, gl.RGBA, data.lut);
    flat('heights', gl.R8, info.size[0], info.size[1], gl.RED, data.heights);
    flat('capLayer', gl.RG8, 1, 1, gl.RG, new Uint8Array(2));
    s.lid = s.textures.at(-1);
    flat('atlas', gl.SRGB8_ALPHA8, info.atlas_size, info.atlas_size, gl.RGBA, null, gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, info.atlas_size, info.atlas_rows, gl.RGBA, gl.UNSIGNED_BYTE, data.atlas);
    gl.generateMipmap(gl.TEXTURE_2D);
    layers('tex', info.block_size, info.block_layers, data.block_textures);
    if (info.draws.length) layers('modelTex', info.model_size, info.model_layers, data.model_textures);
    const buffer = (bytes, target = gl.ARRAY_BUFFER) => {
      const b = gl.createBuffer();
      s.buffers.push(b);
      gl.bindBuffer(target, b);
      gl.bufferData(target, bytes, gl.STATIC_DRAW);
      return b;
    };
    /** parts: [buffer, bytes per element, first byte, 1 when per instance, [place, count, type, offset]...] */
    const array = (parts, indices = null) => {
      const a = gl.createVertexArray();
      s.arrays.push(a);
      gl.bindVertexArray(a);
      for (const [b, stride, from, per, fields] of parts) {
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        for (const [at, n, type, offset] of fields) {
          gl.enableVertexAttribArray(at);
          if (type === 'u') gl.vertexAttribIPointer(at, n, gl.UNSIGNED_INT, stride, from + offset);
          else gl.vertexAttribPointer(at, n, type === 'f' ? gl.FLOAT : gl.UNSIGNED_BYTE, type === 'c', stride, from + offset);
          gl.vertexAttribDivisor(at, per);
        }
      }
      if (indices) gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indices);
      gl.bindVertexArray(null);
      return a;
    };
    const { strides } = info;
    const plain = (bytes, stride, fields) => ({ array: array([[buffer(bytes), stride, 0, 1, fields]]), count: bytes.length / stride });
    s.blocks = plain(data.blocks, 8, FACE);
    s.water = plain(data.water, 8, FACE);
    s.boxes = plain(data.boxes, strides.box, BOX);
    s.cards = plain(data.cards, strides.card, CARD);
    s.models = [];
    if (info.draws.length) {
      const vertices = buffer(data.model_vertices), instances = buffer(data.instances), indices = buffer(data.model_indices, gl.ELEMENT_ARRAY_BUFFER);
      const model = (first, count, base, from, n) => ({ first: first * 4, count, n,
        array: array([[vertices, strides.vertex, base * strides.vertex, 0, VERTEX], [instances, strides.instance, from, 1, INSTANCE]], indices) });
      for (const [f, n, b, lf, ln, lb, from, count] of info.draws) s.models.push([model(f, n, b, from, count), model(lf, ln, lb, from, count)]);
    }
    this.scene = s;
    this.lidCut = ALL;
    if (!keepCamera) this.fit(true);
    this.lightChanged();
    this.paint(performance.now());     // the first picture is made before the page lifts its cover
    if (gl.getError() === gl.OUT_OF_MEMORY) throw new Error('out of graphics memory');
  }

  dropScene() {
    const { gl, scene: s } = this;
    this.scene = null;
    if (!s) return;
    s.textures.forEach((t) => gl.deleteTexture(t));
    s.buffers.forEach((b) => gl.deleteBuffer(b));
    s.arrays.forEach((a) => gl.deleteVertexArray(a));
  }

  // ---------------------------------------------------------------- view
  /** The whole area from above, at an angle. */
  fit(now = false) {
    if (!this.scene) return;
    const { size: [w, d], ground } = this.scene.info;
    this.camera.speed = 14;
    this.camera.set({ target: [w / 2, ground, d / 2], yaw: 0.65, pitch: 0.68, dist: Math.max(w, d) * 1.05 }, now);
    this.draw();
  }

  setHour(hour) { this.hour = hour; this.lightChanged(); }

  setShow(what, on) { this.show[what] = on; this.lightChanged(); }

  /** Hides everything above a height. The lid over the ground it cuts through comes a moment later (setLid). */
  setCut(y) { this.cut = y; this.lightChanged(); }

  setLid(y, w, d, bytes) {
    const { gl, scene } = this;
    if (!scene || y !== this.cut) return;
    gl.activeTexture(gl.TEXTURE0 + UNITS.capLayer);
    gl.bindTexture(gl.TEXTURE_2D, scene.lid);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RG8, w, d, 0, gl.RG, gl.UNSIGNED_BYTE, bytes);
    this.lidCut = y;
    this.draw();
  }

  lightChanged() {
    if (this.scene) {
      const { info } = this.scene;
      this.light = daylight(this.hour);
      this.lightView = lightMatrix(this.light.sun, ...info.size);
    }
    this.shadowOld = true;
    this.draw();
  }

  draw() {
    if (!this.request && !this.disposed) this.request = requestAnimationFrame((now) => { this.request = 0; this.paint(now); });
  }

  // ---------------------------------------------------------------- one picture
  uniforms(viewProj, now) {
    const { gl, light: l } = this, { info } = this.scene, u = new Float32Array(FRAME);
    u.set(viewProj, 0);
    u.set(invert(viewProj) ?? viewProj, 16);
    u.set(this.lightView, 32);
    u.set([...this.camera.eye(), now / 1000, ...l.sun, this.show.shadows ? 0.85 : 0, ...l.colour, l.exposure, ...l.top, 1,
      ...l.horizon, 0.00045, ...l.ground, this.cut + 1, ...info.origin, 31.6, this.show.water && !this.simple ? 1 : 0, 1 / SHADOW, 0, ...info.size], 48);
    gl.bindBuffer(gl.UNIFORM_BUFFER, this.frame);
    gl.bufferSubData(gl.UNIFORM_BUFFER, 0, u);
  }

  part(program, { array, count }, corners) {
    if (!count) return;
    this.gl.useProgram(this.programs[program]);
    this.gl.bindVertexArray(array);
    this.gl.drawArraysInstanced(this.gl.TRIANGLES, 0, corners, count);
  }

  models(program, light) {
    const { gl } = this;
    gl.useProgram(this.programs[program]);
    for (const pair of this.scene.models) {
      const m = pair[light];
      gl.bindVertexArray(m.array);
      gl.drawElementsInstanced(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, m.first, m.n);
    }
  }

  drawShadows() {
    const { gl, scene: s } = this;
    this.shadowOld = false;
    gl.activeTexture(gl.TEXTURE0 + UNITS.shadowMap);
    gl.bindTexture(gl.TEXTURE_2D, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadowFrame);
    gl.viewport(0, 0, SHADOW, SHADOW);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.POLYGON_OFFSET_FILL);
    gl.polygonOffset(2, 2);
    this.part('shadow', s.blocks, 6);
    if (this.show.objects) { this.part('boxshadow', s.boxes, 36); this.models('modelshadow', 1); }
    gl.disable(gl.POLYGON_OFFSET_FILL);
    gl.bindTexture(gl.TEXTURE_2D, this.shadow);
  }

  paint(now) {
    const { gl, scene: s, camera, show } = this;
    if (!s || this.disposed || gl.isContextLost()) return;
    const gap = now - this.last, dt = Math.min(0.1, Math.max(0, gap / 1000));
    this.last = now;
    let moving = this.flyWithKeys(dt);
    if (show.turning) { camera.set({ yaw: camera.aim().yaw + dt * 0.1 }); moving = true; }
    moving = camera.step(dt) || moving;
    this.viewProj = camera.matrix(this.canvas.width / this.canvas.height);
    this.uniforms(this.viewProj, now);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LESS);
    gl.depthMask(true);
    if (this.shadowOld && show.shadows) this.drawShadows();
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.disable(gl.DEPTH_TEST);
    this.part('sky', { array: this.empty, count: 1 }, 3);
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.CULL_FACE);
    this.part('terrain', s.blocks, 6);
    if (show.objects) this.part('boxes', s.boxes, 36);
    gl.disable(gl.CULL_FACE);
    if (this.cut < ALL && this.lidCut === this.cut) this.part('cap', { array: this.empty, count: 1 }, 6);
    if (show.objects) { this.part('cards', s.cards, 6); this.models('models', this.simple ? 1 : 0); }
    if (s.info.ocean) this.part('ocean', { array: this.empty, count: 2 }, 6);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    this.part('water', s.water, 6);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    this.onDraw?.(this.viewProj);
    const again = moving || this.keys.size > 0 || (show.water && !this.simple && s.water.count > 0);
    if (again) { this.watchSpeed(gap); this.draw(); }
  }

  /** A graphics card that cannot keep up draws fewer pixels: half a second under 30 pictures per second takes a step down. */
  watchSpeed(gap) {
    this.slow = gap > 34 && gap < 1000 ? this.slow + gap : Math.max(0, this.slow - 2 * gap);
    if (this.slow <= 500 || this.simple) return;
    this.slow = 0;
    if (this.detail > 0.5) this.detail = this.detail > 0.75 ? 0.75 : 0.5;
    else this.simple = true;
    this.resize();
  }

  // ---------------------------------------------------------------- the pointer and the keys
  flyWithKeys(dt) {
    const k = this.keys, d = (a, b) => k.has(a) - k.has(b);
    const side = d('KeyD', 'KeyA'), up = d('KeyE', 'KeyQ'), ahead = d('KeyW', 'KeyS');
    if (!side && !up && !ahead) return false;
    this.camera.fly(side, up, ahead, dt, k.has('ShiftLeft') || k.has('ShiftRight'));
    return true;
  }

  /** The spot under a point of the picture (0..1 from the left and the top), in blocks of the area; null over the sky. */
  pointAt(x, y) {
    const { gl, scene: s } = this;
    if (!s || !this.viewProj || gl.isContextLost()) return null;
    const { width: w, height: h } = this.canvas, nx = 2 * x - 1, ny = 1 - 2 * y;
    const only = new Float64Array([w, 0, 0, 0, 0, h, 0, 0, 0, 0, 1, 0, -nx * w, -ny * h, 0, 1]);    // that pixel fills the picture
    this.uniforms(mul(only, this.viewProj), this.last);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.pickFrame);
    gl.viewport(0, 0, 1, 1);
    gl.clearColor(1, 1, 1, 1);
    gl.enable(gl.DEPTH_TEST);
    gl.depthMask(true);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    this.part('terrainDepth', s.blocks, 6);
    this.part('waterDepth', s.water, 6);
    if (this.show.objects) { this.part('boxesDepth', s.boxes, 36); this.models('modelsDepth', 1); }
    const p = new Uint8Array(4);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (p.every((v) => v === 255)) return null;
    const depth = p[0] / 255 + p[1] / 65025 + p[2] / 16581375 + p[3] / 4228250625;
    const q = transform(invert(this.viewProj), [nx, ny, 2 * depth - 1]);
    return [q[0] / q[3], q[1] / q[3], q[2] / q[3]];
  }
}
