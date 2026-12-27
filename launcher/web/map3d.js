// Draws one area of an island with WebGL 2: the buffers of launcher/backend/scene.py, with the shaders and in the order of the
// editor's own 3D view (gui/view3d.py). Draws only when something moved. A studio is the same for a small scene of its own (one item,
// a blueprint): a plain background, and only the room on the graphics card that it needs.
import { Camera, daylight, invert, lightMatrix, mul, sight, transform } from './camera.js';
import { SHADERS } from './shaders.js';

const UNITS = { lut: 1, tex: 2, shadowMap: 3, heights: 4, modelTex: 5, atlas: 6, capLayer: 7 };
const SHADOW = 4096, SMALL_SHADOW = 1024;
const TILE = 1024;         // pictures of the whole map are made in squares of this size
const ARROWS_FROM = 10;    // facing arrows on the flat map: from this many pixels per block
const BLOCKS_FROM = 14;    // the grid shows every block from here, before that every chunk
const FRAME = 80;          // floats of the shaders' Frame block
const ALL = 127;           // the look-inside height that hides nothing
const FACE = [[0, 1, 'u', 0], [1, 1, 'u', 4]];
const BOX = [[0, 3, 'f', 0], [1, 3, 'f', 12], [2, 4, 'c', 24], [3, 1, 'u', 28]];
const CARD = [[0, 3, 'f', 0], [1, 2, 'f', 12], [2, 4, 'f', 20], [3, 4, 'c', 36], [4, 1, 'u', 40]];
const VERTEX = [[0, 3, 'f', 0], [1, 4, 'c', 12], [2, 2, 'f', 16], [3, 1, 'u', 24]];
const INSTANCE = [[4, 3, 'f', 0], [5, 2, 'f', 12], [6, 4, 'c', 20], [7, 4, 'c', 24], [8, 4, 'c', 28], [9, 4, 'c', 32]];
const GHOST = [[0, 3, 'f', 0], [1, 3, 'f', 12], [2, 4, 'c', 24], [3, 4, 'c', 28]];
const GHOST_SIZE = 32;
const ARROW = [[0, 3, 'f', 0], [1, 1, 'f', 12], [2, 2, 'f', 16], [3, 1, 'f', 24]];
// how far away a pixel is, as a colour: what the pointer is over (Map3D.pointAt)
const DEPTH = `${SHADERS['terrain.frag'].split('in vec3 v_uvl')[0]}in vec3 v_pos;
out vec4 colour;
void main() {
  if (v_pos.y > f.groundCol.w + 0.001) discard;
  vec4 v = fract(gl_FragCoord.z * vec4(1.0, 255.0, 65025.0, 16581375.0));
  colour = v - v.yzww * vec4(1.0 / 255.0, 1.0 / 255.0, 1.0 / 255.0, 0.0);
}`;

// lines over the flat map: the grid, and one wherever the ground passes another 4 blocks of height
export const LINES = `${SHADERS['cap.frag'].split('in vec3 v_pos')[0]}in vec3 v_pos;
uniform sampler2D heights;
uniform vec2 lines;       // blocks from one line of the grid to the next (0: no grid), whether to show heights
out vec4 colour;
float level(ivec2 c) {
  if (c.x < 0 || c.y < 0 || c.x >= int(f.extra.z) || c.y >= int(f.extra.w)) return -1.0;
  float h = floor(texelFetch(heights, c, 0).r * 255.0 + 0.5);
  return h > 254.0 ? -1.0 : floor(h / 4.0);
}
void main() {
  vec2 p = v_pos.xz, px = max(fwidth(p), vec2(1e-5));
  colour = vec4(0.0);
  if (lines.y > 0.5) {
    ivec2 c = ivec2(floor(p));
    float h = level(c), wide = max(0.09, min(0.5, 1.1 * px.x));
    vec2 q = fract(p);
    ivec2 d = ivec2(q.x < 0.5 ? -1 : 1, q.y < 0.5 ? -1 : 1);
    vec2 e = min(q, 1.0 - q);
    float x = level(c + ivec2(d.x, 0)), z = level(c + ivec2(0, d.y));
    if (h >= 0.0 && (e.x < wide && x >= 0.0 && x != h || e.y < wide && z >= 0.0 && z != h)) colour = vec4(0.05, 0.08, 0.1, 0.6);
  }
  if (lines.x > 0.0) {
    vec2 e = min(mod(p, lines.x), lines.x - mod(p, lines.x)) / px;
    if (min(e.x, e.y) < 0.5) colour = mix(colour, vec4(1.0, 1.0, 1.0, 0.32), 0.8);
  }
  if (colour.a < 0.01) discard;
}`;

