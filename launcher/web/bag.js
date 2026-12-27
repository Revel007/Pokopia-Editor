// The Bag page: the bag's slots, every item beside them, and what to do with the chosen ones.
import { Colours, cut, dot, TEXTS as COLOUR_TEXTS } from './colours.js';
import { askText, clicks, dialog, drags, esc, matches, menu, morph, selection } from './kit.js';

const COLS = 10;
const SORTS = [['name', 'Sort: Name'], ['id', 'Sort: ID'], ['category', 'Sort: Category']];
const FILTERS = [['icons', 'With icon'], ['obtained', 'In my catalog'], ['once', 'One per name'], ['dlc', 'DLC'], ['event', 'Event']];
const HELP = ['Click, Ctrl-, Shift-click or drag on empty space: select', 'Drag onto a slot: swap  ·  hold Ctrl: copy', 'Drag onto the item list: remove',
  'Del: clear  ·  + / -: amount  ·  Ctrl+C / Ctrl+V: copy slots'];

export const page = {
  id: 'bag', name: 'Bag', icon: 'bag',
  texts: ['Your bag', 'Second bar', 'Bag tools', 'Items', 'Search items by name or ID', 'All categories', 'No items match. Try another category or clear the filters.', 'Drop here to remove from the bag',
    'Nothing selected', 'Click a slot in the bag, or pick an item above and drag it into the bag.', 'Amount', 'Color', 'Put in selected', 'Add to bag', 'Set amount', 'Paint', 'Clear', 'Full stack (255)',
    'Copy into empty slots', 'Copy (Ctrl+C)', 'Paste (Ctrl+V)', 'Show in item list', 'Sort by item ID', 'Sort A–Z', 'Select all filled slots', 'All stacks to the chosen amount', 'Load bag preset', 'Save bag preset…',
    'Load bag preset…', 'Load', 'Delete', 'Open file…', 'Choose folder…', 'No presets yet', 'Loading replaces the whole bag', 'Choose an item in the list first.', 'No empty slot in the main bag', 'slots selected',
    ...SORTS.map((s) => s[1]), ...FILTERS.map((f) => f[1]), ...HELP, ...COLOUR_TEXTS],
  mount(root, app) {
    const { ui, T } = app, colours = new Colours(app);
    let all = null, d = null, sel = new Set(), last = null, item = 0, clip = [], count = 1, seen = '', looking = false;      // looking: at the item of the list, not at the chosen slots
    let text = '', category = '', sort = 'name', on = new Set(['once']);
    const slot = (s) => d.slots[s], filled = () => [...sel].filter((s) => slot(s)[0]).sort((a, b) => a - b), chosen = () => [...sel].sort((a, b) => a - b);
    const el = (q) => root.querySelector(q);

    // ---------------------------------------------------------------- the slots
    function grid() {
      const one = (s) => {
        const [i, n, paint] = slot(s), x = all.byId.get(i);
        return `<button type="button" data-act="slot" data-any-click data-key="${s}" data-slot="${s}" ${i ? 'data-drag' : ''} aria-pressed="${sel.has(s)}" title="${x ? `${esc(x.name)}  ×${n}` : ''}" aria-label="${s}${x ? ` ${esc(x.name)} ×${n}` : ''}">
          ${x ? `${app.itemPicture(x)}<b>${n}</b>${paint ? `<i class="pe-dot" style="${dot(paint, all.colours)}"></i>` : ''}` : ''}</button>`;
      };
      const row = (from, to) => Array.from({ length: to - from }, (_, k) => one(from + k)).join('');
      morph(el('.pe-bag-main'), row(0, d.main));
      morph(el('.pe-bag-bar'), row(d.main, d.slots.length));
      el('.pe-filled').textContent = d.filled;
    }
    function select(slots, at = null) {
      sel = new Set(slots);
      looking = false;
      last = at ?? (sel.size === 1 ? [...sel][0] : last);
      grid();
      about();
    }

    // ---------------------------------------------------------------- the item list
    function shown() {
      const have = new Set(d.obtained), number = /^#?\d+$/.test(text) ? +text.replace('#', '') : null;
      const list = all.items.filter((i) => (!category || i.category === category) && (!on.has('icons') || i.picture) && (!on.has('obtained') || have.has(i.id))
        && (!(on.has('dlc') || on.has('event')) || (on.has('dlc') && i.kind === all.dlc) || (on.has('event') && i.kind && i.kind !== all.dlc))
        && (number != null ? i.id === number || i.name.includes(String(number)) : !text || matches(i.find, text)) && (number != null || !on.has('once') || i.first));
      if (sort === 'id') return list.sort((a, b) => a.id - b.id);
      const sorted = app.sort(list);
      return sort === 'category' ? sorted.sort((a, b) => all.order.get(a.category) - all.order.get(b.category)) : sorted;
    }
    function items() {
      const list = shown(), have = new Set(d.obtained);
      const key = JSON.stringify([text, category, sort, [...on], have.size]);
      if (key !== seen) {
        seen = key;
        el('.pe-items').innerHTML = list.length ? list.map((i) => `<button type="button" class="pe-tile" data-act="item" data-any-click data-drag data-id="${i.id}" aria-pressed="${i.id === item}" title="${esc(i.note ? `${i.name}: ${i.note}` : i.name)}">
          ${app.itemPicture(i)}<span>${esc(i.name)}</span>${i.tag ? `<em>${esc(i.tag)}</em>` : ''}${on.has('once') && i.same > 1 ? `<small>×${i.same}</small>` : ''}${have.has(i.id) ? '<i class="pe-have"></i>' : ''}</button>`).join('')
          : `<p class="pe-empty">${esc(T('No items match. Try another category or clear the filters.'))}</p>`;
      } else for (const b of el('.pe-items').children) b.setAttribute?.('aria-pressed', String(+b.dataset.id === item));
      el('.pe-item-count').textContent = app.number(list.length);
    }
    function show(id) {
      item = id;
      if (!shown().some((i) => i.id === id)) { text = `#${id}`; category = ''; on = new Set(['once']); find(); }
      items();
      el(`.pe-items [data-id="${id}"]`)?.scrollIntoView({ block: 'center' });
      about();
    }
    const find = () => morph(el('.pe-find'), `${ui.textField('pe-bag-q', text, T('Search items by name or ID'), { search: true, label: T('Search items by name or ID') })}
      ${ui.select('pe-bag-cat', [['', T('All categories')], ...all.categories.map((c) => [c.id, c.name])], category, { label: T('All categories') })}
      ${ui.select('pe-bag-sort', SORTS.map(([k, s]) => [k, T(s)]), sort, { label: T('Sort: Name') })}
      <div class="pe-chips">${FILTERS.map(([k, s]) => `<button type="button" class="btn pe-chip small" data-act="filter" data-any-click data-id="${k}" aria-pressed="${on.has(k)}">${esc(T(s))}</button>`).join('')}<small class="pe-item-count"></small></div>`);

    // ---------------------------------------------------------------- what is chosen
    let asked = 0;
    async function about() {
      const n = ++asked, slots = looking && item ? [] : chosen(), full = filled(), one = slots.length === 1 ? slots[0] : null;
      const kinds = new Set(slots.map((s) => slot(s)[0]).filter(Boolean));
      const inView = kinds.size === 1 ? [...kinds][0] : kinds.size ? null : item;     // whose colours the picker offers
      colours.fit(inView ? all.byId.get(inView).parts : 3, !inView);
      if (one != null && slot(one)[0] && slot(one)[2]) colours.paint = [...slot(one)[2]];
      const x = one != null ? all.byId.get(slot(one)[0]) : slots.length ? null : all.byId.get(item);
      let facts = { title: `${slots.length} ${T('slots selected')}`, lines: [] };
      if (!slots.length && !item) facts = { title: T('Nothing selected'), lines: [T('Click a slot in the bag, or pick an item above and drag it into the bag.')] };
      else if (slots.length < 2) facts = await app.ask('about_item', one != null ? { slot: one } : { item });
      if (n !== asked) return;
      morph(el('.pe-chosen'), `<div class="pe-about">${x ? app.itemPicture(x) : '<i class="pe-pic none"></i>'}<div><h4>${esc(facts.title)}</h4>${facts.lines.map((l) => `<p>${esc(l)}</p>`).join('')}</div></div>
        <div class="pe-field"><label for="pe-count">${esc(T('Amount'))}</label><input class="field pe-number" id="pe-count" type="number" min="1" max="255" value="${count}">
          <div class="pe-chips">${[1, 10, 50, 99, 255].map((v) => `<button type="button" class="btn pe-chip small" data-act="count" data-any-click data-n="${v}">${v}</button>`).join('')}</div></div>
        <div class="pe-field"><span>${esc(T('Color'))}</span><div class="pe-picker">${colours.html()}</div></div>
        <div class="acts">${app.button(T('Put in selected'), 'put', { variant: 'primary', disabled: !item })}${app.button(T('Add to bag'), 'add', { disabled: !item })}
          ${app.button(T('Set amount'), 'amount', { disabled: !full.length })}${app.button(T('Paint'), 'paint', { disabled: !full.some((s) => all.byId.get(slot(s)[0]).parts) })}${app.button(T('Clear'), 'clear', { disabled: !full.length })}</div>`);
    }

    // ---------------------------------------------------------------- what can be done
    const number = () => { count = Math.max(1, Math.min(255, Math.round(+el('#pe-count').value) || 1)); return count; };
    const paint = () => cut(colours.paint, all.byId.get(item)?.parts ?? 0);
    async function put(slots = chosen(), stack = false) {
      if (!item) return ui.toast(T('Choose an item in the list first.'));
      if (!slots.length) return add();
      looking = false;
      await app.edit('put', { slots, item, count: number(), paint: paint(), stack });
    }
    async function add() {
      if (!item) return ui.toast(T('Choose an item in the list first.'));
      const free = d.slots.findIndex(([i], s) => !i && s < d.main);
      if (await app.edit('add_item', { item, count: number(), paint: paint() }) && free >= 0) select([free]);
    }
    const does = {
      put: () => put(),
      add,
      amount: () => app.edit('amount', { slots: filled(), count: number() }),
      full: () => app.edit('amount', { slots: filled(), count: 255 }),
      paint: () => app.edit('paint_slots', { slots: filled(), paint: colours.paint }),
      clear: () => (filled().length ? app.edit('empty_slots', { slots: filled() }) : null),
      duplicate: () => app.edit('duplicate', { slots: filled() }),
      copy() { clip = filled().map((s) => slot(s)); },
      async paste() {
        if (!clip.length) return;
        const at = sel.size ? Math.min(...sel) : d.slots.findIndex(([i]) => !i);
        if (at >= 0 && await app.edit('paste', { at, clip })) select(clip.map((_, k) => at + k).filter((s) => s < d.slots.length), at);
      },
      find: () => show(slot(filled()[0])[0]),
      filled: () => select(d.slots.flatMap(([i], s) => (i ? [s] : []))),
      by_id: () => app.edit('sort_bag', { by: 'id' }),
      by_name: () => app.edit('sort_bag', { by: 'name' }),
      all: () => app.edit('amount', { count: number() }),
      keep: keepPreset,
      load: presets,
    };

    // ---------------------------------------------------------------- presets
    async function keepPreset() {
      const name = await askText(app, T('Save bag preset…'), '', T('Save'));
      if (name) await tell(() => app.ask('keep_preset', { name }));
    }
    async function tell(work) {
      try { const r = await work(); if (r?.said) app.say(r.said); return r; } catch (e) { ui.toast(e.message, 'error'); return null; }
    }
    async function presets() {
      const { presets: list } = await app.ask('presets');
      let read = null;
      const answer = await dialog({
        title: T('Load bag preset'), wide: true, answers: [['', app.t('Cancel'), 'quiet'], ['folder', T('Save bag preset…')], ['file', T('Open file…')]],
        body: `<p>${esc(T('Loading replaces the whole bag'))}</p>${list.length ? list.map((p, n) => `<div class="pe-row"><b>${esc(p.name)} <small>${p.entries.length}</small></b>
          <button type="button" class="btn primary" data-any-click data-answer="load ${n}">${esc(T('Load'))}</button><button type="button" class="btn" data-any-click data-answer="drop ${n}">${esc(T('Delete'))}</button></div>`).join('') : `<p>${esc(T('No presets yet'))}</p>`}`,
      });
      const [what, n] = (answer ?? '').split(' ');
      if (what === 'load') read = list[+n].entries;
      else if (what === 'file') read = await openFile();
      else if (what === 'folder') {
        const folder = await app.pickFolder(T('Choose folder…'));
        const name = folder && await askText(app, T('Save bag preset…'), 'bag_preset', T('Save'));
        if (name) await tell(() => app.ask('keep_preset', { name, folder }));
      } else if (what === 'drop' && await dialog({ title: `${T('Delete')}: ${list[+n].name}`, body: '', answers: [['', app.t('Cancel'), 'quiet'], ['ok', T('Delete'), 'danger']] })) {
        await tell(() => app.ask('drop_preset', { name: list[+n].name }));
        return presets();
      }
      if (read) { sel = new Set(); await app.edit('preset', { entries: read }); }
    }
    const openFile = () => new Promise((done) => {
      const input = Object.assign(document.createElement('input'), { type: 'file', accept: '.json,application/json' });
      input.addEventListener('cancel', () => done(null));
      input.addEventListener('change', async () => { try { done(JSON.parse(await input.files[0].text())); } catch { done({}); } });
      input.click();
    });

    // ---------------------------------------------------------------- menus
    async function slotMenu(x, y) {
      const any = filled().length;
      const pick = await menu(x, y, [['put', T('Put in selected'), { off: !item }], ['amount', `${T('Set amount')}: ${number()}`, { off: !any }], ['full', T('Full stack (255)'), { off: !any }],
        ['paint', T('Paint'), { off: !filled().some((s) => all.byId.get(slot(s)[0]).parts) }], null, ['copy', T('Copy (Ctrl+C)'), { off: !any }], ['paste', T('Paste (Ctrl+V)'), { off: !clip.length }],
        ['duplicate', T('Copy into empty slots'), { off: !any }], ['find', T('Show in item list'), { off: any !== 1 }], null, ['filled', T('Select all filled slots')], ['clear', T('Clear'), { off: !any }]], T('Bag'));
      does[pick]?.();
    }
    async function tools(b) {
      const r = b.getBoundingClientRect();
      const pick = await menu(r.left, r.bottom + 4, [['by_id', T('Sort by item ID')], ['by_name', T('Sort A–Z')], null, ['filled', T('Select all filled slots')], ['all', `${T('All stacks to the chosen amount')}: ${number()}`], null,
        ['keep', T('Save bag preset…')], ['load', T('Load bag preset…')]], T('Bag tools'));
      does[pick]?.();
    }

    // ---------------------------------------------------------------- mouse and keys
    clicks(root, {
      ...does, tools,
      slot: (b, e) => select(selection(sel, d.slots.map((_, s) => s), +b.dataset.slot, last, e), e.shiftKey ? last : +b.dataset.slot),
      item: (b) => { item = +b.dataset.id; looking = true; items(); about(); },
      filter: (b) => { if (!on.delete(b.dataset.id)) on.add(b.dataset.id); find(); items(); },
      count: (b) => { count = +b.dataset.n; el('#pe-count').value = count; },
      ...colours.acts(() => morph(el('.pe-picker'), colours.html())),
    });
    root.addEventListener('dblclick', (e) => {
      const s = e.target.closest('[data-slot]');
      if (s) put([+s.dataset.slot]);
      else if (e.target.closest('.pe-items [data-id]')) put();
    });
    root.addEventListener('contextmenu', (e) => {
      const s = e.target.closest('[data-slot]');
      if (!s) return;
      e.preventDefault();
      if (!sel.has(+s.dataset.slot)) select([+s.dataset.slot]);
      slotMenu(e.clientX, e.clientY);
    });
    root.addEventListener('input', (e) => { if (e.target.id === 'pe-bag-q') { text = e.target.value.trim(); items(); } else if (e.target.id === 'pe-count') count = +e.target.value || 1; });
    root.addEventListener('change', (e) => {
      if (e.target.id === 'pe-bag-cat') { category = e.target.value; items(); } else if (e.target.id === 'pe-bag-sort') { sort = e.target.value; items(); }
    });
    root.addEventListener('keydown', (e) => {
      if (e.target.matches('input, select')) return;
      const s = e.target.closest('[data-slot]'), step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -COLS, ArrowDown: COLS }[e.key], ctrl = e.ctrlKey || e.metaKey;
      if (s && step && !ctrl) {
        const to = +s.dataset.slot + step;
        if (to < 0 || to >= d.slots.length) return;
        select(e.shiftKey ? [...sel, to] : [to], to);
        el(`[data-slot="${to}"]`).focus();
      } else if (s && (e.key === 'Delete' || e.key === 'Backspace')) does.clear();
      else if (s && (e.key === '+' || e.key === '=' || e.key === '-')) { if (filled().length) app.edit('amount', { slots: filled(), by: e.key === '-' ? -1 : 1 }); }
      else if (ctrl && e.key.toLowerCase() === 'a') does.filled();
      else if (ctrl && e.key.toLowerCase() === 'c') does.copy();
      else if (ctrl && e.key.toLowerCase() === 'v') does.paste();
      else if (e.key === 'Escape' && sel.size) select([]);
      else return;
      e.preventDefault();
      e.stopPropagation();
    });
    drags(root, {
      start(b) {
        const x = all.byId.get(b.dataset.slot != null ? slot(+b.dataset.slot)[0] : +b.dataset.id);
        return { slot: b.dataset.slot != null ? +b.dataset.slot : null, item: x.id, html: app.itemPicture(x) };
      },
      over: (x, at) => at.closest('[data-slot]') ?? (x.slot != null ? at.closest('.pe-items-card') : null),
      async drop(x, to, e) {
        if (to.dataset.slot == null) {      // onto the item list: away with it
          const slots = sel.has(x.slot) ? filled() : [x.slot];
          sel = new Set();
          return app.edit('empty_slots', { slots });
        }
        const s = +to.dataset.slot;
        if (x.slot != null) {
          if (x.slot === s) return;
          sel = new Set([s]);
          return app.edit('move_slot', { from: x.slot, to: s, copy: e.ctrlKey || e.metaKey });
        }
        item = x.item;
        items();
        const group = sel.has(s) && sel.size > 1;
        const slots = group ? chosen() : [s];
        if (!group) sel = new Set([s]);
        last = s;
        await put(slots, !group);
      },
    });
    // a frame drawn from beside the slots selects what it touches
    root.addEventListener('pointerdown', (e) => {
      const area = e.target.closest('.pe-bag');
      if (!area || e.button || e.target.closest('button')) return;
      const keep = e.ctrlKey || e.metaKey || e.shiftKey ? [...sel] : [], band = Object.assign(document.createElement('i'), { className: 'pe-band' });
      document.body.append(band);
      area.setPointerCapture(e.pointerId);
      const move = (m) => {
        const [l, r, t, b] = [Math.min(e.clientX, m.clientX), Math.max(e.clientX, m.clientX), Math.min(e.clientY, m.clientY), Math.max(e.clientY, m.clientY)];
        Object.assign(band.style, { left: `${l}px`, top: `${t}px`, width: `${r - l}px`, height: `${b - t}px` });
        const hit = [...area.querySelectorAll('[data-slot]')].filter((s) => { const q = s.getBoundingClientRect(); return q.left < r && q.right > l && q.top < b && q.bottom > t; }).map((s) => +s.dataset.slot);
        sel = new Set([...keep, ...hit]);
        for (const s of area.querySelectorAll('[data-slot]')) s.setAttribute('aria-pressed', String(sel.has(+s.dataset.slot)));
      };
      const end = () => { band.remove(); area.removeEventListener('pointermove', move); select(sel); el(`[data-slot="${chosen()[0] ?? 0}"]`).focus({ preventScroll: true }); };
      area.addEventListener('pointermove', move);
      area.addEventListener('lostpointercapture', end, { once: true });
      if (!keep.length) select([]);
    });

    // the slots are as big as the height of the page allows
    const fit = new ResizeObserver(() => root.style.setProperty('--slot', `${Math.max(30, Math.min(58, Math.floor((root.clientHeight - 190) / 13)))}px`));
    fit.observe(root);

    return {
      dispose() { fit.disconnect(); },
      async refresh() {
        const first = !all;
        all = await app.items();
        d = await app.ask('bag');
        if (first) {
          all.order = new Map(all.categories.map((c, n) => [c.id, n]));
          colours.list = all.colours;
          root.innerHTML = `<section class="pe-card pe-bag"><div class="pe-card-head"><h3>${esc(T('Your bag'))} <small class="pe-filled"></small></h3>${app.button(T('Bag tools'), 'tools', { icon: 'chevron-down' })}</div>
              <div class="pe-slots-box"><div class="pe-bag-main"></div><h4>${esc(T('Second bar'))}</h4><div class="pe-bag-bar"></div></div></section>
            <div class="pe-bag-side"><section class="pe-card pe-items-card" data-hint="${esc(T('Drop here to remove from the bag'))}"><div class="pe-find"></div><div class="pe-tiles pe-items"></div></section>
              <section class="pe-card pe-chosen"></section></div>`;
          el('.pe-bag').title = HELP.map(T).join('\n');
          find();
        }
        grid();
        items();
        await about();
      },
    };
  },
};
