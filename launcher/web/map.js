// The Island Map page. Loading an area pauses the whole editor until it is drawn, with its game models. The tools themselves are in
// the backend (launcher/backend/tools.py): the page sends where the pointer is as a line of sight, and shows what comes back.
import { mark } from './icons.js';
import { clicks, dialog, esc, matches, menu, morph } from './kit.js';
import { Labels } from './labels.js';
import { Map3D } from './map3d.js';
import { MiniMap } from './minimap.js';
import { openFile, Panels, TEXTS as PANEL_TEXTS, tipHtml, TOOLS } from './mappanels.js';
import { Pieces } from './messages.js';
import { Pointer } from './pointer.js';

const VIEW = { models: true, shadows: true, water: true, turning: false, home: true, habitat: true, flat: false, grid: false, contours: false, minimap: true, arrows: true };
const SWITCHES = [['models', 'Game models'], ['home', 'Resident homes'], ['habitat', 'Habitats'], ['sources', 'Water sources'], ['walk', 'Walkable areas'], ['shadows', 'Sun shadows'], ['water', 'Moving water'],
  ['turning', 'Turn slowly']];
// only on the flat map
const FLAT = [['contours', 'Height lines'], ['grid', 'Grid'], ['minimap', 'Mini map'], ['arrows', 'Facing arrows']];
const EXPORT = 8;          // pixels per block in a picture of the whole map
const HELP = ['Middle drag: turn the camera (any tool)', 'Right drag: move  ·  Wheel: zoom', 'Double-click: look at a spot', 'W A S D, Q E: fly  ·  Shift: faster', 'Home: whole area', 'Controller: A click, X right-click, X + right stick zoom'];
const FLY = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'ShiftLeft', 'ShiftRight']);
const MODES = [['all', 'All heights'], ['below', 'Look inside'], ['layer', 'One layer']];
const TOP = 127;

export const page = {
  id: 'map', name: 'Island Map', icon: 'globe',
  texts: ['Island Map', 'Island', 'Area', 'View', 'Whole area', 'Time of day', 'All of these', 'Nothing with that name here', 'Previous one', 'Next one (Enter)', 'Select all', 'Replace blocks…', 'Replace blocks', 'Replace', 'With',
    'Sub Area', 'Where', 'All sub areas', 'Painted blocks keep their colour', 'Search blocks', 'Save layout…', 'Load layout…', 'Load layout', 'Repair', 'Export PNG…', 'Choose folder…', 'Find on map', 'Walk', 'Swim', 'Blocked',
    'Building the 3D view…', 'This save has no island files.', 'This computer could not start 3D graphics.',
    ...SWITCHES.map((s) => s[1]), ...FLAT.map((s) => s[1]), ...MODES.map((s) => s[1]), ...HELP, ...PANEL_TEXTS],
  mount,
};

