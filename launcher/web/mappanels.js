// The panels beside the island map: one for each tool. They show what the backend's `panel` says (launcher/backend/tools.py) and
// send back what is pressed; nothing here knows how an edit is made.
import { Colours, TEXTS as COLOUR_TEXTS } from './colours.js';
import { mark } from './icons.js';
import { askText, choose, clicks, dialog, esc, matches, morph } from './kit.js';

export const TOOLS = [['select', 'Select and move', 'V'], ['place', 'Items', 'P'], ['paint', 'Blocks', 'B'], ['habitat', 'Make a habitat', 'T'], ['height', 'Ground height', 'H'],
  ['stamp', 'Blueprints', ''], ['pick', 'Pick', 'I']];
const SHAPES = [['square', 'Brush', 'brush'], ['box', 'Box', 'box'], ['fill', 'Fill', 'fill']];
const OPS = [['put', 'Build', 'paint'], ['erase', 'Remove', 'erase'], ['paint', 'Paint', 'brush']];
const HEIGHTS = [['raise', 'Raise'], ['lower', 'Lower'], ['flatten', 'Flatten']];
const ACTIONS = [['copy', 'Copy'], ['dup', 'Duplicate'], ['rotate', 'Rotate'], ['up', 'Up'], ['down', 'Down'], ['ground', 'To ground'], ['delete', 'Delete']];
const AXES = ['X', 'Y', 'Z'];

export const TEXTS = [...TOOLS, ...SHAPES, ...OPS, ...HEIGHTS, ...ACTIONS].map((t) => t[1]).concat(COLOUR_TEXTS, ['Save blueprint…', 'Colour', 'All heights', 'Only whole items', 'Also copy walls, floors and paths',
  'Residents here', 'Search', 'All categories', 'Quest-only items', 'Pick an item', 'Repaint only', 'Same height only', 'Brush size', 'Search blocks', 'Natural ground', 'Flatten to height', 'Search habitats',
  'You already have this habitat on this island.', 'No match', 'Import…', 'Rename…', 'Delete', 'Clean up…', 'Higher', 'Lower', 'Level the ground under it', 'Clear small plants and stones in the way',
  'New: Select, Shift-drag a box, Save blueprint', 'Save blueprint', 'New name:', 'Save', 'Kinds', 'Heights', 'Mixed colours.', 'Swap in another resident…']);

export class Panels {
  constructor(app, el, act, get, view) {
    Object.assign(this, { app, el, act, get, view });
    this.now = null;                    // the backend's panel
    this.lists = {};                    // items, blocks, recipes, blueprints, residents: asked for once, or again after a change
    this.search = { place: '', paint: '', habitat: '' };
    this.category = '';
    this.quest = false;
    this.colours = new Colours(app);
    this.wire();
  }

  T = (s) => this.app.T(s);

  /** The list of this name. `fresh`: ask again. */
  async list(name, fresh = false) {
    if (fresh) delete this.lists[name];
    return this.lists[name] ??= await this.get(name);
  }

  /** Something changed that the lists of the selection depend on: residents moved, habitats were made. */
  stale() { delete this.lists.residents; delete this.lists.recipes; if (this.now) this.draw(); }

  show(now) {
    const before = this.now;
    this.now = now;
    if (now.tool !== before?.tool) { this.el.scrollTop = 0; if (now.tool === 'stamp') delete this.lists.blueprints; }
    if (now.clip !== before?.clip) delete this.lists.blueprints;
    return this.draw();
  }

  drawing = 0;

  async draw() {
    const n = ++this.drawing, { tool } = this.now;
    const html = await this[tool === 'pick' ? 'select' : tool]();
    if (n !== this.drawing) return;
    morph(this.el, html);
    for (const s of this.el.querySelectorAll('[data-words]')) { const out = s.querySelector('output'); if (out) out.textContent = s.dataset.words; }
  }

