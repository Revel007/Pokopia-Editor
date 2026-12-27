// The launcher version's page without a page: camera, messages.   node --test tests/test_launcher_web.mjs
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Camera, daylight, invert, lightMatrix, mul, transform } from '../launcher/web/camera.js';

const near = (a, b, e = 1e-6) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < e, `${a} is not ${b}`));

test('a matrix and its inverse', () => {
  const c = new Camera();
  near(mul(c.matrix(1.7), invert(c.matrix(1.7))), [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], 1e-5);
  assert.equal(invert(new Float64Array(16)), null);
});

test('the camera looks at its target and comes to rest at its goal', () => {
  const c = new Camera();
  c.set({ target: [10, 20, 30], dist: 50, pitch: 9 });
  let n = 0;
  while (c.step(1 / 60)) assert.ok(++n < 1000);
  assert.deepEqual([c.target, c.dist, c.pitch, c.goal], [[10, 20, 30], 50, 1.53, null]);
  const p = transform(c.matrix(1), c.target);
  near([p[0] / p[3], p[1] / p[3]], [0, 0]);
});

test('zooming in goes towards the point, zooming out keeps the target', () => {
  const c = new Camera();
  c.set({ target: [0, 0, 0], dist: 100 }, true);
  c.zoom(1, [100, 0, 0]);
  near([c.goal.dist, c.goal.target[0]], [82, 18]);
  c.zoom(-1, [100, 0, 0]);
  near([c.goal.dist, c.goal.target[0]], [100, 18]);
});

test('the shadow picture holds the whole area at every hour', () => {
  for (const hour of [6, 10.5, 12.5, 19]) {
    const m = lightMatrix(daylight(hour).sun, 448, 384);
    for (const p of [[0, 0, 0], [448, 128, 384], [448, 0, 0], [0, 128, 384]]) assert.ok(transform(m, p).slice(0, 3).every((v) => Math.abs(v) <= 1.0001));
  }
});

test('messages and pieces', async () => {
  const { readMessage, Pieces } = await import('../launcher/web/messages.js');
  const enc = new TextEncoder();
  assert.deepEqual(readMessage(enc.encode('J{"t":"ready"}').buffer), { t: 'ready' });
  assert.equal(readMessage(enc.encode('Fxx')), null);
  assert.equal(readMessage(enc.encode('J{')), null);
  const head = enc.encode('{"scene":2,"name":"a","at":2,"size":4}');
  const m = readMessage(new Uint8Array([66, head.length, 0, 0, 0, ...head, 7, 8]));
  assert.deepEqual([m.t, m.scene, [...m.bytes]], ['data', 2, [7, 8]]);
  const p = new Pieces();
  assert.equal(p.add(m), null);
  assert.deepEqual([...p.add({ ...m, at: 0, bytes: new Uint8Array([5, 6]) })], [5, 6, 7, 8]);
});

test('selecting in a list: alone, with Ctrl, with Shift', async () => {
  const { matches, selection } = await import('../launcher/web/kit.js');
  const ids = [5, 6, 7, 8], pick = (old, id, last, keys = {}) => [...selection(new Set(old), ids, id, last, keys)];
  assert.deepEqual(pick([5, 6], 7, 6), [7]);
  assert.deepEqual(pick([5], 7, 5, { ctrlKey: true }), [5, 7]);
  assert.deepEqual(pick([5, 7], 7, 5, { ctrlKey: true }), [5]);
  assert.deepEqual(pick([8], 5, 7, { shiftKey: true }), [5, 6, 7]);
  assert.deepEqual(pick([8], 6, 5, { shiftKey: true, ctrlKey: true }), [8, 5, 6]);
  assert.ok(matches('oak log\neichenstamm', 'EICHEN') && !matches('oak log', 'oak leaf'));
});

test('the line of sight through a point of the picture, in 3D and on the flat map', async () => {
  const { sight } = await import('../launcher/web/camera.js');
  const c = new Camera();
  c.set({ target: [10, 20, 30], dist: 50 }, true);
  const [x, y, z, dx, dy, dz] = sight(c.matrix(1.5), 0, 0), t = (20 - y) / dy;
  near([x + dx * t, z + dz * t], [10, 30], 1e-3);
  c.flat = true;
  c.set({ yaw: 0 }, true);
  const edge = sight(c.matrix(2), 1, -1), high = 50 * Math.tan(Math.PI / 8);
  near(edge.slice(3), [0, -1, 0], 1e-6);
  near([edge[0], edge[2]], [10 + 2 * high, 30 + high], 1e-6);      // right is east, down is south
});

