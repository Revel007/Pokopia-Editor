// Which colours something is painted with: one for every part, or one per part. Used by the bag and by the map's tools.
import { esc } from './kit.js';

export const TEXTS = ['All parts', 'Part 1', 'Part 2', 'Part 3', 'Can’t be dyed', 'Per item: only its own parts', 'One colour on every part'];
const ALL = -1;

/** The colours of `paint` that something with `parts` paint parts takes. */
export const cut = (paint, parts) => (paint ?? [0, 0, 0]).map((v, k) => (k < parts ? v : 0));

/** Which swatch is marked: the colour of the part, of all of them, or none when they differ. */
export function marked(paint, parts, part) {
  if (part !== ALL && parts > 1) return paint[part];
  const used = paint.slice(0, parts);
  return used.every((v) => v === used[0]) ? used[0] : null;
}

/** `paint` after a click on a colour. */
export const painted = (paint, parts, part, colour) => paint.map((v, k) => (k >= parts ? 0 : part === ALL || parts === 1 || part === k ? colour : v));

/** A dot in the colours of `paint` (up to three), as a style. */
export function dot(paint, colours) {
  const used = (paint ?? []).filter(Boolean).map((v) => colours.find((c) => c.id === v)?.colour ?? 'var(--acc)');
  if (!used.length) return '';
  return `background:conic-gradient(${used.map((c, n) => `${c} ${(n * 100) / used.length}% ${((n + 1) * 100) / used.length}%`).join(',')})`;
}

export class Colours {
  constructor(app) {
    this.app = app;
    this.list = [];            // [{id, name, colour}], the first one is "own colour"
    this.paint = [0, 0, 0];
    this.part = ALL;
    this.parts = 3;            // of what is in view; 0: cannot be dyed
    this.many = true;          // several different items, or none
  }

  /** What is in view: something with this many parts, or many different ones. */
  fit(parts, many = false) {
    this.parts = many ? 3 : parts;
    this.many = many;
    if (this.part >= this.parts) this.part = ALL;
  }

  html() {
    const { T } = this.app, off = !this.parts;
    const now = off ? null : marked(this.paint, this.parts, this.part);
    const chip = (k, name) => `<button type="button" class="btn pe-chip small" data-act="part" data-any-click data-part="${k}" aria-pressed="${this.part === k}" ${k < 0 ? `title="${esc(T('One colour on every part'))}"` : ''}>
      ${k >= 0 ? `<i class="pe-dot" style="${dot([this.paint[k]], this.list)}"></i>` : ''}${esc(T(name))}</button>`;
    return `<div class="pe-colours">${this.parts > 1 ? `<div class="pe-chips">${chip(ALL, 'All parts')}${['Part 1', 'Part 2', 'Part 3'].slice(0, this.parts).map((n, k) => chip(k, n)).join('')}</div>` : ''}
      <div class="pe-swatches">${this.list.map((c) => `<button type="button" data-act="colour" data-any-click data-colour="${c.id}" aria-pressed="${now === c.id}" title="${esc(c.name)}" aria-label="${esc(c.name)}" ${off ? 'disabled' : ''}
        style="${c.colour ? `background:${c.colour}` : ''}" ${c.colour ? '' : 'class="own"'}></button>`).join('')}</div>
      ${off || this.many ? `<small>${esc(T(off ? 'Can’t be dyed' : 'Per item: only its own parts'))}</small>` : ''}</div>`;
  }

  /** The clicks on it, for `clicks`; `after` is told when a colour was chosen or another part is shown. */
  acts(after) {
    return {
      part: (b) => { this.part = +b.dataset.part; after(false); },
      colour: (b) => { this.paint = painted(this.paint, this.parts, this.part, +b.dataset.colour); after(true); },
    };
  }
}
