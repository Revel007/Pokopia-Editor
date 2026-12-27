import { clicks, esc, matches, morph, selection } from './kit.js';

export const page = {
  id: 'collection', name: 'Collection', icon: 'trophy',
  texts: ['Unlock everything', 'Search this list', 'Missing only', 'Lock', 'Upgrades & features', 'Bag, PP, Jump, painting, PC  ·  Also switches on what each needs', 'Switch all on',
    'Life Coins', 'Set', 'Max', 'Complete every collection (upgrades and Life Coins are below)', 'Back to unknown, to see what the game does', 'Undo takes any change back',
    'Items: fills the item list, not your bag', 'Pokémon: fills the Pokédex; nobody moves in', 'Highlight Reel entries get no photo',
    'Story switches the game sets itself; not checked in game'],
  mount(root, app) {
    const { ui, T } = app;
    let kind = 'dex', d = null, text = '', missing = false, chosen = new Set(), last = null;

    const shown = () => d.entries.filter((e) => (!missing || e.state < 2) && (!text || matches(e.find, text)));
    const picked = () => d.entries.filter((e) => chosen.has(e.id));
    function list() {
      const all = d.kinds.find((k) => k.id === kind), p = picked(), rows = shown();
      morph(root.querySelector('.pe-list-head'), `<h3>${esc(d.title)} <small>${app.number(all.have)} / ${app.number(all.total)}</small></h3>
        ${app.button(d.all, 'all', { disabled: all.have >= all.total && !d.hidden })}`);
      morph(root.querySelector('.pe-list'), rows.map((e) => `<button type="button" class="pe-line" data-act="pick" data-any-click data-key="${e.id}" data-id="${e.id}" data-state="${e.state}" aria-pressed="${chosen.has(e.id)}">
        ${app.picture(e.picture, 'small')}<span>${d.numbered ? `<small>#${String(e.id).padStart(3, '0')}</small> ` : ''}${esc(e.name)}</span><em>${esc(d.states[e.state])}</em></button>`).join(''));
      morph(root.querySelector('.pe-list-foot'), `${d.lockable ? app.button(T('Lock'), 'lock', { disabled: !p.some((e) => e.state > 0), attrs: { title: T('Back to unknown, to see what the game does') } }) : ''}
        ${d.half ? app.button(d.half, 'half', { disabled: !p.some((e) => e.state < 1) }) : ''}
        ${app.button(d.some, 'some', { disabled: !(p.some((e) => e.state < 2) || (kind === 'habitat' && p.length && d.hidden)) })}`);
    }
    clicks(root, {
      kind(b) { kind = b.dataset.id; chosen = new Set(); last = null; root.querySelector('.pe-list').scrollTop = 0; api.refresh(); },
      pick(b, e) { chosen = selection(chosen, shown().map((x) => x.id), +b.dataset.id, last, e); if (!e.shiftKey) last = +b.dataset.id; list(); },
      all: () => app.edit('collect', { kind }),
      everything: () => app.edit('collect_everything'),
      some: () => app.edit('collect', { kind, ids: [...chosen] }),
      half: () => app.edit('collect', { kind, ids: [...chosen], half: true }),
      lock: () => app.edit('lock', { kind, ids: [...chosen] }),
      missing(b) { missing = !missing; b.setAttribute('aria-pressed', String(missing)); list(); },
      upgrade: (b) => app.edit('upgrade', { id: b.dataset.id, on: b.getAttribute('aria-checked') !== 'true' }),
      upgrades: () => app.edit('all_upgrades'),
      coins: () => app.edit('coins', { coins: +root.querySelector('#pe-coins').value }),
      coinsmax: () => app.edit('coins', { coins: d.coins_max }),
    });
    root.addEventListener('dblclick', (e) => { const b = e.target.closest('.pe-line'); if (b) app.edit('collect', { kind, ids: [+b.dataset.id] }); });
    root.addEventListener('input', (e) => { if (e.target.id === 'pe-coll-q') { text = e.target.value.trim(); list(); } });

    const api = {
      async refresh() {
        d = await app.ask('collection', { kind });
        const left = d.kinds.some((k) => k.have < k.total);
        morph(root, `<div class="pe-split"><section class="pe-card pe-kinds">${d.kinds.map((k) => `<button type="button" data-act="kind" data-any-click data-key="${k.id}" data-id="${k.id}" aria-pressed="${k.id === kind}">
              <span>${esc(k.name)}</span><small>${app.number(k.have)} / ${app.number(k.total)}</small><i class="pe-part" style="--part:${((100 * k.have) / Math.max(1, k.total)).toFixed(1)}%"></i></button>`).join('')}
            ${app.button(T('Unlock everything'), 'everything', { disabled: !left, attrs: { title: T('Complete every collection (upgrades and Life Coins are below)') } })}</section>
          <section class="pe-card pe-browse"><div class="pe-list-head"></div>
            <div class="pe-find">${ui.textField('pe-coll-q', text, T('Search this list'), { search: true, label: T('Search this list') })}
              <button type="button" class="btn pe-chip" data-act="missing" data-any-click aria-pressed="${missing}">${esc(T('Missing only'))}</button></div>
            <div class="pe-list" data-key="list"></div><div class="pe-list-foot acts"></div></section></div>
          <section class="pe-card"><div class="pe-card-head"><h3>${esc(T('Life Coins'))}</h3><input class="field pe-number" id="pe-coins" type="number" min="0" max="${d.coins_max}" step="1000" value="${d.coins}" aria-label="${esc(T('Life Coins'))}">
            ${app.button(T('Set'), 'coins')}${app.button(T('Max'), 'coinsmax')}</div></section>
          <section class="pe-card"><div class="pe-card-head"><h3>${esc(T('Upgrades & features'))}</h3>${app.button(T('Switch all on'), 'upgrades', { disabled: d.upgrades.every((u) => u.on) })}</div>
            <p>${esc(T('Bag, PP, Jump, painting, PC  ·  Also switches on what each needs'))}</p>
            <div class="pe-switches">${d.upgrades.map((u) => `<div class="pe-row" data-key="${u.id}"><label for="pe-up-${u.id}">${esc(u.name)}</label>${app.toggle(`pe-up-${u.id}`, u.on, u.name, 'upgrade', { 'data-id': u.id })}</div>`).join('')}</div>
            <ul class="pe-help">${['Story switches the game sets itself; not checked in game', 'Items: fills the item list, not your bag', 'Pokémon: fills the Pokédex; nobody moves in',
              'Highlight Reel entries get no photo', 'Undo takes any change back'].map((s) => `<li>${esc(T(s))}</li>`).join('')}</ul></section>`);
        list();
      },
    };
    return api;
  },
};
