import { clicks, esc, matches, morph, selection } from './kit.js';

export const page = {
  id: 'quests', name: 'Quests', icon: 'newspaper',
  texts: ['All areas', 'In progress', 'Done', 'Not started', 'All', 'Search titles, numbers or rewards (Surf, bed...)', 'Select a quest', 'Pick one from the list to see what it does.',
    'Completing it here gives', 'Left to the game', 'Nothing the editor can give: only the state changes.', 'Let me edit quests', 'Quests move on by themselves: edit only stuck ones', 'Keep a backup  ·  Not tested in game',
    'Also give what the quest gives', "Off: only the quest's state changes.", 'Complete quest', 'Mark in progress', 'Mark not started', 'No quests in this list.'],
  mount(root, app) {
    const { ui, T } = app;
    let d = null, area = '', state = 'open', text = '', chosen = new Set(), last = null, rewards = true;
    const FILTERS = [['open', 'In progress'], ['done', 'Done'], ['new', 'Not started'], ['all', 'All']];
    const inState = (q, s) => s === 'all' || (s === 'open' ? d.open.includes(q.state) : q.state === (s === 'done' ? d.done : d.new));
    const inArea = (q) => area === '' || q.area === +area;
    const found = (q) => !text || text.replace(/^#/, '') === String(q.id) || matches(q.find, text);
    const rows = () => d.quests.filter((q) => inArea(q) && inState(q, state) && found(q));
    const picked = () => d.quests.filter((q) => chosen.has(q.id));

    function list() {
      const shown = rows();
      let at = null;
      morph(root.querySelector('.pe-list'), shown.map((q) => {
        const head = area === '' && q.area !== at ? `<h4 data-key="a${q.area}">${esc(d.areas[q.area])}</h4>` : '';
        at = q.area;
        return `${head}<button type="button" class="pe-line tall" data-act="pick" data-any-click data-key="${q.id}" data-id="${q.id}" data-state="${q.state === d.done ? 2 : d.open.includes(q.state) ? 1 : 0}" aria-pressed="${chosen.has(q.id)}">
          <span>${esc(q.name)}<small>#${q.id}${state === 'all' ? ` · ${esc(d.states[q.state])}` : ''}${q.gives ? ` · ${esc(q.gives)}` : ''}</small></span><em>${esc(q.type)}</em></button>`;
      }).join('') || `<p>${esc(T('No quests in this list.'))}</p>`);
    }

    async function detail() {
      const p = picked(), box = root.querySelector('.pe-detail');
      if (!p.length) return morph(box, `<h3>${esc(T('Select a quest'))}</h3><p>${esc(T('Pick one from the list to see what it does.'))}</p>`);
      const x = await app.ask('quest', { ids: p.map((q) => q.id) });
      if (picked().map((q) => q.id).join() !== p.map((q) => q.id).join()) return;      // another one was chosen meanwhile
      morph(box, `<h3>${p.length === 1 ? esc(p[0].name) : `${p.length} · ${esc(T('Quests'))}`}</h3>
        ${p.length === 1 ? `<p>#${p[0].id} · ${esc(d.areas[p[0].area])} · <b>${esc(d.states[p[0].state])}</b></p>` : ''}
        ${x.note ? `<p>${esc(x.note)}</p>` : ''}${x.changed ? `<p class="pe-warn">${esc(x.changed)}</p>` : ''}
        ${x.all_done ? '' : `<h4>${esc(T('Completing it here gives'))}</h4>${rewards && x.gives.length ? `<ul class="pe-help plain">${x.gives.slice(0, 12).map((g) => `<li>${esc(g)}</li>`).join('')}${x.gives.length > 12 ? '<li>…</li>' : ''}</ul>` : `<p>${esc(T('Nothing the editor can give: only the state changes.'))}</p>`}
          ${x.left ? `<h4>${esc(T('Left to the game'))}</h4><p>${esc(x.left)}</p>` : ''}`}
        <div class="pe-row"><label for="pe-q-gate">${esc(T('Let me edit quests'))}<small>${esc(T('Quests move on by themselves: edit only stuck ones'))}</small><small>${esc(T('Keep a backup  ·  Not tested in game'))}</small></label>${app.toggle('pe-q-gate', app.unlocked, T('Let me edit quests'), 'gate')}</div>
        ${app.unlocked ? `<div class="pe-row"><label for="pe-q-give">${esc(T('Also give what the quest gives'))}<small>${esc(T("Off: only the quest's state changes."))}</small></label>${app.toggle('pe-q-give', rewards, T('Also give what the quest gives'), 'rewards')}</div>
        <div class="pe-stack">${app.button(T('Complete quest'), 'complete', { variant: 'primary', disabled: x.all_done })}
          ${app.button(T('Mark in progress'), 'start')}${app.button(T('Mark not started'), 'reset', { disabled: p.every((q) => q.state === d.new) })}</div>` : ''}`);
    }
    const ids = () => ({ ids: picked().map((q) => q.id) });
    clicks(root, {
      state(b) { state = b.dataset.value; api.refresh(); },
      pick(b, e) { chosen = selection(chosen, rows().map((q) => q.id), +b.dataset.id, last, e); if (!e.shiftKey) last = +b.dataset.id; list(); detail(); },
      gate() { app.unlocked = !app.unlocked; detail(); },
      rewards() { rewards = !rewards; detail(); },
      complete: () => app.edit('quest_done', { ...ids(), rewards }),
      start: () => app.edit('quest_start', ids()),
      reset: () => app.edit('quest_reset', ids()),
    });
    root.addEventListener('input', (e) => { if (e.target.id === 'pe-quest-q') { text = e.target.value.trim(); list(); } });
    root.addEventListener('change', (e) => { if (e.target.id === 'pe-quest-area') { area = e.target.value; api.refresh(); } });
    const api = {
      async refresh() {
        d = await app.ask('quests');
        const count = (s) => d.quests.filter((q) => inArea(q) && inState(q, s)).length;
        morph(root, `<div class="pe-split right"><section class="pe-card pe-browse"><div class="pe-find">${ui.textField('pe-quest-q', text, T('Search titles, numbers or rewards (Surf, bed...)'), { search: true, label: T('Search titles, numbers or rewards (Surf, bed...)') })}
              ${ui.select('pe-quest-area', [['', T('All areas')], ...d.areas.map((a, n) => [n, a])], area, { label: T('All areas') })}</div>
            <div class="seg pe-seg" role="group">${FILTERS.map(([k, s]) => `<button type="button" data-act="state" data-any-click data-key="${k}" data-value="${k}" aria-pressed="${k === state}">${esc(T(s))} <small>${count(k)}</small></button>`).join('')}</div>
            <div class="pe-list" data-key="list"></div></section>
          <section class="pe-card pe-detail" data-key="detail"></section></div>`);
        list();
        await detail();
      },
    };
    return api;
  },
};
