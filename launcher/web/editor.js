// Pokopia Editor's page in the Recompia launcher. The launcher loads this file from the editor's own package, so page and
// backend (launcher/backend) are always of one version, and gives it `host`:
//   ui       the launcher's controls (select, slider, toggleSwitch, button, iconButton, progress, toast)
//   t(text)  its translations, for words the editor's own files do not have
//   send(m)  a message to the backend
// mount(root, host) returns { receive(buffer), focus(), dispose() }; receive takes every message of the backend.
import { Labels } from './labels.js';
import { Map3D } from './map3d.js';

/** Every text of the page. The backend answers with them in the player's language (data/lang). */
export const TEXTS = ['Island Map', 'Island', 'Area', 'Look inside', 'All heights', 'View', 'Whole area', 'Time of day', 'Game models', 'Sun shadows',
  'Moving water', 'Turn slowly', 'Resident homes', 'Habitats', 'Building the 3D view…', 'This save has no island files.',
  'Middle drag: turn the camera (any tool)', 'Right drag: move  ·  Wheel: zoom', 'Double-click: look at a spot',
  'W A S D, Q E: fly  ·  Shift: faster', 'Home: whole area', 'This computer could not start 3D graphics.'];
const VIEW = { models: true, shadows: true, water: true, turning: false, home: true, habitat: true };
const SWITCHES = [['models', 'Game models'], ['home', 'Resident homes'], ['habitat', 'Habitats'], ['shadows', 'Sun shadows'], ['water', 'Moving water'],
  ['turning', 'Turn slowly']];
const HELP = ['Middle drag: turn the camera (any tool)', 'Right drag: move  ·  Wheel: zoom', 'Double-click: look at a spot',
  'W A S D, Q E: fly  ·  Shift: faster', 'Home: whole area'];
const KEYS = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'ShiftLeft', 'ShiftRight']);
const TOP = 127;

/** A message of the backend: its JSON object, or { t: 'data', scene, name, at, size, bytes }. Null: neither. */
export function readMessage(buffer) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  const json = (b) => JSON.parse(new TextDecoder().decode(b));
  try {
    if (bytes[0] === 74) return json(bytes.subarray(1));        // J
    if (bytes[0] !== 66) return null;                           // B
    const n = new DataView(bytes.buffer, bytes.byteOffset + 1, 4).getUint32(0, true);
    return { ...json(bytes.subarray(5, 5 + n)), t: 'data', bytes: bytes.subarray(5 + n) };
  } catch {
    return null;
  }
}

/** Puts the pieces of the scene's data together. add() returns the whole when its last piece came, else null. */
export class Pieces {
  parts = new Map();

  add({ name, at, size, bytes }) {
    if (at === 0 && bytes.length === size) return bytes;
    let p = this.parts.get(name);
    if (!p) this.parts.set(name, p = { whole: new Uint8Array(size), got: 0 });
    p.whole.set(bytes, at);
    p.got += bytes.length;
    if (p.got < size) return null;
    this.parts.delete(name);
    return p.whole;
  }
}