  // ---------------------------------------------------------------- small parts
  seg(act, options, value) {
    return `<div class="seg pe-seg" role="group">${options.map(([v, name, icon]) => `<button type="button" data-act="${act}" data-any-click data-value="${v}" aria-pressed="${v === value}" title="${esc(this.T(name))}">
      ${icon ? mark(icon) : ''}<span>${esc(this.T(name))}</span></button>`).join('')}</div>`;
  }

  row(id, name, on, act, attrs = {}) {
    return `<div class="pe-row" data-key="${id}"><label for="${id}">${esc(this.T(name))}</label>${this.app.toggle(id, on, this.T(name), act, attrs)}</div>`;
  }

  tiles(list, chosen, act, big = false) {
    return list.length ? `<div class="pe-icons ${big ? 'big' : ''}">${list.map((i) => `<button type="button" data-act="${act}" data-any-click data-key="${esc(i.id)}" data-id="${esc(i.id)}" aria-pressed="${i.id === chosen}" title="${esc([i.name, i.note, i.size].filter(Boolean).join('\n'))}" aria-label="${esc(i.name)}">${this.app.itemPicture(i)}</button>`).join('')}</div>`
      : `<p class="pe-empty">${esc(this.T('No match'))}</p>`;
  }

  find(which, name) { return this.app.ui.textField(`pe-find-${which}`, this.search[which], this.T(name), { search: true, label: this.T(name) }); }

  size(value) {
    return `<div class="pe-row"><label for="pe-size">${esc(this.T('Brush size'))}</label>${this.app.ui.slider('pe-size', 1, 9, value, { label: this.T('Brush size') })}</div>`;
  }

  head(name, extra = '') { return `<div class="pe-card-head"><h3>${esc(this.T(name))}</h3>${extra}</div>`; }

  swatches(value, act) {
    return `<div class="pe-swatches">${this.colours.list.map((c) => `<button type="button" data-act="${act}" data-any-click data-colour="${c.id}" aria-pressed="${c.id === value}" title="${esc(c.name)}" aria-label="${esc(c.name)}"
      style="${c.colour ? `background:${c.colour}` : ''}" ${c.colour ? '' : 'class="own"'}></button>`).join('')}</div>`;
  }

  async paints() { if (!this.colours.list.length) this.colours.list = (await this.list('items')).colours; }

  // ---------------------------------------------------------------- the tools
  async select() {
    const { about: a, tool } = this.now, { app, T } = this;
    await this.paints();
    const nothing = !a.count && !a.area && !a.habitat;
    const who = nothing ? (await this.list('residents')).here : [];
    if (a.dye) { this.colours.fit(a.dye.parts); this.colours.paint = [0, 1, 2].map((k) => a.dye.paint[k] ?? 0); if (this.colours.part >= a.dye.parts) this.colours.part = -1; }
    const box = a.area && AXES.map((axis, i) => `<div class="pe-axis"><b>${axis}</b>${[0, 3].map((e) => `<input class="field" type="number" id="pe-area-${i + e}" min="${a.area.limits[i]}" max="${a.area.limits[i + 3]}" value="${a.area.box[i + e]}" aria-label="${axis}">`).join('<i>–</i>')}</div>`).join('');
    return `<div class="pe-about">${a.count === 1 ? app.itemPicture(a) : ''}<div><h4>${esc(a.name)}</h4>${a.lines.map((l) => `<p>${esc(l)}</p>`).join('')}</div></div>
      ${a.count || a.area ? `<div class="pe-acts">${ACTIONS.filter(([k]) => a.count || k === 'copy').map(([k, n]) => app.button(T(n), 'sel', { attrs: { 'data-do': k, 'data-key': k } })).join('')}
        ${app.button(T('Save blueprint…'), 'keep', { attrs: { 'data-key': 'keep' } })}</div>` : ''}
      ${a.dye ? `<div data-key="dye"><h4>${esc(T('Colour'))}</h4>${this.colours.html()}${a.dye.paint.some((v) => v == null) ? `<p>${esc(T('Mixed colours.'))}</p>` : ''}${a.dye.note ? `<p>${esc(a.dye.note)}</p>` : ''}</div>` : ''}
      ${box ? `<div data-key="area" class="pe-area">${box}${this.row('pe-area-all', 'All heights', a.area.all, 'area', { 'data-k': 'all' })}${this.row('pe-area-whole', 'Only whole items', a.area.whole, 'area', { 'data-k': 'whole' })}
        ${this.row('pe-area-blocks', 'Also copy walls, floors and paths', a.area.blocks, 'toggle', { 'data-k': 'blocks_too' })}</div>` : ''}
      ${a.habitat ? `<div data-key="habitat"><p>${esc(a.habitat.text)}</p>${a.habitat.can ? app.button(a.habitat.move, 'movein') : ''}</div>` : ''}
      ${nothing && tool === 'select' && who.length ? `<div data-key="who"><h4>${esc(T('Residents here'))}</h4>${who.map((r) => `<button type="button" class="pe-line" data-act="visit" data-any-click data-key="${r.id}" data-id="${r.id}">${app.picture(r.picture, 'small round')}<span>${esc(r.name)}</span></button>`).join('')}</div>` : ''}`;
  }

