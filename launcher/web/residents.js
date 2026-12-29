import { choose, clicks, dialog, esc, matches, morph, selection } from './kit.js';

const SORT = { name: 'Pokémon', friendship: 'Friendship', home: 'Home', met: 'First met', thanks: 'Thank points', gift: 'Gift level' };

/** Lets the player choose an empty habitat on any island; resolves to { area, habitat } or null. */
async function chooseHome(app, id) {
  const { T, ui } = app, { title, areas, area, none } = await app.ask('homes', { id });
  let at = areas.find((a) => a.id === area) ?? areas[0], text = '';
  const inside = () => `<div class="pe-find">${areas.length ? ui.select('pe-home-area', areas.map((a) => [a.id, a.name]), at.id, { label: T('Home') }) : ''}
      ${areas.length ? ui.textField('pe-home-q', text, T('Filter by name'), { search: true, label: T('Filter by name') }) : ''}</div>
    <ul class="pe-notes">${(at?.notes ?? none).map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
    <div class="pe-homes">${app.sort((at?.habitats ?? []).filter((h) => !text || matches(h.find, text))).map((h) =>
      `<button type="button" class="pe-line" data-any-click data-key="${at.id}:${h.id}" data-answer="${at.id}:${h.id}"><span>${esc(h.name)}${h.own ? ` <em>${esc(T('Their home'))}</em>` : ''}</span><small>X ${h.at[0]}  Y ${h.at[1]}  Z ${h.at[2]}</small></button>`).join('')}</div>`;
  const v = await dialog({
    title, wide: true, answers: [['', app.t('Cancel'), 'quiet']], body: `<div class="pe-home">${inside()}</div>`,
    ready(d) {
      const box = d.querySelector('.pe-home');
      d.addEventListener('input', (e) => { if (e.target.id === 'pe-home-q') { text = e.target.value.trim(); morph(box, inside()); } });
      d.addEventListener('change', (e) => { if (e.target.id === 'pe-home-area') { at = areas.find((a) => a.id === +e.target.value); morph(box, inside()); } });
      (d.querySelector('#pe-home-area') ?? d.querySelector('[data-answer]'))?.focus();
    },
  });
  const [a, habitat] = (v ?? '').split(':').map(Number);
  return v ? { area: a, habitat } : null;
}

