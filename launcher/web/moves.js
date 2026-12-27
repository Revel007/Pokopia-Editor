import { choose, clicks, esc, morph } from './kit.js';

export const page = {
  id: 'moves', name: 'Moves & Emotes', icon: 'gamepad-2',
  texts: ['Moves', 'Click: learn or unlearn  ·  Unlearning also removes its extras', 'Move extras', 'Food boosts and upgrades. Each one needs its move first.', 'Move wheel',
    'Drag a learned move onto a slot, or click a slot.', 'Emote wheel', '24 slots. Drag a learned emote onto a slot, or click a slot.', 'Emotes', 'Learn all', 'Empty slot',
    'Learn a move first', 'Learn an emote first', 'Changing moves against the story can confuse quests'],
  mount(root, app) {
    const { ui, T } = app;
    let d = null, dragged = null;
    const byId = (list, id) => list.find((x) => x.id === id);
    async function fill(kind, slot) {
      const isMove = kind === 'move', items = (isMove ? d.moves.filter((m) => m.wheel) : d.emotes).filter((x) => x.on);
      if (!items.length) return ui.toast(T(isMove ? 'Learn a move first' : 'Learn an emote first'));
      const now = (isMove ? d.wheel : d.emote_wheel)[slot];
      const id = await choose(app, { title: `${T(isMove ? 'Move wheel' : 'Emote wheel')} ${slot + 1}`, items, now, none: T('Empty slot') });
      if (id != null && id !== now) app.edit(isMove ? 'wheel' : 'emote_wheel', { slot, id });
    }
    clicks(root, {
      move: (b) => app.edit('move', { id: +b.dataset.id }),
      emote: (b) => app.edit('emote', { id: +b.dataset.id }),
      extra: (b) => app.edit('extra', { id: b.dataset.id, on: b.getAttribute('aria-checked') !== 'true' }),
      slot: (b) => fill(b.dataset.kind, +b.dataset.slot),
      all: () => app.edit('all_emotes'),
    });
    // a learned move or emote dragged onto its wheel
    root.addEventListener('dragstart', (e) => {
      const b = e.target.closest?.('[draggable="true"]');
      dragged = b ? { kind: b.dataset.act, id: +b.dataset.id } : null;
      e.dataTransfer?.setData('text/plain', b?.innerText.trim() ?? '');
    });
    const over = (e) => { const s = e.target.closest?.('[data-slot]'); return s && dragged?.kind === s.dataset.kind ? s : null; };
    root.addEventListener('dragover', (e) => { if (over(e)) e.preventDefault(); });
    root.addEventListener('drop', (e) => {
      const s = over(e);
      if (!s) return;
      e.preventDefault();
      app.edit(dragged.kind === 'move' ? 'wheel' : 'emote_wheel', { slot: +s.dataset.slot, id: dragged.id });
    });
    const slot = (kind, list, id, n) => { const x = byId(list, id); return `<button type="button" class="pe-slot" draggable="false" data-act="slot" data-any-click data-key="${n}" data-kind="${kind}" data-slot="${n}" style="--n:${n}" title="${esc(x?.name ?? T('Empty slot'))}" aria-label="${n + 1}: ${esc(x?.name ?? T('Empty slot'))}">${x ? app.picture(x.picture) : `<small>${n + 1}</small>`}</button>`; };
    return {
      async refresh() {
        d = await app.ask('moves');
        morph(root, `<div class="pe-two wide-left"><div class="pe-stack">
            <section class="pe-card"><h3>${esc(T('Moves'))}</h3><p>${esc(T('Click: learn or unlearn  ·  Unlearning also removes its extras'))}</p>
              <div class="pe-moves">${d.moves.map((m) => `<button type="button" class="pe-line tall" data-act="move" data-any-click data-key="${m.id}" data-id="${m.id}" draggable="${m.on && m.wheel}" aria-pressed="${m.on}">${app.picture(m.picture)}<span>${esc(m.name)}<small>${esc(m.note)}</small></span></button>`).join('')}</div>
              <ul class="pe-help"><li>${esc(T('Changing moves against the story can confuse quests'))}</li></ul></section>
            <section class="pe-card"><h3>${esc(T('Move extras'))}</h3><p>${esc(T('Food boosts and upgrades. Each one needs its move first.'))}</p>
              <div class="pe-switches">${d.extras.map((x) => `<div class="pe-row" data-key="${x.id}"><label for="pe-ex-${x.id}">${esc(x.name)}${x.why ? `<small>${esc(x.why)}</small>` : ''}</label>${app.toggle(`pe-ex-${x.id}`, x.on, x.name, 'extra', { 'data-id': x.id }, { disabled: !!x.why, reason: x.why })}</div>`).join('')}</div></section></div>
          <div class="pe-stack">
            <section class="pe-card"><h3>${esc(T('Move wheel'))}</h3><p>${esc(T('Drag a learned move onto a slot, or click a slot.'))}</p><div class="pe-wheel">${d.wheel.map((id, n) => slot('move', d.moves, id, n)).join('')}</div></section>
            <section class="pe-card"><h3>${esc(T('Emote wheel'))}</h3><p>${esc(T('24 slots. Drag a learned emote onto a slot, or click a slot.'))}</p><div class="pe-slots">${d.emote_wheel.map((id, n) => slot('emote', d.emotes, id, n)).join('')}</div></section></div></div>
          <section class="pe-card"><div class="pe-card-head"><h3>${esc(T('Emotes'))} <small>${esc(d.emotes_note)}</small></h3>${app.button(T('Learn all'), 'all', { variant: 'primary', disabled: d.emotes.every((x) => x.on) })}</div>
            <div class="pe-tiles">${d.emotes.map((x) => `<button type="button" class="pe-tile" data-act="emote" data-any-click data-key="${x.id}" data-id="${x.id}" draggable="${x.on}" aria-pressed="${x.on}">${app.picture(x.picture)}<span>${esc(x.name)}</span></button>`).join('')}</div></section>`);
      },
    };
  },
};