  async place() {
    const { thing: t } = this.now, { app, T } = this, d = await this.list('items');
    this.colours.list = d.colours;
    this.colours.fit(t.parts);
    this.colours.paint = [...t.paint];
    this.colours.part = t.part ?? -1;
    const q = this.search.place, item = d.items.find((i) => i.id === t.var);
    const shown = d.items.filter((i) => (this.quest || !i.quest) && (q ? matches(i.find, q) : this.category === '' || i.category === +this.category));
    return `${this.head('Items', app.toggle('pe-dye', t.dye, T('Repaint only'), 'toggle', { 'data-k': 'dye_only', title: T('Repaint only') }) + `<label for="pe-dye">${esc(T('Repaint only'))}</label>`)}
      <div class="pe-about">${item ? app.itemPicture(item) : ''}<div><h4>${esc(item?.name ?? T('Pick an item'))}</h4>${item ? `<p>${esc([item.note, item.size, `${t.dir * 90}°`].filter(Boolean).join('  ·  '))}</p>` : ''}</div>
        ${app.ui.iconButton('rotate-ccw', `${T('Rotate')} (R)`, { attrs: { 'data-act': 'turn', 'data-any-click': true } })}</div>
      ${t.parts ? `<div data-key="colours">${this.colours.html()}</div>` : ''}
      ${t.dye ? '' : `<div class="pe-find" data-key="find">${this.find('place', 'Search')}${app.ui.select('pe-place-cat', [['', T('All categories')], ...d.categories.map((c) => [c.id, c.name])], this.category, { label: T('All categories') })}</div>
      ${this.tiles(shown.slice(0, 1500), t.var, 'item')}${this.row('pe-quest', 'Quest-only items', this.quest, 'quest')}`}`;
  }

  async paint() {
    const { thing: t, shape } = this.now, { app, T } = this, d = await this.list('blocks'), q = this.search.paint;
    await this.paints();
    const block = d.blocks.find((b) => b.id === t.block);
    const colour = t.repaint || t.paints;
    return `${this.head('Blocks', app.toggle('pe-repaint', t.repaint, T('Repaint only'), 'toggle', { 'data-k': 'repaint' }) + `<label for="pe-repaint">${esc(T('Repaint only'))}</label>`)}
      ${t.repaint ? '' : this.seg('op', OPS, t.op)}${this.seg('shape', SHAPES, shape)}
      ${shape === 'square' ? this.size(t.size) : ''}
      ${shape === 'fill' && t.op === 'paint' && !t.repaint ? this.row('pe-same', 'Same height only', t.same, 'toggle', { 'data-k': 'fill_same_height' }) : ''}
      <div class="pe-about">${block && !t.repaint ? app.itemPicture(block) : ''}<div><h4>${esc(t.repaint ? T('Colour') : block?.name ?? '')}</h4>${block?.ground && !t.repaint ? `<p>${esc(T('Natural ground'))}</p>` : ''}</div></div>
      ${colour ? this.swatches(t.colour, 'blockcolour') : ''}
      ${t.repaint ? '' : `<div class="pe-find" data-key="find">${this.find('paint', 'Search blocks')}</div>${this.tiles(d.blocks.filter((b) => !q || matches(b.find, q)), t.block, 'block')}`}`;
  }

