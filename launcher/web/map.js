// The Island Map page. Loading an area pauses the whole editor until it is drawn, with its game models.
import { clicks, esc, morph } from './kit.js';
import { Labels } from './labels.js';
import { Map3D } from './map3d.js';
import { Pieces } from './messages.js';

const VIEW = { models: true, shadows: true, water: true, turning: false, home: true, habitat: true };
const SWITCHES = [['models', 'Game models'], ['home', 'Resident homes'], ['habitat', 'Habitats'], ['shadows', 'Sun shadows'], ['water', 'Moving water'],
  ['turning', 'Turn slowly']];
const HELP = ['Middle drag: turn the camera (any tool)', 'Right drag: move  ·  Wheel: zoom', 'Double-click: look at a spot',
  'W A S D, Q E: fly  ·  Shift: faster', 'Home: whole area'];
const KEYS = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'ShiftLeft', 'ShiftRight']);
const TOP = 127;

export const page = {
  id: 'map', name: 'Island Map', icon: 'globe',
  texts: ['Island Map', 'Island', 'Area', 'Look inside', 'All heights', 'View', 'Whole area', 'Time of day', ...SWITCHES.map((s) => s[1]), ...HELP,
    'Building the 3D view…', 'This save has no island files.', 'This computer could not start 3D graphics.'],
  mount,
};

function mount(root, app) {
  const { ui, T } = app;
  let scene = 0, wanted = null, shown = null, data = {}, pieces = new Pieces();
  const view = { ...VIEW, ...app.start.view };
  let map = null, labels = null, gone = false, old = false;
  root.classList.add('pe-mappage');
  root.innerHTML = `<div class="pe-bar"></div><div class="pe-map"><canvas class="pe-3d" tabindex="0" data-pad-pointer></canvas><canvas class="pe-names"></canvas>
    <div class="pe-panel" hidden></div></div>`;
  const $ = (s) => root.querySelector(s);
  const canvas = $('.pe-3d'), panel = $('.pe-panel');
  canvas.setAttribute('aria-label', T('Island Map'));

  // ---------------------------------------------------------------- loading an area
  /** Asks for an area; the editor waits until it is drawn. */
  function open(area, zone = 0, keepCamera = false) {
    wanted = { area, zone, keepCamera };
    data = {};
    pieces = new Pieces();
    scene++;
    old = false;
    map?.keys.clear();
    app.pause(T('Building the 3D view…'));
    app.send({ t: 'open', scene, area, zone, models: view.models });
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
      if (cut < TOP) app.send({ t: 'lid', scene, y: cut });
      shown = { area: info.area, zone: info.zone, zones: info.zones };
      data = {};
      bar();
      app.goOn();
      canvas.focus({ preventScroll: true });
      if (info.problem) ui.toast(info.problem, 'error');
    } catch (e) {
      console.error('save editor 3D', e);
      app.stop(`${T('This computer could not start 3D graphics.')} ${e.message}`, () => open(info.area, info.zone));
    }
  }

  function apply() {
    for (const k of ['shadows', 'water', 'turning']) map.show[k] = view[k];
    for (const k of ['home', 'habitat']) labels.show[k] = view[k];
  }

  function receive(m) {
    if (m.scene !== scene) return;       // of an area that is not wanted any more
    if (m.t === 'loading') app.pause(m.text, m.part);
    else if (m.t === 'scene_failed') app.stop(m.text, () => open(wanted.area, wanted.zone));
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
    morph($('.pe-bar'), `${ui.select('pe-area', app.start.areas.map((a) => [a.id, a.name]), shown.area, { label: T('Island') })}
      ${zones.length > 1 ? ui.select('pe-zone', zones, shown.zone, { label: T('Area') }) : ''}
      <span class="pe-gap"></span>
      <label class="pe-named" for="pe-cut">${esc(T('Look inside'))}</label>${ui.slider('pe-cut', 1, TOP, map.cut, { label: T('Look inside') })}
      ${ui.iconButton('house', T('Whole area'), { attrs: { 'data-act': 'fit' } })}
      ${ui.button(T('View'), { icon: 'sliders-horizontal', attrs: { 'data-act': 'view', 'data-any-click': true, 'aria-expanded': String(!panel.hidden) } })}`);
    says('#pe-cut', cutText);
  }

  function options() {
    morph(panel, `<div class="pe-row"><label for="pe-hour">${esc(T('Time of day'))}</label>${ui.slider('pe-hour', 24, 76, map.hour * 4, { label: T('Time of day') })}</div>
      ${SWITCHES.map(([k, s]) => `<div class="pe-row"><label for="pe-${k}">${esc(T(s))}</label>${ui.toggleSwitch(`pe-${k}`, view[k], { label: T(s), attrs: { 'data-act': 'show', 'data-view': k, 'data-any-click': true } })}</div>`).join('')}
      <ul class="pe-help">${HELP.map((s) => `<li>${esc(T(s))}</li>`).join('')}</ul>`);
    says('#pe-hour', hourText);
  }

  /** The number beside a slider, in words. The launcher writes the plain number there first. */
  function says(id, words) {
    const input = $(id), out = input?.parentElement.querySelector('output');
    if (out) out.textContent = words(+input.value);
  }

  root.addEventListener('change', (e) => {
    if (e.target.id === 'pe-area') open(+e.target.value);
    else if (e.target.id === 'pe-zone') open(shown.area, +e.target.value);
  });
  root.addEventListener('input', (e) => {
    const v = +e.target.value;
    if (e.target.id === 'pe-cut') {
      map.setCut(v);
      if (v < TOP) app.send({ t: 'lid', scene, y: v });
      queueMicrotask(() => says('#pe-cut', cutText));
    } else if (e.target.id === 'pe-hour') {
      map.setHour(v / 4);
      queueMicrotask(() => says('#pe-hour', hourText));
    }
  });
  clicks(root, {
    fit: () => map.fit(),
    view(b) {
      panel.hidden = !panel.hidden;
      b.setAttribute('aria-expanded', String(!panel.hidden));
      if (!panel.hidden) options();
    },
    show(b) {
      const k = b.dataset.view;
      view[k] = !view[k];
      b.setAttribute('aria-checked', String(view[k]));
      app.send({ t: 'view', view });
      if (k === 'models') open(shown.area, shown.zone, true);
      else { apply(); map.lightChanged(); }
    },
  });

  // ---------------------------------------------------------------- the camera
  const down = new Map();      // pointers that are down: id -> [x, y]
  let clickAt = null;          // where the button went down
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

  return {
    receive,
    /** The page is on the screen: loads the first time, and again when the save changed meanwhile (names, homes). */
    refresh() {
      if (!shown) {
        if (app.start.area == null) app.stop(T('This save has no island files.'));
        else open(app.start.area);
      } else if (old) open(shown.area, shown.zone, true);
      else map?.draw();
    },
    changed() { old = true; },
    /** Another page is shown: a scene that is still coming is not wanted any more. */
    hide() { map?.keys.clear(); },
    dispose() { gone = true; map?.dispose(); labels?.clear(); },
  };
}
