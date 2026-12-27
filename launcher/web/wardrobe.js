import { clicks, esc, morph } from './kit.js';

export const page = {
  id: 'wardrobe', name: 'Wardrobe', icon: 'palette',
  texts: ['Unlock all', 'Everything', 'Click: unlock  ·  Click a highlighted one: remove', 'Change clothes in the game before removing what you wear',
    'Unlock all: tested in game, no side effects'],
  mount(root, app) {
    const { T } = app;
    clicks(root, {
      one: (b) => app.edit('clothes', { id: +b.dataset.id }),
      group: (b) => app.edit('clothes', { group: b.dataset.group }),
      all: () => app.edit('clothes'),
    });
    const tile = (e, n) => `<button type="button" class="pe-tile" data-act="one" data-any-click data-key="${n}" ${e.fixed ? 'disabled' : `data-id="${e.id}"`} aria-pressed="${e.on}">
      ${app.picture(e.picture)}<span>${esc(e.name)}</span>${e.tag ? `<em>${esc(e.tag)}</em>` : ''}</button>`;
    return {
      async refresh() {
        const d = await app.ask('wardrobe');
        morph(root, `<section class="pe-card"><div class="pe-card-head"><h3>${esc(T('Everything'))} <small>${esc(d.note)}</small></h3>${app.button(T('Unlock all'), 'all', { variant: 'primary', disabled: d.have >= d.total })}</div>
            <ul class="pe-help plain">${['Click: unlock  ·  Click a highlighted one: remove', 'Change clothes in the game before removing what you wear', 'Unlock all: tested in game, no side effects'].map((s) => `<li>${esc(T(s))}</li>`).join('')}</ul></section>
          ${d.groups.map((g) => `<section class="pe-card" data-key="${g.key}"><div class="pe-card-head"><h3>${esc(g.title)} <small>${esc(g.note)}</small></h3>${app.button(g.all, 'group', { disabled: g.have >= g.total, attrs: { 'data-group': g.key } })}</div>
            <div class="pe-tiles">${g.entries.map(tile).join('')}</div></section>`).join('')}`);
      },
    };
  },
};