  height() {
    const { thing: t, shape } = this.now, { T } = this;
    return `${this.head('Ground height')}${this.seg('heightmode', HEIGHTS, t.mode)}${this.seg('shape', SHAPES.slice(0, 2), shape)}${shape === 'square' ? this.size(t.size) : ''}
      ${t.mode === 'flatten' ? `<div class="pe-row"><label for="pe-flat">${esc(T('Flatten to height'))}</label><input class="field pe-number" id="pe-flat" type="number" min="1" max="126" value="${t.y}"></div>` : ''}`;
  }

  async habitat() {
    const { thing: t } = this.now, { app, T } = this, d = await this.list('recipes'), q = this.search.habitat;
    const chosen = d.recipes.find((r) => r.id === t.recipe);
    return `${this.head('Make a habitat', app.ui.iconButton('rotate-ccw', `${T('Rotate')} (R)`, { attrs: { 'data-act': 'turn', 'data-any-click': true } }))}
      ${chosen ? `<div class="pe-about">${app.itemPicture(chosen)}<div><h4>${esc(chosen.name)}</h4>${chosen.needs.map((n) => `<p>${esc(n)}</p>`).join('')}</div></div>` : ''}
      <div class="pe-find" data-key="find">${this.find('habitat', 'Search habitats')}</div>
      <div class="pe-list">${app.sort(d.recipes.filter((r) => !q || matches(r.find, q))).map((r) => `<button type="button" class="pe-line" data-act="recipe" data-any-click data-key="${r.id}" data-id="${r.id}" aria-pressed="${r.id === t.recipe}">
        ${app.itemPicture(r, 'small')}<span>${esc(r.name)}</span>${r.have ? `<em title="${esc(T('You already have this habitat on this island.'))}">✓</em>` : ''}</button>`).join('')}</div>`;
  }

  async stamp() {
    const { thing: t } = this.now, { app, T } = this, d = await this.list('blueprints');
    const chosen = d.blueprints.find((b) => b.id === t.id), file = chosen && chosen.id !== 'clip';
    const line = (b) => `<button type="button" class="pe-line tall" data-act="blueprint" data-any-click data-key="${esc(b.id)}" data-id="${esc(b.id)}" aria-pressed="${b.id === t.id}" title="${esc([b.items, b.source].filter(Boolean).join('\n'))}">
      <img class="pe-pic" src="${b.picture}" alt=""><span>${esc(b.name)}<small>${esc(b.about)}</small></span></button>`;
    return `${this.head('Blueprints', app.button(T('Import…'), 'import'))}
      <div class="pe-list">${d.blueprints.length ? d.blueprints.map(line).join('') : `<p>${esc(T('New: Select, Shift-drag a box, Save blueprint'))}</p>`}</div>
      ${chosen ? `<div class="pe-acts">${app.button(T('Rotate'), 'turn')}${app.button(T('Higher'), 'lift', { attrs: { 'data-by': 1, 'data-key': 'h' } })}${app.button(T('Lower'), 'lift', { attrs: { 'data-by': -1, 'data-key': 'l' } })}
        ${file ? '' : app.button(T('Save blueprint…'), 'keepclip', { attrs: { 'data-key': 'k' } })}${app.button(T('Clean up…'), 'clean', { attrs: { 'data-key': 'c' } })}
        ${file ? app.button(T('Rename…'), 'rename', { attrs: { 'data-key': 'r' } }) + app.button(T('Delete'), 'remove', { attrs: { 'data-key': 'd' } }) : ''}</div>
      ${this.row('pe-level', 'Level the ground under it', t.level, 'toggle', { 'data-k': 'paste_level' })}${this.row('pe-clear', 'Clear small plants and stones in the way', t.clear, 'toggle', { 'data-k': 'clearing' })}` : ''}`;
  }