test('icons lie down on the flat map', async () => {
  const [{ LYING }, { SHADERS }] = [await import('../launcher/web/map3d.js'), await import('../launcher/web/shaders.js')];
  assert.notEqual(LYING, SHADERS['cards.vert']);        // the line of the shader that is replaced is still there
});

test('colours: one for all parts or one per part', async () => {
  const { cut, marked, painted } = await import('../launcher/web/colours.js');
  assert.deepEqual([cut([1, 2, 3], 2), cut(null, 3)], [[1, 2, 0], [0, 0, 0]]);
  assert.deepEqual([painted([1, 2, 3], 3, -1, 7), painted([1, 2, 3], 3, 1, 7), painted([1, 2, 3], 1, 2, 7)], [[7, 7, 7], [1, 7, 3], [7, 0, 0]]);
  assert.deepEqual([marked([4, 4, 9], 2, -1), marked([4, 5, 9], 2, -1), marked([4, 5, 9], 2, 1)], [4, null, 5]);
});

test('the pointer: one message at a time, and the camera takes what the tool does not', async () => {
  const { Pointer } = await import('../launcher/web/pointer.js');
  const sent = [], turned = [], canvas = { style: {}, listeners: {}, addEventListener() {}, removeEventListener() {}, focus() {}, setPointerCapture() {},
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 100, height: 100 }), parentElement: { classList: { add() {}, remove() {} } } };
  const camera = { turn: (...a) => turned.push(a), pan: (...a) => turned.push(['pan', ...a]) };
  const p = new Pointer({ canvas, map: () => ({ camera, sight: (x, y) => [x, y, 0, 0, -1, 0], draw() {} }), labels: () => null, tool: () => 'paint', send: (m) => sent.push(m), home() {}, tag() {} });
  const e = (type, x, y, o = {}) => p.handleEvent({ type, clientX: x, clientY: y, pointerId: 1, button: 0, buttons: 1, preventDefault() {}, ...o });
  const kinds = () => sent.splice(0).map((m) => m.kind);
  for (const x of [1, 2, 3, 4]) e('pointermove', x, 0);
  assert.deepEqual(sent.map((m) => [m.kind, m.ray[0]]), [['move', 0.01]]);       // the others wait, and only the last one goes
  p.answer({ n: sent[0].n });
  assert.deepEqual(sent.map((m) => m.ray[0]), [0.01, 0.04]);
  p.answer({ n: sent[1].n });
  kinds();
  e('pointerdown', 10, 10);
  e('pointermove', 20, 10);
  p.answer({ n: sent[0].n, taken: false });                                       // the tool has no use for it
  assert.deepEqual(turned, [[10, 0]]);
  e('pointermove', 25, 10);
  e('pointerup', 25, 10, { buttons: 0 });
  assert.deepEqual([turned.length, kinds()[0]], [2, 'down']);
  p.reset();
  e('pointerdown', 10, 10);
  e('pointerup', 10, 10, { buttons: 0 });                                         // let go before the answer: still a whole click
  p.answer({ n: sent.at(-1).n, taken: true });
  assert.deepEqual(kinds(), ['down', 'up']);
  p.reset();
  e('pointerdown', 10, 10, { button: 2, buttons: 2 });
  e('pointerup', 10, 10, { button: 2, buttons: 0 });
  assert.deepEqual(kinds(), ['right']);
  p.reset();
  e('pointerdown', 10, 10, { button: 2, buttons: 2 });
  e('pointermove', 40, 10, { button: 2, buttons: 2 });
  e('pointerup', 40, 10, { button: 2, buttons: 0 });
  assert.deepEqual([turned.at(-1), kinds().includes('right')], [['pan', 30, 0], false]);
  canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 0, height: 0 });     // another page is shown
  p.reset();
  e('pointermove', 1, 1);
  e('pointerleave', 1, 1);
  assert.deepEqual(sent.map((m) => [m.kind, m.ray]), [['leave', null]]);
  p.answer({ n: 999, rest: true });
  p.dispose();
});

test('the lines and arrows of the flat map are whole shaders', async () => {
  const { ARROW_ABOVE, ARROW_COLOUR, LINES } = await import('../launcher/web/map3d.js');
  for (const s of [ARROW_ABOVE, ARROW_COLOUR, LINES]) {
    assert.ok(s.startsWith('#version 300 es') && s.includes('uniform Frame'));
    assert.equal(s.split('void main()').length, 2);
  }
});

test('on the flat map a block is as wide as the picture says', () => {
  const c = new Camera();
  c.flat = true;
  c.set({ target: [50, 40, 50], yaw: 0, dist: 80 }, true);
  const m = c.matrix(2), at = (x) => transform(m, [x, 40, 50])[0];
  near([(at(51) - at(50)) * 1000 / 2], [c.scale(500)], 1e-6);     // 1000 by 500 pixels
});