// a triangle in the footprint of an object, pointing the way it faces
export const ARROW_ABOVE = `${SHADERS['ghost.vert'].split('layout(location = 0) in')[0]}layout(location = 0) in vec3 a_tip;
layout(location = 1) in float a_size;
layout(location = 2) in vec2 a_way;
layout(location = 3) in float a_top;
out vec3 v_part;
void main() {
  vec3 at = a_tip;
  v_part = vec3(gl_VertexID == 0, gl_VertexID == 1, gl_VertexID == 2);
  if (gl_VertexID > 0) at.xz += -a_way * a_size + vec2(-a_way.y, a_way.x) * (gl_VertexID == 1 ? 0.62 : -0.62) * a_size;
  gl_Position = a_top > f.groundCol.w + 0.001 ? vec4(2.0, 2.0, 2.0, 1.0) : f.viewProj * vec4(at, 1.0);
}`;
export const ARROW_COLOUR = `${SHADERS['cap.frag'].split('in vec3 v_pos')[0]}in vec3 v_part;
out vec4 colour;
void main() {
  vec3 e = v_part / max(fwidth(v_part), vec3(1e-5));
  colour = min(e.x, min(e.y, e.z)) < 1.2 ? vec4(0.04, 0.055, 0.08, 0.8) : vec4(1.0, 1.0, 1.0, 0.92);
}`;

// on the flat map the icons lie down, as standing ones cannot be seen from straight above
const STANDING = 'vec3 p = a_base + right * ((a - 0.5) * a_size.x) + vec3(0.0, b * a_size.y, 0.0);';
export const LYING = SHADERS['cards.vert'].replace(STANDING, 'vec3 p = a_base + vec3((a - 0.5) * a_size.x, 0.6 * a_size.y, (0.5 - b) * a_size.y);');

export class Map3D {
  camera = new Camera();
  show = { objects: true, shadows: true, water: true, turning: false, grid: false, contours: false, arrows: false };
  onDraw = null;           // called after each picture (the labels follow it)
  onLost = null;           // the graphics card dropped everything: the scene has to come again

