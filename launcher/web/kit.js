// Small helpers every page uses: escaping, changing a page without rebuilding it, and the picker dialog.

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

/** Makes the children of `node` those of `html`, keeping what is the same: focus, scrolling, typed text and loaded pictures stay. */
export function morph(node, html) {
  const next = document.createElement('template');
  next.innerHTML = html;
  children(node, next.content);
}

const keyOf = (n) => (n.nodeType === 1 ? n.getAttribute('data-key') ?? n.id ?? '' : '');
const alike = (a, b) => a.nodeType === b.nodeType && a.nodeName === b.nodeName && keyOf(a) === keyOf(b);

function children(old, next) {
  let at = old.firstChild;
  for (const want of [...next.childNodes]) {
    let have = at;
    if (!have || !alike(have, want)) {
      const key = keyOf(want);
      have = null;
      if (key) for (let n = at; n; n = n.nextSibling) if (alike(n, want)) { have = n; break; }
    }
    if (!have) { old.insertBefore(want, at); continue; }
    if (have !== at) old.insertBefore(have, at);
    else at = at.nextSibling;
    same(have, want);
  }
  while (at) { const gone = at; at = at.nextSibling; gone.remove(); }
}

function same(have, want) {
  if (have.nodeType !== 1) { if (have.nodeValue !== want.nodeValue) have.nodeValue = want.nodeValue; return; }
  for (const { name } of [...have.attributes]) if (!want.hasAttribute(name)) have.removeAttribute(name);
  for (const { name, value } of [...want.attributes]) if (have.getAttribute(name) !== value) have.setAttribute(name, value);
  if (have.nodeName === 'INPUT') { if (have !== document.activeElement || have.type === 'range') have.value = want.getAttribute('value') ?? ''; return; }
  children(have, want);
  if (have.nodeName === 'SELECT') have.value = want.value;
}

/** Calls `acts[name](button, event)` for a click on something with data-act="name" inside `el`. */
export function clicks(el, acts) {
  el.addEventListener('click', (e) => {
    const b = e.target.closest('[data-act]');
    if (b && el.contains(b) && !b.disabled) acts[b.dataset.act]?.(b, e);
  });
}

/** Whether every word of `text` is in `find` (names in both languages, in small letters). */
export const matches = (find, text) => text.toLowerCase().split(/\s+/).every((w) => find.includes(w));

/** Which entries a click selects: alone, with Ctrl one more or less, with Shift all from the last one. Returns the new Set. */
export function selection(old, ids, id, last, { ctrlKey, metaKey, shiftKey }) {
  if (shiftKey && last != null && ids.includes(last)) {
    const [a, b] = [ids.indexOf(last), ids.indexOf(id)].sort((x, y) => x - y);
    return new Set([...(ctrlKey || metaKey ? old : []), ...ids.slice(a, b + 1)]);
  }
  if (ctrlKey || metaKey) { const s = new Set(old); if (!s.delete(id)) s.add(id); return s; }
  return new Set([id]);
}

/** A dialog in the launcher's look. `body` is HTML; resolves to the data-answer that was pressed, or null. */
export function dialog({ title, body, answers = [], wide = false, ready = null }) {
  const before = document.activeElement;
  return new Promise((done) => {
    const d = document.createElement('dialog');
    d.className = `dlg pe-dlg${wide ? ' wide' : ''}`;
    d.setAttribute('aria-label', title);
    d.innerHTML = `<div class="dlg-body"><h2>${esc(title)}</h2>${body}</div><div class="dlg-actions">${answers.map(([v, label, kind = '']) =>
      `<button class="btn ${kind}" type="button" data-any-click data-answer="${esc(v)}">${esc(label)}</button>`).join('')}</div>`;
    document.body.append(d);
    d.addEventListener('close', () => { const v = d.returnValue; d.remove(); if (before?.isConnected) before.focus({ preventScroll: true }); done(v || null); });
    d.addEventListener('click', (e) => { const a = e.target.closest('[data-answer]'); if (a) d.close(a.dataset.answer); else if (e.target === d) d.close(''); });
    d.showModal();
    ready?.(d);
  });
}

/** Lets the player choose one of `items` ({ id, name, find, picture }). `none`: the label of choosing nothing (id 0). */
export async function choose(app, { title, items, now = null, none = null }) {
  const all = [...(none ? [{ id: 0, name: none, find: '' }] : []), ...items];
  const list = (text) => all.filter((i) => !text || matches(i.find || i.name.toLowerCase(), text)).map((i) =>
    `<button class="pe-tile" type="button" data-any-click data-answer="${i.id}" aria-pressed="${i.id === now}">${app.picture(i.picture)}<span>${esc(i.name)}</span></button>`).join('');
  const search = items.length > 12;
  const v = await dialog({
    title, wide: true, answers: [['', app.t('Cancel'), 'quiet']],
    body: `${search ? app.ui.textField('pe-pick-q', '', app.T('Filter by name'), { search: true, label: app.T('Filter by name') }) : ''}<div class="pe-tiles pe-pick">${list('')}</div>`,
    ready(d) {
      d.querySelector('#pe-pick-q')?.addEventListener('input', (e) => morph(d.querySelector('.pe-pick'), list(e.target.value.trim())));
      (d.querySelector('#pe-pick-q') ?? d.querySelector('[aria-pressed="true"]') ?? d.querySelector('.pe-tile'))?.focus();
    },
  });
  return v == null ? null : +v;
}

/** Lines of what changed, as the backend splits them. */
export const changes = (lines, none) => (lines.length ? `<ul class="pe-changes">${lines.map((l) => (l.text != null ? `<li>${esc(l.text)}</li>`
  : `<li><b>${esc(l.head)}</b> <span>${esc(l.old)}</span> → <strong>${esc(l.new)}</strong></li>`)).join('')}</ul>` : `<p>${esc(none)}</p>`);
