import { changes, clicks, dialog, esc, morph } from './kit.js';

const QUICK = [['friends', 'max_friends', null], ['emotes', 'all_emotes', 'Learn every emote'], ['wardrobe', 'clothes', 'Unlock all outfits & hairstyles'],
  ['stacks', 'fill_stacks', 'Fill every bag stack to 99']];

export const page = {
  id: 'overview', name: 'Overview', icon: 'house',
  texts: [...QUICK.map((q) => q[2]).filter(Boolean), 'Rename', 'Player', 'Up to 24 UTF-8 bytes. Every copy of the name is updated.', 'Quick actions',
    'One click each, and each one can be undone.', 'Pending changes', 'Nothing changed yet', 'Edits you make on any page show up here, and stay undoable until you save.',
    'Review all changes', 'Differences', "Game's previous save", 'No differences in the fields this editor understands.', 'Close', 'Nothing has been changed.',
    'Reload from disk', 'Last saved', 'Save folder'],
  mount(root, app) {
    const { ui, T } = app;
    let d = null;
    clicks(root, {
      open: (b) => app.open(b.dataset.page),
      quick: (b) => app.edit(b.dataset.do),
      async rename() {
        const name = await ui.askText({ title: T('Rename'), body: T('Up to 24 UTF-8 bytes. Every copy of the name is updated.'), value: d.name, ok: T('Rename'), required: true });
        if (name && name !== d.name) app.edit('rename', { name });
      },
      async review() {
        const { lines } = await app.ask('review');
        dialog({ title: T('Pending changes'), wide: true, body: changes(lines, T('Nothing has been changed.')), answers: [['', T('Close')]] });
      },
      async compare() {
        const { lines } = await app.ask('compare');
        dialog({ title: T("Game's previous save"), wide: true, body: changes(lines, T('No differences in the fields this editor understands.')), answers: [['', T('Close')]] });
      },
    });
    const tile = (x) => `<${x.page ? `button type="button" data-act="open" data-any-click data-page="${x.page}"` : 'div'} class="pe-stat"><span>${esc(x.name)}</span><b>${esc(x.value)}</b>
      <small>${esc(x.note)}</small>${x.part == null ? '' : `<i class="pe-part" style="--part:${(x.part * 100).toFixed(1)}%"></i>`}</${x.page ? 'button' : 'div'}>`;
    return {
      async refresh() {
        d = await app.ask('overview');
        const edits = d.history.length;
        morph(root, `<header class="pe-hero">${app.picture(d.face, 'round big')}<div><h2>${esc(d.name || T('Player'))}</h2><p>${esc(T('Last saved'))} ${esc(app.date(d.saved, true))} · Pokopia ${esc(d.version)}</p></div>
            ${app.button(T('Rename'), 'rename', { icon: 'pencil' })}</header>
          <div class="pe-stats">${d.tiles.map(tile).join('')}</div>
          <div class="pe-two">
            <section class="pe-card"><h3>${esc(T('Quick actions'))}</h3><p>${esc(T('One click each, and each one can be undone.'))}</p>
              <div class="pe-stack">${QUICK.map(([k, what, s]) => app.button(s ? T(s) : d.friends_text, 'quick', { disabled: !d.quick[k], attrs: { 'data-do': what, 'data-key': k } })).join('')}</div></section>
            <section class="pe-card"><h3>${esc(T('Pending changes'))}</h3>
              ${edits ? `<ol class="pe-history-list">${d.history.map((h) => `<li>${esc(h)}</li>`).join('')}</ol>` : `<p>${esc(T('Edits you make on any page show up here, and stay undoable until you save.'))}</p>`}
              <div class="acts">${app.button(T('Review all changes'), 'review', { disabled: !edits })}${d.previous ? app.button(T("Game's previous save"), 'compare') : ''}</div></section>
          </div>`);
      },
    };
  },
};