  // ---------------------------------------------------------------- what is pressed
  wire() {
    const { el, app } = this, T = this.T, set = (o) => this.act('set', o), on = (b) => b.getAttribute('aria-checked') !== 'true';
    const chosen = () => this.lists.blueprints.blueprints.find((b) => b.id === this.now.thing.id);
    const blueprint = async (o) => { delete this.lists.blueprints; await this.act('blueprint', o); delete this.lists.blueprints; await this.draw(); };
    const paint = (done) => {
      const { tool } = this.now, c = this.colours;
      if (tool === 'select' || tool === 'pick') { if (done) this.act('dye', { part: c.part < 0 ? null : c.part, colour: c.paint[Math.max(0, c.part)] }); else morph(el.querySelector('.pe-colours').parentElement, `<h4>${esc(T('Colour'))}</h4>${c.html()}`); }
      else set({ item_paint: c.paint, item_part: c.part < 0 ? null : c.part });
    };
    clicks(el, {
      ...this.colours.acts(paint),
      sel: (b) => this.act('selection', { do: b.dataset.do }),
      keep: () => this.keep(),
      keepclip: () => this.keep('clip'),
      area: (b) => this.act('area', { [b.dataset.k]: on(b) }),
      toggle: (b) => set({ [b.dataset.k]: on(b) }),
      movein: async () => {
        const { movers } = await this.list('residents', true);
        const id = await choose(app, { title: this.now.about.habitat.move, items: movers.sort((a, b) => a.order - b.order) });
        if (id != null) this.act('move_in', { id });
      },
      visit: async (b) => this.view((await this.list('residents')).here.find((r) => r.id === +b.dataset.id).at),
      turn: () => this.act('turn', {}),
      item: (b) => set({ var: +b.dataset.id }),
      quest: () => { this.quest = !this.quest; this.draw(); },
      op: (b) => set({ op3d: b.dataset.value }),
      shape: (b) => set({ shape: b.dataset.value }),
      heightmode: (b) => set({ height_mode: b.dataset.value }),
      block: (b) => set({ block: +b.dataset.id }),
      blockcolour: (b) => set({ block_color: +b.dataset.colour }),
      recipe: (b) => set({ recipe: b.dataset.id }),
      blueprint: (b) => this.act('blueprint', { do: 'choose', id: b.dataset.id }),
      lift: (b) => this.act('lift', { by: +b.dataset.by }),
      rename: async () => { const c = chosen(), name = await askText(app, T('New name:'), c.name, T('Save')); if (name) await blueprint({ do: 'rename', id: c.id, name }); },
      remove: async () => {
        const c = chosen();
        if (await dialog({ title: `${T('Delete')}: ${c.name}`, body: '', answers: [['', app.t('Cancel'), 'quiet'], ['ok', T('Delete'), 'danger']] })) await blueprint({ do: 'delete', id: c.id });
      },
      clean: () => this.clean(chosen(), blueprint),
      import: async () => { const f = await openFile('.json,application/json'); if (f) await blueprint({ do: 'import', data: JSON.parse(await f.text().then((s) => (isJson(s) ? s : '{}'))) }); },
    });
    el.addEventListener('input', (e) => {
      const which = /^pe-find-(\w+)$/.exec(e.target.id)?.[1];
      if (which) { this.search[which] = e.target.value.trim(); this.draw(); }
    });
    el.addEventListener('change', (e) => {
      const { id, value } = e.target;
      if (id === 'pe-place-cat') { this.category = value; this.search.place = ''; this.draw(); }
      else if (id === 'pe-size') set({ [this.now.tool === 'height' ? 'height_brush' : 'brush']: +value });
      else if (id === 'pe-flat') set({ flatten_y: +value });
      else if (id.startsWith('pe-area-') && e.target.type === 'number') this.act('area', { box: [0, 1, 2, 3, 4, 5].map((i) => +el.querySelector(`#pe-area-${i}`).value) });
    });
  }

