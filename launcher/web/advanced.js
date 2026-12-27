import { clicks, esc, matches, morph } from './kit.js';

export const page = {
  id: 'advanced', name: 'Advanced', icon: 'settings',
  texts: ['Handle with care', 'Not verified in game: raw flags, thank points, gift level', 'Keep a backup before changing them', 'I understand, let me edit them', 'Function flags',
    'Story and feature switches  ·  Click a row to switch it', 'Search by number or description', 'Resident values', 'Thank points', 'Gift level', 'Apply',
    'These flags are never read or set anywhere in the game.'],
  mount(root, app) {
    const { ui, T } = app;
    let d = null, text = '', mode = 'known', unused = false, who = null;
    const rows = () => d.flags.filter((f) => (f.unused ? unused : mode === 'all' || (mode === 'on' ? f.on : f.name)) && (!text || text === String(f.id) || matches(f.find, text)));
    function list() {
      let at = null;
      morph(root.querySelector('.pe-list'), rows().map((f) => {
        const head = f.group !== at ? `<h4 data-key="g${esc(f.group)}">${esc(f.group)}</h4>` : '';
        at = f.group;
        return `${head}<div class="pe-row" data-key="${f.id}"><label for="pe-flag-${f.id}"><small>${f.id}</small> ${esc(f.name)}${f.source ? ` <em>${esc(f.source)}</em>` : ''}</label>${app.toggle(`pe-flag-${f.id}`, f.on, `${f.id} ${f.name}`, 'flag', { 'data-id': f.id }, { disabled: !app.unlocked })}</div>`;
      }).join(''));
    }
    clicks(root, {
      gate() { app.unlocked = !app.unlocked; api.refresh(); },
      mode(b) { mode = b.dataset.value; api.refresh(); },
      unused() { unused = !unused; api.refresh(); },
      flag: (b) => app.edit('flag', { id: +b.dataset.id, on: b.getAttribute('aria-checked') !== 'true' }),
      apply: () => app.edit('resident_values', { id: who, thanks: +root.querySelector('#pe-thanks').value, gift: +root.querySelector('#pe-gift').value }),
    });
    root.addEventListener('input', (e) => { if (e.target.id === 'pe-flag-q') { text = e.target.value.trim(); list(); } });
    root.addEventListener('change', (e) => { if (e.target.id === 'pe-adv-who') { who = +e.target.value; api.refresh(); } });
    const api = {
      async refresh() {
        d = await app.ask('advanced');
        const people = app.sort(d.residents), r = people.find((x) => x.id === who) ?? people[0];
        who = r?.id ?? null;
        morph(root, `<section class="pe-card"><h3 class="pe-warn">${esc(T('Handle with care'))}</h3><p>${esc(T('Not verified in game: raw flags, thank points, gift level'))}. ${esc(T('Keep a backup before changing them'))}.</p>
            <div class="pe-row"><label for="pe-gate">${esc(T('I understand, let me edit them'))}</label>${app.toggle('pe-gate', app.unlocked, T('I understand, let me edit them'), 'gate')}</div></section>
          <section class="pe-card pe-browse"><h3>${esc(T('Function flags'))}</h3><p>${esc(T('Story and feature switches  ·  Click a row to switch it'))}</p>
            <div class="pe-find">${ui.textField('pe-flag-q', text, T('Search by number or description'), { search: true, label: T('Search by number or description') })}
              <button type="button" class="btn pe-chip" data-act="unused" data-any-click aria-pressed="${unused}" title="${esc(T('These flags are never read or set anywhere in the game.'))}">${esc(d.unused)}</button></div>
            <div class="seg pe-seg" role="group">${Object.entries(d.filters).map(([k, s]) => `<button type="button" data-act="mode" data-any-click data-key="${k}" data-value="${k}" aria-pressed="${k === mode}">${esc(s)}</button>`).join('')}</div>
            <div class="pe-list" data-key="list"></div></section>
          ${r ? `<section class="pe-card"><h3>${esc(T('Resident values'))}</h3><div class="pe-find">${ui.select('pe-adv-who', people.map((x) => [x.id, x.name]), who, { label: T('Resident values') })}
            <label for="pe-thanks">${esc(T('Thank points'))}</label><input class="field pe-number" id="pe-thanks" type="number" min="0" max="65535" value="${r.thanks}" ${app.unlocked ? '' : 'disabled'}>
            <label for="pe-gift">${esc(T('Gift level'))}</label><input class="field pe-number" id="pe-gift" type="number" min="0" max="255" value="${r.gift}" ${app.unlocked ? '' : 'disabled'}>
            ${app.button(T('Apply'), 'apply', { disabled: !app.unlocked })}</div></section>` : ''}`);
        list();
      },
    };
    return api;
  },
};
