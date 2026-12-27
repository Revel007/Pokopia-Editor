import { clicks, esc, morph } from './kit.js';

export const page = {
  id: 'photos', name: 'Photos', icon: 'image',
  texts: ['Reading the photo album…', 'The album is empty.', 'Export this photo…', 'Export all…', 'Previous (←)', 'Next (→)', 'Folder to export photos into',
    'Exports are the original 1920 × 1080 JPEG files, not re-compressed.'],
  mount(root, app) {
    const { ui, T } = app;
    let small = null, at = 0;
    async function show(n) {
      at = Math.max(0, Math.min(small.length - 1, n));
      const mine = at;
      root.querySelectorAll('.pe-film button').forEach((b, i) => b.setAttribute('aria-pressed', String(i === at)));
      root.querySelector('.pe-film').children[at]?.scrollIntoView({ block: 'nearest' });
      root.querySelector('.pe-photo-n').textContent = `${at + 1} / ${small.length}`;
      root.querySelector('[data-act="prev"]').disabled = at === 0;
      root.querySelector('[data-act="next"]').disabled = at === small.length - 1;
      const { photo } = await app.ask('photo', { n: at });
      if (mine === at) root.querySelector('.pe-photo').src = photo;
    }
    async function save(n) {
      const folder = await app.pickFolder(T('Folder to export photos into'));
      if (!folder) return;
      try { ui.toast((await app.ask('export_photos', { folder, n })).said, 'ok'); } catch (e) { ui.toast(e.message, 'error'); }
    }
    clicks(root, { photo: (b) => show(+b.dataset.n), prev: () => show(at - 1), next: () => show(at + 1), one: () => save(at), all: () => save(null) });
    root.addEventListener('keydown', (e) => {
      const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!step || !small?.length) return;
      e.preventDefault();
      e.stopPropagation();
      show(at + step);
    });
    return {
      async refresh() {
        if (small) return;
        morph(root, `<p class="pe-empty">${esc(T('Reading the photo album…'))}</p>`);
        small = (await app.ask('photos')).photos;
        if (!small.length) return morph(root, `<p class="pe-empty">${esc(T('The album is empty.'))}</p>`);
        morph(root, `<div class="pe-split"><section class="pe-film">${small.map((s, n) => `<button type="button" data-act="photo" data-any-click data-n="${n}" aria-label="${n + 1}"><img src="${s}" alt=""></button>`).join('')}</section>
          <section class="pe-card pe-viewer"><div class="pe-card-head"><h3 class="pe-photo-n"></h3>${ui.iconButton('chevron-left', T('Previous (←)'), { attrs: { 'data-act': 'prev', 'data-any-click': true } })}
            ${ui.iconButton('chevron-right', T('Next (→)'), { attrs: { 'data-act': 'next', 'data-any-click': true } })}${app.button(T('Export this photo…'), 'one', { icon: 'download' })}${app.button(T('Export all…'), 'all')}</div>
            <img class="pe-photo" alt=""><p>${esc(T('Exports are the original 1920 × 1080 JPEG files, not re-compressed.'))}</p></section></div>`);
        await show(0);
      },
    };
  },
};
