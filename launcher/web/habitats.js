import { mark } from './icons.js';
import { clicks, dialog, esc, matches, morph } from './kit.js';

export const page = {
  id: 'habitats', name: 'Habitat Guide', icon: 'habitat',
  texts: ['Pokémon', 'Search Pokémon', 'Habitats', 'No known habitat', "The game's data lists no habitat for this Pokémon.", 'No match',
    'Materials', 'Build this habitat', 'Close', 'No Pokémon listed for this habitat',
    'This habitat has no material list in the game data', 'Go to the Island Map with this habitat ready to place',
    'View details and build it on the Island Map'],
  mount(root, app) {
    const { ui, T } = app;
    let d = null, text = '', chosen = null;
    const rows = () => d.pokemon.filter((p) => !text || matches(p.find, text));
    const picked = () => d.pokemon.find((p) => p.id === chosen) ?? null;

    function list(keep = false) {
      const shown = rows(), box = root.querySelector('.pe-list'), y = box.scrollTop;
      if (!shown.some((p) => p.id === chosen)) chosen = shown[0]?.id ?? null;
      morph(box, shown.map((p) => `<button type="button" class="pe-line person" data-act="pick" data-any-click data-key="${p.id}" data-id="${p.id}" aria-pressed="${p.id === chosen}">
        ${app.picture(p.picture, 'round')}<span>#${String(p.id).padStart(3, '0')} ${esc(p.name)}<small>${esc(p.count)}</small></span></button>`).join('')
        || `<p class="pe-empty">${esc(T('No match'))}</p>`);
      if (keep) box.scrollTop = y;
      detail();
    }

    function detail() {
      const p = picked(), box = root.querySelector('.pe-guide-detail');
      if (!p) return morph(box, `<p class="pe-empty">${esc(T('No match'))}</p>`);
      morph(box, `<div class="pe-hab-head">${app.picture(p.picture, 'round big')}
          <div><small>${esc(p.number)}</small><h2>${esc(p.name)}</h2><p>${esc(p.count)}</p></div></div>
        <div class="pe-card-head"><h3>${esc(T('Habitats'))}</h3></div>
        ${p.habitats.length ? `<div class="pe-hab-list">${p.habitats.map((h) => `<button type="button" class="pe-hab" data-act="hab" data-any-click data-key="${h.id}" data-id="${h.id}" title="${esc(T('View details and build it on the Island Map'))}">
            <span class="pe-hab-mark" aria-hidden="true">${mark('habitat')}</span>
            <span class="pe-hab-name"><small>${esc(h.number)}</small> ${esc(h.name)}</span>
            <span class="pe-hab-go" aria-hidden="true">›</span></button>`).join('')}</div>`
          : `<div class="pe-hab-none"><h4>${esc(T('No known habitat'))}</h4><p>${esc(T("The game's data lists no habitat for this Pokémon."))}</p></div>`}`);
    }

    async function openHabitat(id) {
      const p = picked(), h = p?.habitats.find((x) => x.id === id);
      if (!h) return;
      const mons = h.pokemon.length
        ? `<div class="pe-tiles">${h.pokemon.map((m) => `<div class="pe-tile">${app.picture(m.picture, 'round')}<span>${esc(m.number)} ${esc(m.name)}</span></div>`).join('')}</div>`
        : `<p class="pe-empty">${esc(T('No Pokémon listed for this habitat'))}</p>`;
      const mats = h.needs.length || h.notes.length
        ? `<ul class="pe-hab-mats">${[...h.needs, ...h.notes].map((n) => `<li>${esc(n)}</li>`).join('')}</ul>`
        : `<p class="pe-empty">${esc(T('This habitat has no material list in the game data'))}</p>`;
      const answer = await dialog({
        title: `${h.number} ${h.name}`, wide: true,
        body: `<h4>${esc(T('Pokémon'))}</h4>${mons}<h4>${esc(T('Materials'))}</h4>${mats}`,
        answers: [['', T('Close'), 'quiet'], ...(h.recipe ? [['build', T('Build this habitat'), 'primary']] : [])],
      });
      if (answer === 'build') app.open('map', { habitat: h.recipe });
    }

    clicks(root, { pick(b) { chosen = +b.dataset.id; list(true); }, hab(b) { openHabitat(+b.dataset.id); } });
    root.addEventListener('input', (e) => {
      if (e.target.id === 'pe-guide-q') { text = e.target.value.trim(); list(); }
    });

    return {
      async refresh() {
        d = await app.ask('habitats');
        text = '';
        chosen = null;
        morph(root, `<div class="pe-split pe-guide">
          <section class="pe-card pe-browse"><div class="pe-list-head"><h3>${esc(T('Pokémon'))} <small>${app.number(d.pokemon.length)}</small></h3></div>
            <div class="pe-find">${ui.textField('pe-guide-q', text, T('Search Pokémon'), { search: true, label: T('Search Pokémon') })}</div>
            <div class="pe-list" data-key="list"></div></section>
          <section class="pe-card pe-guide-detail" data-key="detail"></section></div>`);
        list();
      },
    };
  },
};
