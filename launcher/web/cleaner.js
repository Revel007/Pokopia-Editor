// The clean-up of a blueprint: the blueprint alone in 3D (or from above), where a click takes a part away, and the lists of its kinds and
// heights. What stands there and what a click does is in the backend (launcher/backend/cleaner.py).
import { askText, clicks, dialog, esc, morph } from './kit.js';
import { Map3D } from './map3d.js';
import { Pointer } from './pointer.js';
import { colourOf } from './preview.js';

const HELP = ['Click: take away', 'Drag over parts: take them away', 'Shift-drag: draw the area', 'Right-click: put back', 'Middle drag: turn', 'Right drag: move', 'Wheel: zoom'];
const FLY = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'ShiftLeft', 'ShiftRight']);
export const TEXTS = [...HELP, 'Clean up blueprint', 'Show what is taken away', 'Whole blueprint (Home)', 'Kinds', 'Heights', 'Untick: leave all of it out  ·  Hover: see where it is', 'Area', 'Whole build',
  'Only items fully inside', 'Take away', 'Keep only this', 'Undo', 'Start over', 'Save as new…', 'Save', 'Use as copy', 'Save blueprint', 'This computer could not start 3D graphics.'];

/** Opens the dialog for blueprint `b`; beside(what, args) asks for data that comes with bytes. Resolves to { how, name }, or null when closed. */
export async function clean(app, b, beside) {
  const { ui, T } = app, copy = b.id === 'clip';
  let [info, data] = await beside('clean', { open: b.id }), s = info.state, view = null, over = '', closed = false;
  const row = (group, r) => `<label class="pe-line" data-key="${esc(r.id)}" data-group="${group}" data-id="${esc(r.id)}"><input type="checkbox" ${r.on ? 'checked' : ''}>${group === 'kinds' ? app.itemPicture(r, 'small') : ''}
    <span>${esc(r.name)}</span><em>${r.kept === r.count || !r.on ? app.number(r.count) : `${app.number(r.kept)} / ${app.number(r.count)}`}</em></label>`;
  const side = () => {
    const a = s.area;
    return `<h3>${esc(T('Kinds'))}</h3><div class="pe-list" data-key="kinds">${s.kinds.map((r) => row('kinds', r)).join('')}</div>
      <h3>${esc(T('Heights'))}</h3><div class="pe-list" data-key="heights">${s.heights.map((r) => row('heights', r)).join('')}</div>
      <div class="pe-card-head"><h3>${esc(T('Area'))}</h3>${app.button(T('Whole build'), 'whole', { disabled: !a.on })}</div>
      <div class="pe-area">${['X', 'Y', 'Z'].map((axis, i) => `<div class="pe-axis"><b>${axis}</b>${[0, 3].map((e) => `<input class="field" type="number" data-end="${i + e}" min="${a.limits[i]}" max="${a.limits[i + 3]}" value="${a.box[i + e]}" aria-label="${axis}">`).join('<i>–</i>')}</div>`).join('')}
      <div class="pe-row"><label for="pe-inside">${esc(T('Only items fully inside'))}</label>${app.toggle('pe-inside', a.whole, T('Only items fully inside'), 'inside')}</div></div>
      <div class="pe-acts">${app.button(`${T('Take away')}${s.take ? ` ${app.number(s.take)}` : ''}`, 'take', { disabled: !s.take })}${app.button(T('Keep only this'), 'keep', { disabled: !s.keep })}</div>`;
  };
  const head = () => `<div class="seg" role="group">${[[false, '3D'], [true, '2D']].map(([flat, n]) => `<button type="button" data-act="flat" data-any-click data-flat="${flat}" aria-pressed="${!!view?.camera.flat === flat}">${n}</button>`).join('')}</div>
    ${ui.iconButton('house', T('Whole blueprint (Home)'), { attrs: { 'data-act': 'fit', 'data-any-click': true } })}<span class="pe-gap"></span>
    <label for="pe-gone">${esc(T('Show what is taken away'))}</label>${app.toggle('pe-gone', s.gone, T('Show what is taken away'), 'gone')}
    ${app.button(T('Undo'), 'undo', { disabled: !s.undo, attrs: { 'data-key': 'undo' } })}${app.button(T('Start over'), 'reset', { disabled: !s.undo, attrs: { 'data-key': 'reset' } })}`;

  const result = await dialog({
    title: `${T('Clean up blueprint')}: ${b.name}`, wide: true,
    answers: [['', app.t('Cancel'), 'quiet'], ['new', T('Save as new…'), ''], copy ? ['copy', T('Use as copy'), 'primary'] : ['over', T('Save'), 'primary']],
    body: `<div class="pe-cleaner"><div class="pe-clean-view"><div class="pe-bar"></div><div class="pe-map"><canvas class="pe-3d" tabindex="0" data-pad-pointer></canvas></div><p class="pe-over"></p><p class="pe-legend">${HELP.map((h) => esc(T(h))).join('  ·  ')}</p></div>
      <div class="pe-clean-side"></div></div>`,
    ready(d) {
      d.classList.add('huge');
      const $ = (q) => d.querySelector(q), canvas = $('.pe-3d');
      canvas.setAttribute('aria-label', b.name);
      const draw = () => {
        morph($('.pe-bar'), head());
        morph($('.pe-clean-side'), side());
        // what the player ticked himself counts more than what the page was made with
        for (const g of ['kinds', 'heights']) for (const r of s[g]) $(`[data-group="${g}"][data-id="${CSS.escape(r.id)}"] input`).checked = r.on;
        for (const x of d.querySelectorAll('[data-answer]')) if (x.dataset.answer) x.disabled = !s.left;
        says();
      };
      const says = () => { $('.pe-over').textContent = over || s.info; };
      const take = (m, bufs) => {
        if (m.changes) view?.change(m.changes, bufs);
        if (bufs.ghosts) view?.setBoxes('ghosts', bufs.ghosts);
        over = m.over;
        if (m.state) { s = m.state; draw(); } else says();
      };
      const act = async (args) => {
        try { const [m, bufs] = await beside('clean', args); if (!closed) take(m, bufs); return m; } catch (e) { if (!closed) app.say(e.message, true); return {}; }
      };
      const pointer = new Pointer({
        canvas, map: () => (view?.scene ? view : null), labels: () => null, tool: () => 'select', home: () => {}, tag: () => {},
        send: (m) => act({ do: 'point', ...m, distance: view.camera.aim().dist }).then((r) => { if (!closed) pointer.answer({ ...r, n: m.n }); }),
      });
      pointer.on_dblclick = () => {};
      const start = () => {
        try {
          view ??= new Map3D(canvas, colourOf($('.pe-map')));
          view.camera.closest = 1.5;
          view.show.water = false;
          view.onDraw = (m) => pointer.drawn(m);
          view.onLost = async () => { [info, data] = await beside('clean', { open: b.id }); if (closed) return; s = info.state; start(); draw(); };
          view.setScene(info, data);
          view.setBoxes('ghosts', data.ghosts);
        } catch (e) {        // the lists do the job without it
          console.error('save editor blueprint', e);
          $('.pe-map').textContent = T('This computer could not start 3D graphics.');
        }
      };
      start();
      draw();
      canvas.focus({ preventScroll: true });
      const area = () => act({ do: 'area', box: [0, 1, 2, 3, 4, 5].map((i) => +$(`[data-end="${i}"]`).value) });
      const cut = () => s.take && act({ do: 'take' });
      clicks(d, {
        flat(x) { view?.setFlat(x.dataset.flat === 'true'); view?.fit(true); draw(); }, fit: () => view?.fit(),
        gone: () => act({ do: 'gone', on: !s.gone }), undo: () => act({ do: 'undo' }), reset: () => act({ do: 'reset' }), whole: () => act({ do: 'area' }),
        inside: () => act({ do: 'area', whole: !s.area.whole }), take: cut, keep: () => act({ do: 'take', keep: true }),
      });
      d.addEventListener('change', (e) => {
        const r = e.target.closest('[data-group]');
        if (r) act({ do: 'group', group: r.dataset.group, id: r.dataset.id, on: e.target.checked });
        else if (e.target.dataset.end) area();
      });
      let lit = null;
      const light = (r) => {
        const key = r && `${r.dataset.group} ${r.dataset.id}`;
        if (key === lit) return;
        lit = key;
        act({ do: 'show', group: r?.dataset.group, id: r?.dataset.id ?? null });
      };
      $('.pe-clean-side').addEventListener('pointerover', (e) => light(e.target.closest('[data-group]')));
      $('.pe-clean-side').addEventListener('pointerleave', () => light(null));
      $('.pe-clean-side').addEventListener('focusin', (e) => light(e.target.closest('[data-group]')));
      d.addEventListener('keydown', (e) => {
        if (e.target.matches('input[type="number"]')) return;
        const ctrl = e.ctrlKey || e.metaKey;
        if (ctrl && e.key.toLowerCase() === 'z') act({ do: 'undo' });
        else if (ctrl) return;
        else if (e.target === canvas && FLY.has(e.code)) { view?.keys.add(e.code); view?.draw(); }
        else if (e.key === 'Delete' || e.key === 'Backspace') cut();
        else if (e.key === 'Home') view?.fit();
        else if (e.key === 'Escape' && s.area.on) act({ do: 'area' });
        else return;
        e.preventDefault();
        e.stopPropagation();
      });
      d.addEventListener('keyup', (e) => view?.keys.delete(e.code));
      canvas.addEventListener('blur', () => view?.keys.clear());
      d.addEventListener('cancel', (e) => { if (s.area.on) e.preventDefault(); });
      d.addEventListener('close', () => { closed = true; pointer.dispose(); view?.dispose(); });
    },
  });
  if (!result) { beside('clean', { close: true }); return null; }
  if (result !== 'new') return { how: result };
  const name = await askText(app, T('Save blueprint'), b.name, T('Save'));
  if (!name) { beside('clean', { close: true }); return null; }
  return { how: 'new', name };
}