  /** Saves the selection (or the copy) as a blueprint, under a name. */
  async keep(id = null) {
    const name = await askText(this.app, this.T('Save blueprint'), id ? this.lists.blueprints.blueprints.find((b) => b.id === id).name : this.now.about.name, this.T('Save'));
    if (!name) return;
    delete this.lists.blueprints;
    await this.act('blueprint', { do: 'save', id, name });
    if (this.now.tool === 'stamp') await this.draw();
  }

  /** Takes kinds and heights out of a blueprint, into a new one. */
  async clean(b, blueprint) {
    const { app, T } = this, out = { kinds: new Set(), heights: new Set() };
    const ask = () => app.ask('map', { get: 'clean', id: b.id, kinds: [...out.kinds], heights: [...out.heights] });
    let d = await ask();
    const list = (key, rows) => `<h3>${esc(T(key === 'kinds' ? 'Kinds' : 'Heights'))}</h3><div class="pe-list">${rows.map((r) => `<label class="pe-line"><input type="checkbox" data-group="${key}" value="${esc(r.id)}" ${out[key].has(r.id) ? '' : 'checked'}>
      ${r.picture ? app.picture(r.picture, 'small') : ''}<span>${esc(r.name)}</span><em>${app.number(r.count)}</em></label>`).join('')}</div>`;
    let name;
    const ok = await dialog({
      title: `${T('Clean up…').replace(/…|\.\.\./, '')}: ${b.name}`, wide: true, answers: [['', app.t('Cancel'), 'quiet'], ['ok', T('Save blueprint'), 'primary']],
      body: `<div class="pe-two"><div>${list('kinds', d.kinds)}</div><div>${list('heights', d.heights.map((h) => ({ id: String(h.y), name: `Y ${h.y}`, count: h.count })))}</div></div>
        <div class="pe-row"><span class="pe-kept">${d.kept} / ${d.all}</span><input class="field" id="pe-clean-name" value="${esc(b.name)}" aria-label="${esc(T('Save blueprint'))}"></div>`,
      ready(el) {
        name = el.querySelector('#pe-clean-name');
        el.addEventListener('change', async (e) => {
          const g = e.target.dataset.group;
          if (!g) return;
          if (e.target.checked) out[g].delete(e.target.value); else out[g].add(e.target.value);
          d = await ask();
          el.querySelector('.pe-kept').textContent = `${d.kept} / ${d.all}`;
          el.querySelector('[data-answer="ok"]').disabled = !d.kept;
        });
      },
    });
    if (ok) await blueprint({ do: 'clean', id: b.id, name: name.value, kinds: [...out.kinds], heights: [...out.heights] });
  }
}

const isJson = (s) => { try { return typeof JSON.parse(s) === 'object'; } catch { return false; } };

/** Lets the player choose a file; null when closed. */
export const openFile = (accept) => new Promise((done) => {
  const input = Object.assign(document.createElement('input'), { type: 'file', accept });
  input.addEventListener('cancel', () => done(null));
  input.addEventListener('change', () => done(input.files[0] ?? null));
  input.click();
});

/** The box beside the pointer: what is there, where, and its colour. */
export const tipHtml = ({ name, at, colour }) => `<b>${esc(name)}</b><span>X ${at[0]}  Y ${at[1]}  Z ${at[2]}</span>${colour ? `<span><i class="pe-dot" style="${colour[1] ? `background:${esc(colour[1])}` : ''}"></i> ${esc(colour[0])}</span>` : ''}`;