  /** studio: the background colour of a small scene, [r, g, b] from 0 to 1; null for an island. */
  constructor(canvas, studio = null) {
    this.canvas = canvas;
    this.studio = studio;
    this.shadowSize = studio ? SMALL_SHADOW : SHADOW;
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
  program(name, vertex = name, fragment = SHADERS[`${name}.frag`], above = SHADERS[`${vertex}.vert`]) {
    const { gl } = this, p = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, above], [gl.FRAGMENT_SHADER, fragment]]) {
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
    P.lying = this.program('cards', 'cards', SHADERS['cards.frag'], LYING);
    for (const n of ['ghost', 'ghostx']) P[n] = this.program(n, 'ghost');
    if (!this.studio) {
      P.lines = this.program('lines', 'cap', LINES);
      P.arrows = this.program('arrows', '', ARROW_COLOUR, ARROW_ABOVE);
    }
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
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT32F, this.shadowSize, this.shadowSize);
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
    const s = this.scene = { info, textures: {}, parts: {}, chunks: new Map(), sets: [], models: [], ghosts: null, marks: null };
    this.flat('capLayer', gl.RG8, 1, 1, gl.RG, new Uint8Array(2));
    this.flat('atlas', gl.SRGB8_ALPHA8, info.atlas_size, info.atlas_size, gl.RGBA, null, gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR);
    // room for every kind of block: ones that are not on the island yet come later (change)
    s.textures.tex = this.texture('tex', gl.TEXTURE_2D_ARRAY, gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR, gl.REPEAT);
    gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1 + Math.log2(info.block_size), gl.SRGB8_ALPHA8, info.block_size, info.block_size, info.max_layers);
    gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, 0, info.block_size, info.block_size, 3, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(info.block_size ** 2 * 12).map((_, i) => (i % 4 === 3 ? 255 : 150)));
    this.change(info, data);
    this.lidCut = ALL;
    if (!keepCamera) this.fit(true);
    this.lightChanged();
    if (this.canvas.isConnected) this.paint(performance.now());     // the first picture is made before the page lifts its cover
    if (gl.getError() === gl.OUT_OF_MEMORY) throw new Error('out of graphics memory');
  }

  /** What is new or different on the island: any part of what setScene gets. */
  change(info, data) {
    const { gl, scene: s } = this;
    if (!s) return;
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    if (data.lut) this.flat('lut', gl.RGBA8, 2048, 4, gl.RGBA, data.lut);
    if (data.heights) this.flat('heights', gl.R8, ...s.info.size, gl.RED, data.heights);
    if (data.block_textures) {
      gl.activeTexture(gl.TEXTURE0 + UNITS.tex);
      gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, info.first_layer, s.info.block_size, s.info.block_size, info.layers, gl.RGBA, gl.UNSIGNED_BYTE, data.block_textures);
      gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
    }
    let at = 0, wet = 0;
    for (const [id, n, w] of info.chunks ?? []) {
      this.drop(s.chunks.get(id));
      s.chunks.set(id, { blocks: this.plain(data.blocks.subarray(at, at += n * 8), 8, FACE), water: this.plain(data.water.subarray(wet, wet += w * 8), 8, FACE) });
    }
    if (info.models) this.addModels(info.models, data);
    if (info.draws) {
      const { strides } = s.info;
      for (const k of ['boxes', 'cards', 'instances']) this.drop(s.parts[k]);
      for (const m of s.models) gl.deleteVertexArray(m[0].array), gl.deleteVertexArray(m[1].array);
      s.parts.boxes = this.plain(data.boxes, strides.box, BOX);
      s.parts.cards = this.plain(data.cards, strides.card, CARD);
      const instances = this.buffer(data.instances);
      s.parts.instances = { buffer: instances };
      this.drop(s.parts.arrows);
      s.parts.arrows = this.studio ? null : this.plain(data.arrows, strides.arrow, ARROW);
      const model = (set, first, count, base, from, n) => ({ set, first: first * 4, count, n,
        array: this.array([[set.vertices, strides.vertex, base * strides.vertex, 0, VERTEX], [instances, strides.instance, from, 1, INSTANCE]], set.indices) });
      s.models = info.draws.map(([k, f, n, b, lf, ln, lb, from, count]) => [model(s.sets[k], f, n, b, from, count), model(s.sets[k], lf, ln, lb, from, count)]);
      if (data.cards.length) {
        gl.activeTexture(gl.TEXTURE0 + UNITS.atlas);
        gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, s.info.atlas_size, info.atlas_rows, gl.RGBA, gl.UNSIGNED_BYTE, data.atlas);
        gl.generateMipmap(gl.TEXTURE_2D);
      }
    }
    this.shadowOld = true;
    this.draw();
  }

  /** The models of items that were not on the island before, with their own textures. */
  addModels({ set, size, layers }, data) {
    const { gl, scene: s } = this;
    const texture = this.texture('modelTex', gl.TEXTURE_2D_ARRAY, gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR, gl.REPEAT);
    gl.texImage3D(gl.TEXTURE_2D_ARRAY, 0, gl.SRGB8_ALPHA8, size, size, layers, 0, gl.RGBA, gl.UNSIGNED_BYTE, data.model_textures);
    gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
    s.sets[set] = { texture, vertices: this.buffer(data.model_vertices), indices: this.buffer(data.model_indices, gl.ELEMENT_ARRAY_BUFFER) };
  }

  /** The boxes that show what a click would do ('ghosts'), or that stay ('marks'). */
  setBoxes(which, bytes) {
    if (!this.scene) return;
    this.drop(this.scene[which]);
    this.scene[which] = bytes.length ? this.plain(bytes, GHOST_SIZE, GHOST) : null;
    this.draw();
  }

  flat(name, inner, w, h, format, bytes, min = this.gl.NEAREST, mag = this.gl.NEAREST) {
    const { gl } = this, t = this.scene.textures;
    if (t[name]) gl.deleteTexture(t[name]);
    t[name] = this.texture(name, gl.TEXTURE_2D, min, mag, gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D, 0, inner, w, h, 0, format, gl.UNSIGNED_BYTE, bytes);
  }

  buffer(bytes, target = this.gl.ARRAY_BUFFER) {
    const { gl } = this, b = gl.createBuffer();
    gl.bindVertexArray(null);
    gl.bindBuffer(target, b);
    gl.bufferData(target, bytes, gl.STATIC_DRAW);
    return b;
  }

  /** parts: [buffer, bytes per element, first byte, 1 when per instance, [place, count, type, offset]...] */
  array(parts, indices = null) {
    const { gl } = this, a = gl.createVertexArray();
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
  }

  /** Things drawn one instance each, with a buffer of their own. */
  plain(bytes, stride, fields) {
    if (!bytes.length) return null;
    const buffer = this.buffer(bytes);
    return { buffer, array: this.array([[buffer, stride, 0, 1, fields]]), count: bytes.length / stride };
  }

  drop(part) {
    if (!part) return;
    if (part.blocks !== undefined) { this.drop(part.blocks); this.drop(part.water); return; }
    this.gl.deleteBuffer(part.buffer);
    if (part.array) this.gl.deleteVertexArray(part.array);
  }

  dropScene() {
    const { gl, scene: s } = this;
    this.scene = null;
    if (!s) return;
    Object.values(s.textures).forEach((t) => gl.deleteTexture(t));
    s.sets.forEach((m) => { gl.deleteTexture(m.texture); gl.deleteBuffer(m.vertices); gl.deleteBuffer(m.indices); });
    s.models.flat().forEach((m) => gl.deleteVertexArray(m.array));
    [...s.chunks.values(), ...Object.values(s.parts), s.ghosts, s.marks].forEach((p) => this.drop(p));
  }

  // ---------------------------------------------------------------- view
  /** The whole area from above, at an angle. */
  fit(now = false) {
    if (!this.scene) return;
    const { size: [w, d], ground, fit } = this.scene.info;
    this.camera.speed = 14;
    const flat = this.camera.flat, wide = this.canvas.width / this.canvas.height;
    if (fit) {          // a small scene: all of it, from its front
      const r = Math.hypot(fit[3] - fit[0], fit[4] - fit[1], fit[5] - fit[2]) / 2;
      this.camera.set({ target: [0, 1, 2].map((i) => (fit[i] + fit[i + 3]) / 2), yaw: flat ? 0 : 0.45, pitch: 0.5,
        dist: (r * 1.12) / Math.sin((this.camera.fov * Math.PI) / 360) / Math.max(0.2, Math.min(1, wide)) }, now);
      return this.draw();
    }
    this.camera.set({ target: [w / 2, ground, d / 2], yaw: flat ? 0 : 0.65, pitch: 0.68, dist: flat ? Math.max(d, w / wide) * 1.25 : Math.max(w, d) * 1.05 }, now);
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
    gl.bindTexture(gl.TEXTURE_2D, scene.textures.capLayer);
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
  uniforms(viewProj, now, camera = this.camera) {
    const { gl, light: l } = this, { info } = this.scene, u = new Float32Array(FRAME), eye = camera.eye();
    if (camera.flat) eye[1] = 1e5;          // straight above every spot: no glitter of the sun in the middle of the sea
    u.set(viewProj, 0);
    u.set(invert(viewProj) ?? viewProj, 16);
    u.set(this.lightView, 32);
    u.set([...eye, now / 1000, ...l.sun, this.show.shadows ? 0.85 : 0, ...l.colour, l.exposure, ...l.top, 1,
      ...l.horizon, camera.flat ? 0 : 0.00045, ...l.ground, this.cut + 1, ...info.origin, 31.6, this.show.water && !this.simple ? 1 : 0, 1 / this.shadowSize, 0, ...info.size], 48);
    gl.bindBuffer(gl.UNIFORM_BUFFER, this.frame);
    gl.bufferSubData(gl.UNIFORM_BUFFER, 0, u);
  }

  part(program, thing, corners) {
    if (!thing) return;
    this.gl.useProgram(this.programs[program]);
    this.gl.bindVertexArray(thing.array);
    this.gl.drawArraysInstanced(this.gl.TRIANGLES, 0, corners, thing.count);
  }

  /** The blocks or the water of every chunk. */
  ground(program, what) { for (const c of this.scene.chunks.values()) this.part(program, c[what], 6); }

  models(program, light) {
    const { gl } = this;
    gl.useProgram(this.programs[program]);
    gl.activeTexture(gl.TEXTURE0 + UNITS.modelTex);
    let set = null;
    for (const pair of this.scene.models) {
      const m = pair[light];
      if (m.set !== set) { set = m.set; gl.bindTexture(gl.TEXTURE_2D_ARRAY, set.texture); }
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
    gl.viewport(0, 0, this.shadowSize, this.shadowSize);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.POLYGON_OFFSET_FILL);
    gl.polygonOffset(2, 2);
    this.ground('shadow', 'blocks');
    if (this.show.objects) { this.part('boxshadow', s.parts.boxes, 36); this.models('modelshadow', 1); }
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
    this.scenery(null, this.canvas.width, this.canvas.height, this.viewProj, now, camera, camera.scale(this.canvas.clientHeight), [s.marks, s.ghosts]);
    this.onDraw?.(this.viewProj);
    const again = moving || this.keys.size > 0 || (show.water && !this.simple && !this.still());
    if (again) { this.watchSpeed(gap); this.draw(); }
  }

  /** Draws all there is into `frame` (null: the page). scale: pixels per block on the flat map; boxes: which of them. */
  scenery(frame, w, h, viewProj, now, camera, scale, boxes) {
    const { gl, scene: s, show } = this;
    this.uniforms(viewProj, now, camera);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LESS);
    gl.depthMask(true);
    if (this.shadowOld && show.shadows) this.drawShadows();
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
    gl.viewport(0, 0, w, h);
    if (this.studio) gl.clearColor(...this.studio, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!this.studio) {
      gl.disable(gl.DEPTH_TEST);
      this.part('sky', { array: this.empty, count: 1 }, 3);
      gl.enable(gl.DEPTH_TEST);
    }
    gl.enable(gl.CULL_FACE);
    this.ground('terrain', 'blocks');
    if (show.objects) this.part('boxes', s.parts.boxes, 36);
    gl.disable(gl.CULL_FACE);
    if (this.cut < ALL && this.lidCut === this.cut) this.part('cap', { array: this.empty, count: 1 }, 6);
    if (show.objects) { this.part(camera.flat ? 'lying' : 'cards', s.parts.cards, 6); this.models('models', this.simple ? 1 : 0); }
    if (s.info.ocean) this.part('ocean', { array: this.empty, count: 2 }, 6);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    this.ground('water', 'water');
    if (camera.flat && !this.studio) {
      gl.disable(gl.DEPTH_TEST);
      if (show.grid || show.contours) {
        gl.useProgram(this.programs.lines);
        gl.uniform2f(gl.getUniformLocation(this.programs.lines, 'lines'), show.grid ? (scale >= BLOCKS_FROM ? 1 : 32) : 0, show.contours ? 1 : 0);
        this.part('lines', { array: this.empty, count: 1 }, 6);
      }
      gl.enable(gl.DEPTH_TEST);
      if (show.arrows && show.objects && scale >= ARROWS_FROM) this.part('arrows', s.parts.arrows, 3);
    }
    this.boxes(boxes);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }

  /** What a click would do, over everything: first faintly where the island hides it, then where it shows. */
  boxes(sets) {
    const { gl } = this;
    if (!sets.some((b) => b)) return;
    gl.enable(gl.POLYGON_OFFSET_FILL);
    gl.polygonOffset(-1, -1);
    for (const [program, func] of [['ghostx', gl.GREATER], ['ghost', gl.LEQUAL]]) {
      gl.depthFunc(func);
      for (const b of sets) this.part(program, b, 36);
    }
    gl.depthFunc(gl.LESS);
    gl.disable(gl.POLYGON_OFFSET_FILL);
  }

  /** No water in this area moves. */
  still() { for (const c of this.scene.chunks.values()) if (c.water) return false; return true; }

  /** A picture of the scene as a canvas of w by h pixels, without what the tools show. overlays: with the lines, arrows and marks. */
  picture(camera, w, h, overlays = true) {
    const { gl, scene: s, show } = this, out = Object.assign(document.createElement('canvas'), { width: w, height: h });
    if (!s || gl.isContextLost()) return out;
    const paper = out.getContext('2d'), whole = camera.matrix(w / h), size = Math.min(TILE, Math.max(w, h));
    if (!overlays) this.show = { ...show, grid: false, contours: false, arrows: false };
    const many = gl.createFramebuffer(), one = gl.createFramebuffer(), stores = [];
    const store = (frame, at, samples, format) => {
      const b = gl.createRenderbuffer();
      stores.push(b);
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.bindRenderbuffer(gl.RENDERBUFFER, b);
      gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, format, size, size);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, at, gl.RENDERBUFFER, b);
    };
    store(many, gl.COLOR_ATTACHMENT0, 4, gl.RGBA8);
    store(many, gl.DEPTH_ATTACHMENT, 4, gl.DEPTH_COMPONENT24);
    store(one, gl.COLOR_ATTACHMENT0, 0, gl.RGBA8);
    for (let y = 0; y < h; y += size) for (let x = 0; x < w; x += size) {
      // that square of the picture fills the frame, its first line at the bottom: the order putImageData wants
      const a = w / size, b = -h / size, only = new Float64Array([a, 0, 0, 0, 0, b, 0, 0, 0, 0, 1, 0, (w - 2 * x) / size - 1, (h - 2 * y) / size - 1, 0, 1]);
      gl.frontFace(gl.CW);          // upside down, the other way round
      this.scenery(many, size, size, mul(only, whole), this.last, camera, camera.scale(h), [overlays ? s.marks : null]);
      gl.frontFace(gl.CCW);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, many);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, one);
      gl.blitFramebuffer(0, 0, size, size, 0, 0, size, size, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, one);
      const wide = Math.min(size, w - x), high = Math.min(size, h - y), bytes = new Uint8ClampedArray(wide * high * 4);
      gl.readPixels(0, 0, wide, high, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
      for (let i = 3; i < bytes.length; i += 4) bytes[i] = 255;
      paper.putImageData(new ImageData(bytes, wide, high), x, y);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    stores.forEach((b) => gl.deleteRenderbuffer(b));
    [many, one].forEach((f) => gl.deleteFramebuffer(f));
    this.show = show;
    this.draw();
    return out;
  }

  /** The whole area from straight above, `margin` blocks around it, `scale` pixels per block: [camera, width, height]. */
  above(scale, margin = 8) {
    const { size: [w, d], ground } = this.scene.info, c = new Camera(), h = d + 2 * margin;
    c.flat = true;
    c.set({ target: [w / 2, ground, d / 2], yaw: 0, dist: h / (2 * Math.tan((c.fov * Math.PI) / 360)) }, true);
    return [c, Math.round((w + 2 * margin) * scale), Math.round(h * scale)];
  }

  /** The line of sight through a point of the picture (0..1 from the left and the top), in blocks of the area. */
  sight(x, y) { return this.viewProj ? sight(this.viewProj, 2 * x - 1, 1 - 2 * y) : null; }

  /** The map from straight above, or in 3D. */
  setFlat(on) {
    const c = this.camera, g = c.aim();
    c.flat = on;
    c.set(on ? { yaw: 0 } : { yaw: 0.65, pitch: 0.68, dist: g.dist }, true);
    this.lightChanged();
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
    this.ground('terrainDepth', 'blocks');
    this.ground('waterDepth', 'water');
    if (this.show.objects) { this.part('boxesDepth', s.parts.boxes, 36); this.models('modelsDepth', 1); }
    const p = new Uint8Array(4);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (p.every((v) => v === 255)) return null;
    const depth = p[0] / 255 + p[1] / 65025 + p[2] / 16581375 + p[3] / 4228250625;
    const q = transform(invert(this.viewProj), [nx, ny, 2 * depth - 1]);
    return [q[0] / q[3], q[1] / q[3], q[2] / q[3]];
  }
}
