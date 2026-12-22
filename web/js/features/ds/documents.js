/* Documents à réviser pour un DS : ordre d'affichage et cases « revu ». Aucun import, sans DOM : tests/test_page_ds.py. */

const GROUPES = [["Examen", "Annales"], ["CM", "Cours"], ["TD", "TD"], ["TP", "TP"], ["Autre", "Autres documents"]];
const PAS_UN_DOCUMENT = new Set(["forum", "assign"]);   // un forum ou un dépôt de devoir ne se relit pas

// Cours Moodle -> [{ cat, label, items }], annales d'abord. Dans un groupe, l'ordre du cours est gardé.
export function trierDocuments(course) {
  const tous = (course.sections || []).flatMap((s) => (s.items || []).filter((it) => !PAS_UN_DOCUMENT.has(it.kind)).map((it) => ({ ...it, section: s.name })));
  const connue = (cat) => (GROUPES.some(([c]) => c === cat) ? cat : "Autre");
  return GROUPES.map(([cat, label]) => ({ cat, label, items: tous.filter((it) => connue(it.category) === cat) })).filter((g) => g.items.length);
}

// Seuls les documents présents dans le cours comptent : un document retiré de Moodle disparaît du total et des « revus ».
export function progression(groupes, revus) {
  const ids = groupes.flatMap((g) => g.items.map((it) => it.id));
  return { revus: ids.filter((id) => revus.has(id)).length, total: ids.length };
}

/* Cases « revu », gardées sur cet ordinateur comme les notes déjà vues (localStorage, facultatif). La clé est l'identifiant
   du document dans Moodle, stable d'un chargement à l'autre. On n'efface jamais celles d'un document absent :
   il peut manquer le temps d'une panne. */
const CLE = "ds.revus";
let memoire = [];   // sans stockage, les cases tiennent jusqu'à la fermeture de la page
export function lireRevus() {
  try {
    const v = JSON.parse(localStorage.getItem(CLE));
    return new Set(Array.isArray(v) ? v : []);
  } catch { return new Set(memoire); }
}
export function marquerRevu(id, revu) {
  const revus = lireRevus();
  if (revu) revus.add(id); else revus.delete(id);
  memoire = [...revus];
  try { localStorage.setItem(CLE, JSON.stringify(memoire)); } catch { /* stockage indisponible */ }
}