export const page = {
  id: 'residents', name: 'Residents', icon: 'users',
  texts: ['Filter by name', 'All islands', 'No home yet', 'Max friendship for everyone', 'Select a resident', 'Ctrl- or Shift-click to change several at once', 'Name conversation finished',
    'The talk where you name the island together', 'Accessories', 'Take all off', 'Free: nothing leaves or enters your bag', 'Nothing', 'Max', 'From the start', 'Play time then', 'Position',
    'A gift is waiting', 'Choose a home…', 'Missing from the game', 'Not on any island in the game: choose a home to bring them back', 'Lives in a house: move them in the game', 'Their home', 'Changes apply as you make them; Undo takes them back.', 'Friendship and the conversation flag apply to all of them', ...Object.values(SORT)],
  mount(root, app) {
    const { ui, T } = app;
    let d = null, text = '', area = '', by = 'name', back = false, chosen = new Set(), last = null, one = null;

    function rows() {
      const list = d.residents.filter((r) => (!text || matches(r.find, text)) && (area === '' || (area === '-2' ? r.missing : r.area === +area)));
      const sorted = by === 'name' || by === 'home' ? app.sort(list, (r) => (by === 'home' ? (r.missing ? '' : r.home || '\uffff') : r.name)) : [...list].sort((a, b) => (a[by] > b[by]) - (a[by] < b[by]));
      return back ? sorted.reverse() : sorted;
    }
    const where = (r) => (r.missing ? T('Missing from the game') : r.home || T('No home yet'));
    const picked = () => d.residents.filter((r) => chosen.has(r.id));

    function list() {
      const shown = rows();
      morph(root.querySelector('.pe-list'), shown.map((r) => `<button type="button" class="pe-line person" data-act="pick" data-any-click data-key="${r.id}" data-id="${r.id}" aria-pressed="${chosen.has(r.id)}">
        ${app.picture(r.picture, 'round')}<span>${esc(r.name)}${r.tag ? ` <em>${esc(r.tag)}</em>` : ''}<small${r.missing ? ' class="pe-warn"' : ''}>${esc(where(r))}</small></span>
        <b title="${esc(T('Friendship'))}">${r.friendship}<i class="pe-part" style="--part:${Math.min(100, (100 * r.friendship) / d.max).toFixed(1)}%"></i></b></button>`).join(''));
      root.querySelector('.pe-count').textContent = shown.length;
    }

    async function detail() {
      const p = picked(), box = root.querySelector('.pe-detail');
      one = p.length === 1 ? await app.ask('resident', { id: p[0].id }) : null;
      const talked = one ? one.talked : false;
      if (!p.length) return morph(box, `<h3>${esc(T('Select a resident'))}</h3><p>${esc(T('Ctrl- or Shift-click to change several at once'))}</p>`);
      const r = p[0], facts = [['Thank points', r.thanks], ['Gift level', r.waiting ? `${r.gift} · ${T('A gift is waiting')}` : r.gift], ['First met', r.met ? app.date(r.met, true) : T('From the start')],
        ['Play time then', one?.met_playtime || '-'], ['Position', one?.place ? `X ${one.place[0]}  Y ${one.place[1]}  Z ${one.place[2]}` : '-']];
      morph(box, `<div class="pe-who">${app.picture(r.picture, 'round big')}<h3>${p.length === 1 ? esc(r.name) : p.length}</h3></div>
        ${p.length > 1 ? `<p>${esc(T('Friendship and the conversation flag apply to all of them'))}</p>` : ''}
        <div class="pe-row"><label for="pe-friend">${esc(T('Friendship'))}</label>${app.button(T('Max'), 'max', { disabled: p.every((x) => x.friendship >= d.max) })}</div>
        ${ui.slider('pe-friend', 0, d.max, Math.min(r.friendship, d.max), { label: T('Friendship') })}
        <div class="pe-row"><label for="pe-talk">${esc(T('Name conversation finished'))}<small>${esc(T('The talk where you name the island together'))}</small></label>${app.toggle('pe-talk', talked, T('Name conversation finished'), 'talk')}</div>
        ${one ? `<div class="pe-row"><label>${esc(T('Home'))}<small${r.missing ? ' class="pe-warn"' : ''}>${esc(where(r))}</small></label>${app.button(T('Choose a home…'), 'home', { disabled: one.house })}</div>
          ${r.missing || one.house ? `<p>${esc(T(one.house ? 'Lives in a house: move them in the game' : 'Not on any island in the game: choose a home to bring them back'))}</p>` : ''}` : ''}
        ${one?.slots.length ? `<div class="pe-card-head"><h4>${esc(T('Accessories'))}</h4>${app.button(T('Take all off'), 'undress', { disabled: !one.slots.some((s) => s.worn) })}</div>
          <div class="pe-tiles small">${one.slots.map((s) => `<button type="button" class="pe-tile" data-act="wear" data-any-click data-key="${s.slot}" data-slot="${s.slot}" aria-pressed="${!!s.worn}" title="${esc(s.name || T('Nothing'))}">${app.picture(s.picture)}<span>${esc(s.part)}</span></button>`).join('')}</div>
          <p>${esc(T('Free: nothing leaves or enters your bag'))}</p>` : ''}
        ${one ? `<dl class="pe-facts">${facts.map(([k, v]) => `<dt>${esc(T(k))}</dt><dd>${esc(v)}</dd>`).join('')}</dl>` : ''}`);
    }
    const ids = () => [...chosen];
    clicks(root, {
      pick(b, e) { chosen = selection(chosen, rows().map((r) => r.id), +b.dataset.id, last, e); if (!e.shiftKey) last = +b.dataset.id; list(); detail(); },
      everyone: () => app.edit('max_friends'),
      max: () => app.edit('friendship', { ids: ids(), value: d.max }),
      talk: (b) => app.edit('talked', { ids: ids(), on: b.getAttribute('aria-checked') !== 'true' }),
      async home() {
        const id = one.id, to = await chooseHome(app, id);
        if (to) app.edit('home', { id, ...to });
      },
      undress: () => app.edit('undress', { id: one.id }),
      async wear(b) {
        const slot = +b.dataset.slot, id = one.id, s = one.slots.find((x) => x.slot === slot);
        const { choices } = await app.ask('accessories', { id, slot });
        const wear = await choose(app, { title: `${picked()[0].name}  ·  ${s.part}`, items: choices, now: s.worn, none: T('Nothing') });
        if (wear != null && wear !== s.worn) app.edit('wear', { id, slot, wear });
      },
      turn(b) { back = !back; b.setAttribute('aria-pressed', String(back)); list(); },
    });
    root.addEventListener('input', (e) => { if (e.target.id === 'pe-res-q') { text = e.target.value.trim(); list(); } });
    root.addEventListener('change', (e) => {
      if (e.target.id === 'pe-res-area') { area = e.target.value; list(); }
      else if (e.target.id === 'pe-res-sort') { by = e.target.value; back = !['name', 'home'].includes(by); root.querySelector('[data-act="turn"]').setAttribute('aria-pressed', String(back)); list(); }
      else if (e.target.id === 'pe-friend') app.edit('friendship', { ids: ids(), value: +e.target.value });
    });
    return {
      async refresh() {
        d = await app.ask('residents');
        morph(root, `<div class="pe-split right"><section class="pe-card pe-browse"><div class="pe-find">${ui.textField('pe-res-q', text, T('Filter by name'), { search: true, label: T('Filter by name') })}
            ${ui.select('pe-res-area', [['', T('All islands')], ...d.areas.map((a) => [a.id, a.name]), ['-1', T('No home yet')], ['-2', T('Missing from the game')]], area, { label: T('All islands') })}
            ${ui.select('pe-res-sort', Object.entries(SORT).map(([k, s]) => [k, T(s)]), by, { label: T('Pokémon') })}
            ${ui.iconButton('arrow-down', '↑↓', { attrs: { 'data-act': 'turn', 'data-any-click': true, 'aria-pressed': String(back) } })}</div>
            <div class="pe-list" data-key="list"></div>
            <div class="pe-list-foot acts"><span class="pe-count"></span>${app.button(T('Max friendship for everyone'), 'everyone', { disabled: d.residents.every((r) => r.friendship >= d.max) })}</div></section>
          <section class="pe-card pe-detail" data-key="detail"></section></div>`);
        list();
        await detail();
      },
    };
  },
};
