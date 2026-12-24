/* Le seul jeu d'icônes de l'application : aucun autre fichier ne dessine de SVG (tests/test_front_modules.py).
   Grille 20 × 20, trait 1,5 px réel (vector-effect dans base.css), extrémités rondes.
   Deux tailles seulement : 20 px (menu, en-têtes) et 16 px (boutons, lignes). */

const PATHS = {
  // Menu
  home: '<path d="M3 9 10 3l7 6v8h-4.5v-5h-5v5H3z"/>',
  calendar: '<rect x="3" y="4" width="14" height="13" rx="2"/><path d="M3 8.5h14M7 2.5v3M13 2.5v3"/>',
  folder: '<path d="M3 4.5h5l2 2.5h7v9H3z"/>',
  revision: '<path d="m2 8 8-4 8 4-8 4zM5.5 10v4c2.5 2.3 6.5 2.3 9 0v-4M18 8v4.5"/>',
  gear: '<path d="M8.5 4.4 8.7 2.1 11.3 2.1 11.5 4.4 12.9 5 14.7 3.5 16.5 5.3 15 7.1 15.6 8.5 17.9 8.7 17.9 11.3 15.6 11.5 15 12.9 16.5 14.7 14.7 16.5 12.9 15 11.5 15.6 11.3 17.9 8.7 17.9 8.5 15.6 7.1 15 5.3 16.5 3.5 14.7 5 12.9 4.4 11.5 2.1 11.3 2.1 8.7 4.4 8.5 5 7.1 3.5 5.3 5.3 3.5 7.1 5z"/><circle cx="10" cy="10" r="2.5"/>',
  todo: '<rect x="3.5" y="3" width="13" height="14" rx="2"/><path d="m7 10 2 2 4-4"/>',
  bars: '<path d="M3 17h14M5.5 14v-4M10 14V4M14.5 14V7"/>',
  mail: '<rect x="2.5" y="4" width="15" height="12" rx="2"/><path d="m3 6 7 5 7-5"/>',
  settings: '<path d="M3 6h7M15 6h2M3 14h2M10 14h7"/><circle cx="12.5" cy="6" r="2.5"/><circle cx="7.5" cy="14" r="2.5"/>',
  refresh: '<path d="M16.5 10a6.5 6.5 0 1 1-2-4.7M16.5 3v4h-4"/>',
  sun: '<circle cx="10" cy="10" r="3.5"/><path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.5 4.5 6 6M14 14l1.5 1.5M4.5 15.5 6 14M14 6l1.5-1.5"/>',
  moon: '<path d="M17 12A7 7 0 0 1 8 3a7 7 0 1 0 9 9z"/>',
  // Actions
  upload: '<path d="M10 13V3.5M6 7.5l4-4 4 4M3.5 13.5V17h13v-3.5"/>',
  download: '<path d="M10 3v9.5M6 8.5l4 4 4-4M3.5 17h13"/>',
  external: '<path d="M11.5 3.5h5v5M16 4l-7 7M15 12v4.5H3.5V5H8"/>',
  close: '<path d="m5 5 10 10M15 5 5 15"/>',
  search: '<circle cx="9" cy="9" r="5.5"/><path d="m13 13 4 4"/>',
  left: '<path d="m12.5 4.5-6 5.5 6 5.5"/>',
  right: '<path d="m7.5 4.5 6 5.5-6 5.5"/>',
  clip: '<path d="m15.5 9.5-5.5 5.5a3.2 3.2 0 0 1-4.5-4.5l6.5-6.5a2.1 2.1 0 0 1 3 3L9 13.5a1 1 0 0 1-1.5-1.5l5.5-5.5"/>',
  // États et types de contenu
  check: '<path d="m4 10.5 4 4 8-9"/>',
  warn: '<path d="M10 3 2.5 16.5h15zM10 8v5"/>',
  link: '<path d="M8.5 11.5a3.5 3.5 0 0 0 5 0l2.5-2.5a3.5 3.5 0 0 0-5-5l-1 1M11.5 8.5a3.5 3.5 0 0 0-5 0L4 11a3.5 3.5 0 0 0 5 5l1-1"/>',
  page: '<path d="M5 2.5h7l3.5 3.5v11.5H5zM12 2.5V6h3.5M7.5 10h5M7.5 13.5h5"/>',
  quiz: '<path d="m3 5.5 1.5 1.5L7 4.5M3 13.5 4.5 15 7 12.500M10 6h7M10 14h7"/>',
  forum: '<path d="M3 4h14v9H9l-4 3.5V13H3z"/>',
  video: '<rect x="2.500" y="5" width="10.500" height="10" rx="2"/><path d="m13 9 4.5-3v8L13 11"/>',
  trophy: '<path d="M6.500 3h7v5a3.500 3.500 0 0 1-7 0zM6.500 5h-3a3 3 0 0 0 3 3.500M13.500 5h3a3 3 0 0 1-3 3.500M10 11.500V17M6.500 17h7"/>',
  medal: '<circle cx="10" cy="12.500" r="4.500"/><path d="M7.500 8.500 5 3h4l1 2.500M12.500 8.500 15 3h-4l-1 2.500"/>',
};

export function icon(name, size = 16, extra = "") {
  return `<svg class="i i${size}${extra ? ` ${extra}` : ""}" viewBox="0 0 20 20" aria-hidden="true">${PATHS[name]}</svg>`;
}

// index.html ne dessine rien : <span data-icon="home" data-size="20"> est remplacé ici au démarrage.
export function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    el.outerHTML = icon(el.dataset.icon, +el.dataset.size || 16, el.className);
  });
}