function mount(root, app) {
  const { ui, T } = app;
  let scene = 0, tags = 0, wanted = null, shown = null, data = {}, pieces = new Pieces();
  const view = { ...VIEW, ...app.start.view }, asides = {};
  let map = null, labels = null, gone = false, now = null, cutting = false, wantedHabitat = null;
  root.classList.add('pe-mappage');
  root.innerHTML = `<div class="pe-bar"></div><div class="pe-mapbody"><div class="pe-strip" role="toolbar"></div><section class="pe-card pe-options"></section>
    <div class="pe-map"><canvas class="pe-3d" tabindex="0" data-pad-pointer></canvas><canvas class="pe-names"></canvas><canvas class="pe-mini" hidden></canvas><div class="pe-tip" hidden></div><div class="pe-hint"></div>
    <div class="pe-panel" hidden></div><div class="pe-found" hidden></div></div></div>`;
  const $ = (s) => root.querySelector(s);
  const canvas = $('.pe-3d'), panel = $('.pe-panel'), tip = $('.pe-tip'), hint = $('.pe-hint');
  canvas.setAttribute('aria-label', T('Island Map'));

  // ---------------------------------------------------------------- the backend
  const looking = () => { const t = map.camera.aim().target; return { looking: [t[0], t[2]] }; };
  /** A button of a panel. Mistakes come back as messages, so nothing has to be caught. */
  const act = (what, args = {}) => app.ask('map', { ...args, ...looking(), act: what }).catch((e) => app.say(e.message, true));
  const get = (what, args = {}) => app.ask('map', { ...args, ...looking(), get: what });
  /** A question answered with bytes as well: [answer, { name: bytes }]. They come before the answer, under the number given here. */
  const beside = async (what, args = {}) => {
    const tag = ++tags;
    const got = asides[tag] = {};
    try { return [await get(what, { ...args, tag }), got]; } finally { delete asides[tag]; }
  };
  const look = (at, size = 1) => {
    map.camera.speed = 8;
    map.camera.set({ target: at, dist: Math.min(map.camera.aim().dist, Math.max(45, size * 1.6)) });
    map.draw();
  };
  const panels = new Panels(app, $('.pe-options'), act, get, beside, look);
  const mini = new MiniMap($('.pe-mini'), () => (shown ? map : null));

  /** Opens the Habitat tool with one recipe already chosen (sent here from the Habitat Guide). */
  async function useHabitat() {
    const recipe = wantedHabitat;
    wantedHabitat = null;
    await act('tool', { tool: 'habitat' });
    await act('set', { recipe });
  }

  /** Asks for an area; the editor waits until it is drawn. */
  function open(area, zone = 0, keepCamera = false) {
    wanted = { area, zone, keepCamera };
    data = {};
    pieces = new Pieces();
    scene++;
    pointer.reset();
    map?.keys.clear();
    app.pause(T('Building the 3D view…'));
    app.send({ t: 'open', scene, area, zone, models: view.models });
  }

  async function draw(info) {
    const mine = scene, got = data;
    data = {};
    try {
      if (!map) {
        map = new Map3D(canvas);
        labels = new Labels($('.pe-names'));
        map.camera.flat = view.flat;
        map.onDraw = (viewProj) => { labels.draw(viewProj, map.camera, map.cut); pointer.drawn(viewProj); mini.frame(); };
        map.onLost = () => { if (shown) open(shown.area, shown.zone, true); };
      }
      labels.clear();
      await labels.set(info.labels, got.portraits);
      if (gone || mine !== scene) return;
      apply();
      map.cut = TOP;
      map.setScene(info, got, wanted.keepCamera);
      shown = { area: info.area, zone: info.zone, zones: info.zones };
      now = null;
      panels.lists = { items: panels.lists.items, blocks: panels.lists.blocks };
      await act('set', { water: !!view.sources, walk: !!view.walk });       // its answer brings the panels too
      bar();
      mini.show(view.flat && view.minimap);
      mini.stale(true);
      app.goOn();
      canvas.focus({ preventScroll: true });
      if (wantedHabitat != null) await useHabitat();
      if (info.problem) ui.toast(info.problem, 'error');
    } catch (e) {
      console.error('save editor 3D', e);
      app.stop(`${T('This computer could not start 3D graphics.')} ${e.message}`, () => open(info.area, info.zone));
    }
  }

  /** What the tools did since the last message: only what is different is in it. */
  async function update(m) {
    const got = data;
    data = {};
    if (m.changes) {
      map.change(m.changes, got);
      if (map.cut < TOP) app.send({ t: 'lid', scene, y: map.cut });
      mini.stale();
    }
    for (const k of ['ghosts', 'marks']) if (got[k]) map.setBoxes(k, got[k]);
    if (m.panel) {
      const cut = m.panel.view.mode === 'all' ? TOP : m.panel.view.y, first = !now, find = JSON.stringify(now?.find);
      now = m.panel;
      if (cut !== map.cut && !cutting) inside(cut);
      if (!first) bar();
      strip();
      hint.textContent = now.hint;
      if (find !== JSON.stringify(now.find)) found();
      panels.show(now);
    }
    for (const [text, kind] of m.said ?? []) app.say(text, kind === 'err');
    pointer.answer(m);
    if (m.labels) { await labels.set(m.labels, got.portraits); panels.stale(); map.draw(); }
    if (m.goto?.look) look(m.goto.look, m.goto.size);
    if (m.goto?.open) open(shown.area, shown.zone, true);
    if (m.goto?.replace != null) replace(m.goto.replace);
    if (m.menu) {
      const [x, y] = pointer.at, pick = await menu(x, y, m.menu, T('Island Map'));
      canvas.focus({ preventScroll: true });
      act('menu', { name: pick });
    }
  }

  function receive(m) {
    if (m.scene !== scene) return;       // of an area that is not wanted any more
    if (m.t === 'loading') app.pause(m.text, m.part);
    else if (m.t === 'scene_failed') app.stop(m.text, () => open(wanted.area, wanted.zone));
    else if (m.t === 'scene') draw(m);
    else if (m.t === 'map') update(m);
    else if (m.t === 'data') {
      const whole = pieces.add(m);
      if (whole && m.name.startsWith('lid ')) map?.setLid(...m.name.split(' ').slice(1).map(Number), whole);
      else if (whole && m.name.startsWith('beside ')) { const [, tag, name] = m.name.split(' '); if (asides[tag]) asides[tag][name] = whole; }
      else if (whole) data[m.name] = whole;
    }
  }

  function flat(on) {
    view.flat = on;
    map.setFlat(on);
    mini.show(on && view.minimap);
    app.send({ t: 'view', view });
    bar();
    if (!panel.hidden) options();
  }

  function apply() {
    for (const k of ['shadows', 'water', 'turning', 'grid', 'contours', 'arrows']) map.show[k] = view[k];
    for (const k of ['home', 'habitat']) labels.show[k] = view[k];
  }

  function inside(y) {
    map.setCut(y);
    mini.stale();
    if (y < TOP) app.send({ t: 'lid', scene, y });
  }

  // ---------------------------------------------------------------- the pointer
  const pointer = new Pointer({
    canvas, map: () => (shown && !root.closest('[inert]') ? map : null), labels: () => (view.home ? labels : null), tool: () => now?.tool,
    send: (m) => app.send({ t: 'point', scene, ...m, distance: map.camera.aim().dist, ...looking() }),
    home: (args) => act('home', args),
    tag(tag, tipped, [x, y]) {
      tip.hidden = !(tag || tipped);
      if (tip.hidden) return;
      morph(tip, tag ? `<b style="color:${esc(tag[1])}">${esc(tag[0])}</b>` : tipHtml(tipped));
      const r = canvas.getBoundingClientRect();
      tip.style.left = `${Math.max(4, Math.min(x - r.left + 18, r.width - tip.offsetWidth - 6))}px`;
      tip.style.top = `${y - r.top + 24 + tip.offsetHeight < r.height ? y - r.top + 24 : y - r.top - tip.offsetHeight - 14}px`;
    },
  });

  // ---------------------------------------------------------------- the bar above and the strip beside
  const hourText = (v) => `${String(Math.floor(v / 4)).padStart(2, '0')}:${String((v % 4) * 15).padStart(2, '0')}`;

  function bar() {
    const zones = shown.zones.map((z, i) => [i, z.name]), v = now?.view ?? { mode: 'all', y: null };
    const icon = (name, label, act_, attrs = {}) => `<button type="button" class="ib" data-act="${act_}" data-any-click title="${esc(label)}" aria-label="${esc(label)}" ${Object.entries(attrs).map(([k, x]) => `${k}="${x}"`).join(' ')}>${mark(name) || ui.icon(name)}</button>`;
    morph($('.pe-bar'), `${ui.select('pe-area', app.start.areas.map((a) => [a.id, a.name]), shown.area, { label: T('Island') })}
      ${zones.length > 1 ? ui.select('pe-zone', zones, shown.zone, { label: T('Area') }) : ''}
      <div class="seg" role="group">${[[true, '2D'], [false, '3D']].map(([flat, name]) => `<button type="button" data-act="flat" data-any-click data-flat="${flat}" aria-pressed="${view.flat === flat}">${name}</button>`).join('')}</div>
      ${ui.select('pe-heights', MODES.map(([k, s]) => [k, T(s)]), v.mode, { label: T('View') })}
      ${v.mode === 'all' ? '' : ui.slider('pe-cut', 1, TOP - 1, v.y, { label: 'Y' })}
      <span class="pe-gap"></span>
      ${ui.textField('pe-map-q', $('#pe-map-q')?.value ?? '', T('Find on map'), { search: true, label: T('Find on map') })}
      ${icon('house', T('Whole area'), 'fit')}${icon('sliders-horizontal', T('View'), 'view', { 'aria-expanded': String(!panel.hidden) })}${icon('more', T('Island'), 'island')}`);
  }

  function strip() {
    morph($('.pe-strip'), TOOLS.map(([k, name, key]) => `<button type="button" data-act="tool" data-any-click data-key="${k}" data-tool="${k}" aria-pressed="${now.tool === k}" title="${esc(T(name))}${key ? ` (${key})` : ''}" aria-label="${esc(T(name))}">${mark(k === 'pick' ? 'drop' : k)}</button>`).join(''));
  }

  function options() {
    morph(panel, `<div class="pe-row"><label for="pe-hour">${esc(T('Time of day'))}</label>${ui.slider('pe-hour', 24, 76, map.hour * 4, { label: T('Time of day') })}</div>
      ${(view.flat ? [...SWITCHES, ...FLAT] : SWITCHES).map(([k, s]) => `<div class="pe-row"><label for="pe-${k}">${esc(T(s))}</label>${ui.toggleSwitch(`pe-${k}`, !!view[k], { label: T(s), attrs: { 'data-act': 'show', 'data-view': k, 'data-any-click': true } })}</div>`).join('')}
      ${view.walk ? `<p class="pe-legend">${[['#46e178', 'Walk'], ['#3282ff', 'Swim'], ['#ff3c3c', 'Blocked']].map(([c, n]) => `<i class="pe-dot" style="background:${c}"></i> ${esc(T(n))}`).join('  ')}</p>` : ''}
      <ul class="pe-help" data-key="help">${HELP.map((s) => `<li>${esc(T(s))}</li>`).join('')}</ul>`);
    says('#pe-hour', hourText);
  }

  /** The number beside a slider, in words. The launcher writes the plain number there first. */
  function says(id, words) {
    const input = $(id), out = input?.parentElement.querySelector('output');
    if (out) out.textContent = words(+input.value);
  }

  // ---------------------------------------------------------------- finding
  let typing = 0;
  function found() {
    const f = now.find, box = $('.pe-found');
    box.hidden = !f;
    if (!f) return;
    morph(box, `<div class="pe-card-head"><h4>${f.at >= 0 ? `${app.number(f.at + 1)} / ` : ''}${f.stops ? app.number(f.stops) : ''}</h4>
        ${ui.iconButton('chevron-left', T('Previous one'), { disabled: !f.stops, attrs: { 'data-act': 'step', 'data-any-click': true, 'data-by': -1 } })}
        ${ui.iconButton('chevron-right', T('Next one (Enter)'), { disabled: !f.stops, attrs: { 'data-act': 'step', 'data-any-click': true, 'data-by': 1 } })}
        ${ui.iconButton('x', app.t('Close'), { attrs: { 'data-act': 'unfind', 'data-any-click': true } })}</div>
      <div class="pe-list">${f.matches.length ? `${f.matches.length > 1 ? `<button type="button" class="pe-line" data-act="match" data-any-click data-key="all" aria-pressed="${f.only == null}"><span>${esc(T('All of these'))}</span></button>` : ''}
        ${f.matches.map((m, n) => `<button type="button" class="pe-line" data-act="match" data-any-click data-key="${n}" data-n="${n}" aria-pressed="${f.only === n}">${app.itemPicture(m, 'small')}<span>${esc(m.name)}</span><em>${esc(m.what)}</em></button>`).join('')}` : `<p>${esc(T('Nothing with that name here'))}</p>`}</div>
      <div class="acts">${f.select ? app.button(`${T('Select all')} (${app.number(f.select)})`, 'pickall') : ''}${f.block != null ? app.button(T('Replace blocks…'), 'swap') : ''}</div>`);
  }

  async function replace(src = null) {
    const { blocks } = await panels.list('blocks'), byId = new Map(blocks.map((b) => [b.id, b])), pick = { src, dst: null, zone: shown.zone, where: 'all' };
    let d = await get('replace', pick);
    const texts = { src: '', dst: '' };
    const tiles = (side) => {
      const list = side === 'src' ? d.here.map((h) => ({ ...byId.get(h.id), count: h.count })).filter((b) => b.id != null) : blocks;
      return list.filter((b) => !texts[side] || matches(b.find, texts[side])).map((b) => `<button type="button" data-any-click data-side="${side}" data-key="${b.id}" data-id="${b.id}" aria-pressed="${b.id === pick[side]}" title="${esc(b.name)}${b.count ? `\n${app.number(b.count)}` : ''}">${app.itemPicture(b)}</button>`).join('');
    };
    const ok = await dialog({
      title: T('Replace blocks'), wide: true, answers: [['', app.t('Cancel'), 'quiet'], ['ok', T('Replace'), 'primary']],
      body: `<div class="pe-two">${[['src', 'Replace'], ['dst', 'With']].map(([k, n]) => `<div><h3>${esc(T(n))} <small data-name="${k}"></small></h3><input class="field" data-find="${k}" placeholder="${esc(T('Search blocks'))}" aria-label="${esc(T('Search blocks'))}"><div class="pe-icons" data-tiles="${k}"></div></div>`).join('')}</div>
        <div class="pe-find">${shown.zones.length > 1 ? ui.select('pe-rep-zone', [...shown.zones.map((z, i) => [i, z.name]), ['all', T('All sub areas')]], shown.zone, { label: T('Sub Area') }) : ''}<span class="pe-where"></span></div><p class="pe-count"></p><p>${esc(T('Painted blocks keep their colour'))}</p>`,
      ready(el) {
        const show = () => {
          for (const k of ['src', 'dst']) {
            morph(el.querySelector(`[data-tiles="${k}"]`), tiles(k));
            el.querySelector(`[data-name="${k}"]`).textContent = byId.get(pick[k])?.name ?? '';
          }
          morph(el.querySelector('.pe-where'), ui.select('pe-rep-where', d.places, pick.where, { label: T('Where') }));
          el.querySelector('.pe-count').textContent = d.text;
          el.querySelector('[data-answer="ok"]').disabled = !d.can;
        };
        const again = async () => { d = await get('replace', pick); show(); };
        el.addEventListener('click', (e) => { const b = e.target.closest('[data-side]'); if (b) { pick[b.dataset.side] = +b.dataset.id; again(); } });
        el.addEventListener('input', (e) => { if (e.target.dataset.find) { texts[e.target.dataset.find] = e.target.value.trim(); show(); } });
        el.addEventListener('change', (e) => {
          if (e.target.id === 'pe-rep-zone') { pick.zone = e.target.value === 'all' ? null : +e.target.value; again(); } else if (e.target.id === 'pe-rep-where') { pick.where = e.target.value; again(); }
        });
        show();
      },
    });
    if (ok) act('replace', pick);
  }

  // ---------------------------------------------------------------- the island as a whole
  async function island(b) {
    const r = b.getBoundingClientRect();
    const pick = await menu(r.right - 220, r.bottom + 4, [['save', T('Save layout…')], ['load', T('Load layout…')], null, ['replace', T('Replace blocks…')], ...(now.repair ? [['repair', `${T('Repair')} (${now.repair})`]] : []), null, ['picture', T('Export PNG…')]], T('Island'));
    if (pick === 'replace') replace();
    else if (pick === 'repair') act('repair');
    else if (pick === 'load') {
      const f = await openFile('.pkisland,.bin,.BIN');
      if (f && await dialog({ title: `${T('Load layout')}: ${f.name}`, body: `<p class="pe-lines">${esc((await get('layout_text')).text)}</p>`, answers: [['', app.t('Cancel'), 'quiet'], ['ok', T('Load layout'), 'primary']] }))
        act('layout_load', { name: f.name, data: await base64(f) });
    } else if (pick) {
      const folder = await app.pickFolder(T('Choose folder…'));
      if (!folder) return;
      if (pick === 'save') act('layout_save', { folder });
      else act('picture', { folder, data: await base64(await picture()) });
    }
  }

  /** The whole map from above, with its names; in 3D what is on the screen. */
  function picture() {
    const [camera, w, h] = map.camera.flat ? map.above(EXPORT) : [map.camera, map.canvas.width, map.canvas.height], out = map.picture(camera, w, h);
    if (map.camera.flat) labels.paint(out.getContext('2d'), camera.matrix(w / h), camera, map.cut, w, h, 70);
    return new Promise((done) => out.toBlob(done, 'image/png'));
  }
  const base64 = (f) => new Promise((done) => { const r = new FileReader(); r.onload = () => done(r.result.split(',')[1]); r.readAsDataURL(f); });

  // ---------------------------------------------------------------- what is pressed
  root.addEventListener('change', (e) => {
    const v = e.target.value;
    if (e.target.id === 'pe-area') open(+v);
    else if (e.target.id === 'pe-zone') open(shown.area, +v);
    else if (e.target.id === 'pe-heights') act('view', { mode: v });
    else if (e.target.id === 'pe-cut') { cutting = false; act('view', { y: +v }); }
  });
  root.addEventListener('input', (e) => {
    const v = +e.target.value;
    if (e.target.id === 'pe-cut') { cutting = true; inside(v); }
    else if (e.target.id === 'pe-hour') { map.setHour(v / 4); queueMicrotask(() => says('#pe-hour', hourText)); }
    else if (e.target.id === 'pe-map-q') { clearTimeout(typing); typing = setTimeout(() => act('find', { text: e.target.value }), 220); }
  });
  const unfind = () => { $('#pe-map-q').value = ''; act('find', { text: '' }); canvas.focus({ preventScroll: true }); };
  clicks(root, {
    tool: (b) => act('tool', { tool: b.dataset.tool }),
    fit: () => map.fit(),
    flat: (b) => flat(b.dataset.flat === 'true'),
    view(b) {
      panel.hidden = !panel.hidden;
      b.setAttribute('aria-expanded', String(!panel.hidden));
      if (!panel.hidden) options();
    },
    island,
    step: (b) => act('find_step', { by: +b.dataset.by }),
    match: (b) => act('find_pick', { n: b.dataset.n == null ? null : +b.dataset.n }),
    pickall: () => act('find_select'),
    swap: () => replace(now.find.block),
    unfind,
    show(b) {
      const k = b.dataset.view;
      view[k] = !view[k];
      options();
      app.send({ t: 'view', view });
      if (k === 'models') open(shown.area, shown.zone, true);
      else if (k === 'sources' || k === 'walk') act('set', { [k === 'walk' ? k : 'water']: view[k] });
      else if (k === 'minimap') mini.show(view.minimap);
      else { apply(); map.lightChanged(); }
    },
  });

  // ---------------------------------------------------------------- keys
  /** What an arrow key moves the selection by: away is where the camera looks. */
  function arrow(key) {
    const q = map.camera.flat ? 0 : ((Math.round(map.camera.aim().yaw / (Math.PI / 2)) % 4) + 4) % 4;
    const right = [[1, 0], [0, -1], [-1, 0], [0, 1]][q], away = [[0, -1], [-1, 0], [0, 1], [1, 0]][q];
    const [x, z] = key === 'ArrowLeft' || key === 'ArrowRight' ? right : away, s = key === 'ArrowLeft' || key === 'ArrowDown' ? -1 : 1;
    return { dx: s * x, dz: s * z };
  }
  root.addEventListener('keydown', (e) => {
    if (!map || !now || e.altKey) return;
    if (e.target.id === 'pe-map-q' && (e.key === 'Enter' || e.key === 'Escape')) {
      if (e.key === 'Escape') unfind(); else act('find_step', { by: e.shiftKey ? -1 : 1 });
      e.preventDefault();
      return e.stopPropagation();
    }
    if (e.target.matches('input, select, textarea')) return;
    const ctrl = e.ctrlKey || e.metaKey, k = e.key.toLowerCase(), picked = now.tool === 'select' && now.about?.count > 0;
    const tool = !ctrl && TOOLS.find((t) => t[2] && t[2].toLowerCase() === k);
    const onMap = e.target === canvas;
    if (ctrl && (k === 'c' || k === 'x') && now.tool === 'select') act('selection', { do: k === 'c' ? 'copy' : 'cut' });
    else if (ctrl && k === 'v') act('paste');
    else if (ctrl && k === 'd' && picked) act('selection', { do: 'dup' });
    else if (ctrl) return;
    else if (onMap && FLY.has(e.code)) { map.keys.add(e.code); map.draw(); }
    else if (e.key === 'Home') map.fit();
    else if (e.key === 'Escape') { act('escape'); pointer.cancel(); }
    else if (tool) act('tool', { tool: tool[0] });
    else if (k === 'r') act('turn', { back: e.shiftKey });
    else if (k === 'l') act('view', { mode: now.view.mode === 'layer' ? 'all' : 'layer' });
    else if (k === '3') flat(!view.flat);
    else if (k === '[' || k === ']') { const by = k === ']' ? 1 : -1; if (now.thing?.size) act('set', { [now.tool === 'height' ? 'height_brush' : 'brush']: now.thing.size + by }); }
    else if (e.key === 'PageUp' || e.key === 'PageDown') { const by = e.key === 'PageUp' ? 1 : -1; act(now.tool === 'stamp' || picked ? 'lift' : 'step', { by }); }
    else if (picked && (e.key === 'Delete' || e.key === 'Backspace')) act('selection', { do: 'delete' });
    else if (picked && k === 'g') act('selection', { do: 'ground' });
    else if (picked && onMap && e.key.startsWith('Arrow')) act('nudge', arrow(e.key));
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
  root.addEventListener('keyup', (e) => { if (map?.keys.delete(e.code)) e.stopPropagation(); });
  canvas.addEventListener('blur', () => map?.keys.clear());

  return {
    receive,
    /** The page is on the screen: loads the first time. What changes on other pages comes by itself (receive). */
    refresh(options = null) {
      if (options?.habitat != null) wantedHabitat = options.habitat;
      if (!shown) {
        if (app.start.area == null) app.stop(T('This save has no island files.'));
        else open(app.start.area);
      } else {
        map?.draw();
        if (now && wantedHabitat != null) useHabitat();
      }
    },
    /** Another page is shown. */
    hide() { map?.keys.clear(); },
    dispose() { gone = true; clearTimeout(typing); pointer.dispose(); panels.dispose(); mini.dispose(); map?.dispose(); labels?.clear(); },
  };
}