export function mount(root, host) {
  const { ui } = host;
  let texts = {}, areas = [], scene = 0, wanted = null, shown = null, data = {}, pieces = new Pieces();
  let view = { ...VIEW }, map = null, labels = null, gone = false, loading = false;
  const T = (s) => texts[s] ?? s;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  root.classList.add('pe');
  root.innerHTML = `<div class="pe-work" inert><div class="pe-bar"></div>
    <div class="pe-map"><canvas class="pe-3d" tabindex="0" data-pad-pointer></canvas><canvas class="pe-names"></canvas><div class="pe-panel" hidden></div></div></div>
    <div class="pe-cover" role="status"></div>`;
  const $ = (s) => root.querySelector(s);
  const work = $('.pe-work'), cover = $('.pe-cover'), canvas = $('.pe-3d'), panel = $('.pe-panel');

  // ---------------------------------------------------------------- the cover: nothing can be used before all of it is there
  function pause(text, part = null) {
    loading = work.inert = true;
    cover.hidden = false;
    const pct = part == null ? null : Math.round(part * 100);
    cover.innerHTML = `<div class="pe-load"><p>${esc(text)}</p>${ui.progress(pct, { label: text })}</div>`;
    map?.keys.clear();
  }

  function carryOn() {
    loading = work.inert = false;
    cover.hidden = true;
    cover.innerHTML = '';
  }

  /** Instead of the editor: why it cannot go on, with a button when it can be tried again. */
  function stopWith(text, again = null) {
    pause(text);
    cover.innerHTML = `<div class="pe-load"><p>${esc(text)}</p>${again ? ui.button(host.t('Try again'), { variant: 'primary', attrs: { 'data-again': true } }) : ''}</div>`;
    cover.querySelector('[data-again]')?.addEventListener('click', again);
  }

  // ---------------------------------------------------------------- loading an area
  /** Asks for an area; everything waits until it is drawn. */
  function open(area, zone = 0, keepCamera = false) {
    wanted = { area, zone, keepCamera };
    data = {};
    pieces = new Pieces();
    scene++;
    pause(T('Building the 3D view…'));
    host.send({ t: 'open', scene, area, zone, models: view.models });
  }

  async function draw(info) {
    const mine = scene;
    try {
      if (!map) {
        map = new Map3D(canvas);
        labels = new Labels($('.pe-names'));
        map.onDraw = (viewProj) => labels.draw(viewProj, map.camera, map.cut);
        map.onLost = () => { if (shown) open(shown.area, shown.zone, true); };
      }
      labels.clear();
      await labels.set(info.labels, data.portraits);
      if (gone || mine !== scene) return;
      const cut = wanted.keepCamera ? map.cut : TOP;
      apply();
      map.cut = cut;
      map.setScene(info, data, wanted.keepCamera);
      if (cut < TOP) host.send({ t: 'lid', scene, y: cut });
      shown = { area: info.area, zone: info.zone, zones: info.zones };
      data = {};
      bar();
      carryOn();
      canvas.focus({ preventScroll: true });
      if (info.problem) ui.toast(info.problem, 'error');
    } catch (e) {
      console.error('save editor 3D', e);
      stopWith(`${T('This computer could not start 3D graphics.')} ${e.message}`, () => open(info.area, info.zone));
    }
  }

  function apply() {
    for (const k of ['shadows', 'water', 'turning']) map.show[k] = view[k];
    for (const k of ['home', 'habitat']) labels.show[k] = view[k];
  }

  function receive(buffer) {
    const m = readMessage(buffer);
    if (!m || gone) return;
    if (m.t === 'start') {
      ({ texts, areas } = m);
      view = { ...VIEW, ...m.view };
      canvas.setAttribute('aria-label', T('Island Map'));
      if (m.area == null) stopWith(T('This save has no island files.'));
      else open(m.area);
    } else if (m.scene !== scene) {
      // of an area that is not wanted any more
    } else if (m.t === 'loading') pause(m.text, m.part);
    else if (m.t === 'scene_failed') stopWith(m.text, () => open(wanted.area, wanted.zone));
    else if (m.t === 'scene') draw(m);
    else if (m.t === 'data') {
      const whole = pieces.add(m);
      if (whole && m.name.startsWith('lid ')) map?.setLid(...m.name.split(' ').slice(1).map(Number), whole);
      else if (whole) data[m.name] = whole;
    }
  }

  // ---------------------------------------------------------------- controls
  const hourText = (v) => `${String(Math.floor(v / 4)).padStart(2, '0')}:${String((v % 4) * 15).padStart(2, '0')}`;
  const cutText = (y) => (y >= TOP ? T('All heights') : `Y ${y}`);

  function bar() {
    const zones = shown.zones.map((z, i) => [i, z.name]);
    $('.pe-bar').innerHTML = `${ui.select('pe-area', areas.map((a) => [a.id, a.name]), shown.area, { label: T('Island') })}
      ${zones.length > 1 ? ui.select('pe-zone', zones, shown.zone, { label: T('Area') }) : ''}
      <span class="pe-gap"></span>
      <label class="pe-named" for="pe-cut">${esc(T('Look inside'))}</label>${ui.slider('pe-cut', 1, TOP, map.cut, { label: T('Look inside') })}
      ${ui.iconButton('house', T('Whole area'), { id: 'pe-fit' })}
      ${ui.button(T('View'), { icon: 'sliders-horizontal', id: 'pe-view', attrs: { 'aria-expanded': String(!panel.hidden) } })}`;
    says('#pe-cut', cutText);
  }

  function options() {
    panel.innerHTML = `<div class="pe-row"><label for="pe-hour">${esc(T('Time of day'))}</label>${ui.slider('pe-hour', 24, 76, map.hour * 4, { label: T('Time of day') })}</div>
      ${SWITCHES.map(([k, s]) => `<div class="pe-row"><label for="pe-${k}">${esc(T(s))}</label>${ui.toggleSwitch(`pe-${k}`, view[k], { label: T(s), attrs: { 'data-view': k } })}</div>`).join('')}
      <ul class="pe-help">${HELP.map((s) => `<li>${esc(T(s))}</li>`).join('')}</ul>`;
    says('#pe-hour', hourText);
  }

  /** The number beside a slider, in words. The launcher writes the plain number there first. */
  function says(id, words) {
    const input = $(id), out = input?.parentElement.querySelector('output');
    if (out) out.textContent = words(+input.value);
  }

  function changed(e) {
    if (e.target.id === 'pe-area') open(+e.target.value);
    else if (e.target.id === 'pe-zone') open(shown.area, +e.target.value);
  }

  function slid(e) {
    const v = +e.target.value;
    if (e.target.id === 'pe-cut') {
      map.setCut(v);
      if (v < TOP) host.send({ t: 'lid', scene, y: v });
      queueMicrotask(() => says('#pe-cut', cutText));
    } else if (e.target.id === 'pe-hour') {
      map.setHour(v / 4);
      queueMicrotask(() => says('#pe-hour', hourText));
    }
  }

  function clicked(e) {
    const b = e.target.closest('button');
    if (!b || loading) return;
    if (b.id === 'pe-fit') map.fit();
    else if (b.id === 'pe-view') {
      panel.hidden = !panel.hidden;
      b.setAttribute('aria-expanded', String(!panel.hidden));
      if (!panel.hidden) options();
    } else if (b.dataset.view) {
      const k = b.dataset.view;
      view[k] = !view[k];
      b.setAttribute('aria-checked', String(view[k]));
      host.send({ t: 'view', view });
      if (k === 'models') open(shown.area, shown.zone, true);
      else { apply(); map.lightChanged(); }
    }
  }

  // ---------------------------------------------------------------- the camera
  const down = new Map();      // pointers that are down: id -> [x, y]
  let clickAt = null;          // where the button went down, until the pointer moves away
  const place = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; };
  const spread = () => { const [a, b] = [...down.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
  const mouse = {
    pointerdown(e) {
      e.preventDefault();
      canvas.focus({ preventScroll: true });
      canvas.setPointerCapture(e.pointerId);
      down.set(e.pointerId, [e.clientX, e.clientY]);
      clickAt = [e.clientX, e.clientY];
    },
    pointermove(e) {
      const at = down.get(e.pointerId);
      if (!at || !map) return;
      const wide = down.size === 2 ? spread() : 0;
      down.set(e.pointerId, [e.clientX, e.clientY]);
      const dx = e.clientX - at[0], dy = e.clientY - at[1];
      if (!dx && !dy) return;
      map.camera.speed = 14;
      const both = (e.buttons & 3) === 3;
      if (down.size === 2) {
        map.camera.pan(dx / 2, dy / 2);
        map.camera.zoom(Math.log(Math.max(1, wide) / Math.max(1, spread())) / Math.log(0.82));
      } else if (!both && (e.buttons & 2 || e.shiftKey)) map.camera.pan(dx, dy);
      else map.camera.turn(dx, dy);
      map.draw();
    },
    pointerup(e) { down.delete(e.pointerId); },
    pointercancel(e) { down.delete(e.pointerId); },
    contextmenu(e) { e.preventDefault(); },
    dblclick(e) {
      const p = map?.pointAt(...place(e));
      if (!p || Math.hypot(e.clientX - clickAt[0], e.clientY - clickAt[1]) > 6) return;
      map.camera.set({ target: p, dist: Math.min(map.camera.aim().dist, 70) });
      map.draw();
    },
    wheel(e) {
      e.preventDefault();
      if (!map || !e.deltaY) return;
      const steps = (-e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 600 : 1)) / 100;
      map.camera.speed = 14;
      map.camera.zoom(steps, steps > 0 ? map.pointAt(...place(e)) : null);
      map.draw();
    },
    keydown(e) {
      if (!map || e.ctrlKey || e.altKey || e.metaKey) return;
      if (e.code === 'Home') map.fit();
      else if (KEYS.has(e.code)) { map.keys.add(e.code); map.draw(); }
      else return;
      e.preventDefault();
      e.stopPropagation();
    },
    keyup(e) { if (map?.keys.delete(e.code)) e.stopPropagation(); },
    blur() { map?.keys.clear(); },
    // the launcher's controller support: left stick moves, right stick turns, A nearer, X further away
    'pad-pointer': ({ detail: { x, y, scrollX, scrollY, ms, down: pressed } }) => {
      if (!map) return;
      if (x || y) map.camera.pan(-x * ms * 0.6, -y * ms * 0.6);
      if (scrollX || scrollY) map.camera.turn(-scrollX * ms * 0.35, scrollY * ms * 0.35);
      for (const b of pressed) map.camera.zoom(b === 0 ? 2 : -2);
      map.draw();
    },
  };
  for (const [n, f] of Object.entries(mouse)) canvas.addEventListener(n, f, n === 'wheel' ? { passive: false } : undefined);
  root.addEventListener('change', changed);
  root.addEventListener('input', slid);
  root.addEventListener('click', clicked);

  pause(host.t('Starting the save editor'));
  host.send({ t: 'hello', texts: TEXTS });
  return {
    receive,
    focus: () => canvas.focus({ preventScroll: true }),
    dispose() {
      gone = true;
      map?.dispose();
      labels?.clear();
      root.classList.remove('pe');
      root.innerHTML = '';
    },
  };
}
