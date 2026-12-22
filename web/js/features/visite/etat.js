/* État de référence gardé dans ce navigateur (localStorage), un par compte. Le minimum : identifiants, dates, horaires et salles,
   jamais la valeur d'une note. « Tout effacer de cet ordinateur » l'efface avec le reste (views/reglages.js).
   { v, notes: [ids vus], planning: { a: lien ADE, h, c }, moodle: { f: cours masqués, devoirs, documents }, depuis: { clé: détection } }
   Une partie absente, illisible ou d'une ancienne version vaut « première visite » : elle est enregistrée sans rien signaler. */
import { state } from "../../core/state.js";

const VERSION = 1, ANCIENNES_NOTES = "notes.seen";
const secours = {};   // stockage refusé par le navigateur, ou compte inconnu : l'état vit le temps de la page

const objet = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : null);
const planningLisible = (p) => (objet(p) && Number.isFinite(p.h) && Array.isArray(p.c)
  && p.c.every((x) => objet(x) && typeof x.t === "string" && Number.isFinite(x.d) && Number.isFinite(x.f) && Array.isArray(x.s)) ? p : null);
const depuisLisible = (d) => Object.fromEntries(Object.entries(objet(d) || {}).filter(([, t]) => Number.isFinite(t)));

// Empreintes du compte, du lien ADE et des cours masqués (dashboard.py, _reperes) : jamais l'identifiant ni le lien.
export const reperes = () => (state.me && state.me.reperes) || {};
const cle = () => `visite:${reperes().compte || ""}`;

function lireBrut() {
  if (!reperes().compte) return secours[cle()];
  try { return JSON.parse(localStorage.getItem(cle())); } catch (e) { return e instanceof SyntaxError ? null : secours[cle()]; }
}

export function lireEtat() {
  const r = reperes();
  let brut = objet(lireBrut());
  if (r.lancement && brut?.lancement !== r.lancement) brut = r.etat || { v: VERSION };   // démo : chaque lancement repart de son état fictif
  if (brut?.v !== VERSION) brut = {};
  const planning = planningLisible(brut.planning), moodle = objet(brut.moodle);
  return {
    v: VERSION,
    ...(r.lancement ? { lancement: r.lancement } : {}),
    notes: Array.isArray(brut.notes) ? brut.notes : null,
    planning: planning && planning.a === r.ade ? planning : null,
    moodle: moodle && moodle.f === r.filtre ? { f: r.filtre, devoirs: objet(moodle.devoirs), documents: objet(moodle.documents) }
      : { f: r.filtre, devoirs: null, documents: null },
    depuis: depuisLisible(brut.depuis),
  };
}

export function ecrireEtat(etat) {
  const texte = JSON.stringify(etat);
  secours[cle()] = JSON.parse(texte);
  if (!reperes().compte) return;
  try { if (localStorage.getItem(cle()) !== texte) localStorage.setItem(cle(), texte); } catch { /* stockage indisponible */ }
}

// Notes vues avant que l'état soit rangé par compte : reprises une fois, par le premier compte qui s'en sert.
export function reprendreAnciennesNotes() {
  if (!reperes().compte || reperes().lancement) return null;   // la démo peut partager l'adresse de l'application : elle n'y touche pas
  try {
    const v = JSON.parse(localStorage.getItem(ANCIENNES_NOTES));
    localStorage.removeItem(ANCIENNES_NOTES);
    return Array.isArray(v) ? v : null;
  } catch { return null; }
}
