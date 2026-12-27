// Icons the launcher has none for, drawn like its own (24 x 24, lines; colours and width come from its .icon).
const MARKS = {
  bag: '<path d="M6 9h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z"/><path d="M8 9V7a4 4 0 0 1 8 0v2"/><path d="M4 14h16M12 13v3"/>',
  select: '<path d="M5 3l14 8-6 2-3 6z"/>',
  place: '<path d="M12 21V9M8 13H6a2 2 0 0 1 0-4h12a2 2 0 0 1 0 4h-2"/><path d="M8 9V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v4M7 21l2-8M17 21l-2-8"/>',
  paint: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
  habitat: '<path d="M12 21v-8M12 13c0-4-3-6-8-6 0 4 3 6 8 6zM12 10c0-4 3-6 8-6 0 4-3 6-8 6zM5 21h14"/>',
  height: '<path d="M3 20l6-10 4 6 2-3 6 7z"/><path d="M17 9V3M14.5 5.5L17 3l2.5 2.5"/>',
  stamp: '<rect x="3" y="3" width="11" height="11"/><path d="M18 8h3v13H8v-3"/>',
  brush: '<path d="M4 20c3 0 5-1 5-3.5a2 2 0 0 0-4 0c0 1.5-1 2-1 3.5zM9 14L19 4l2 2-10 10"/>',
  box: '<path d="M4 4h16v16H4z" stroke-dasharray="3 3"/>',
  line: '<path d="M5 19L19 5"/><circle cx="5" cy="19" r="1.5"/><circle cx="19" cy="5" r="1.5"/>',
  fill: '<path d="M11 4l8 8-7 7-8-8z"/><path d="M4 11h15M21 15c1 2 1 4 0 4s-1-2 0-4"/>',
  erase: '<path d="M8 20h12M5 14l9-9 6 6-9 9H8z"/><path d="M10 9l6 6"/>',
  turn: '<path d="M20 12a8 8 0 1 1-3-6.2"/><path d="M20 3v4h-4"/>',
  cut: '<circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8 16L17 4M16 16L7 4"/>',
  paste: '<path d="M9 4h6v3H9zM15 5h3v16H6V5h3M9 13h6M9 17h6"/>',
  replace: '<path d="M4 4h7v7H4zM13 13h7v7h-7zM14 7h5l-2-2M10 17H5l2 2"/>',
  layers: '<path d="M12 3l9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
  drop: '<path d="M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',
  grid: '<path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"/>',
  more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
};

/** The icon as SVG, '' if there is none of this name. */
export const mark = (name) => (MARKS[name] ? `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${MARKS[name]}</svg>` : '');
