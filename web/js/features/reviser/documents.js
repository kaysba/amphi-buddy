/* Documents proposés pour réviser avec une IA : une ligne par fichier, et le choix par défaut. Sans DOM : tests/test_reviser.py. */

export const CONSEILLES = 3;    // cochés d'office ; au-delà, un rappel sur les limites des IA gratuites
// Rien à télécharger : la page Moodle n'exporte qu'un morceau de page, le lien mène ailleurs.
const SANS_FICHIER = { link: "lien, à ouvrir toi-même", page: "page Moodle, pas un fichier", quiz: "activité Moodle, pas un fichier" };
const PAS_LU_PAR_UNE_IA = /\.(zip|rar|7z|tar|t?gz|mp[34]|mkv|webm|mov|wav|m4a)$/i;

const surUneLigne = (nom) => String(nom || "").replace(/\s+/g, " ").trim();
const fichier = (it, f, titre) => ({ titre, nom: surUneLigne(f.name) || surUneLigne(it.name), url: f.fileurl, taille: f.size || 0, modifie: f.modified || it.modified || 0, raison: "" });

// Un dossier Moodle donne une ligne par fichier ; les autres documents, leur fichier principal ; sans fichier, une ligne grisée et sa raison.
function lignes(it) {
  const fichiers = (it.files || []).filter((f) => f.fileurl);
  const raison = SANS_FICHIER[it.kind] || (it.kind === "other" ? SANS_FICHIER.quiz : fichiers.length ? "" : "aucun fichier");
  if (raison) return [{ titre: it.name, nom: "", url: "", taille: 0, modifie: 0, raison }];
  if (it.kind !== "folder") return [fichier(it, fichiers[0], it.name)];
  return fichiers.map((f) => ({ ...fichier(it, f, surUneLigne(f.name)), dossier: it.name }));
}

// Groupes de la page (trierDocuments) -> [{ cat, label, items: [ligne] }], dans le même ordre. `cle` : numéro de la ligne.
export function proposer(groupes) {
  let cle = 0;
  return groupes.map((g) => ({ cat: g.cat, label: g.label, items: g.items.flatMap(lignes).map((l) => ({ ...l, cle: cle++, cat: g.cat, annales: g.cat === "Examen" })) }));
}

// Les annales d'abord, dans l'ordre de la page, puis les cours les plus récents. Une archive ou une vidéo se coche à la main.
export function choixParDefaut(propositions) {
  const de = (cat) => propositions.filter((g) => g.cat === cat).flatMap((g) => g.items).filter((l) => !l.raison && !PAS_LU_PAR_UNE_IA.test(l.nom));
  return [...de("Examen"), ...de("CM").sort((a, b) => b.modifie - a.modifie)].slice(0, CONSEILLES).map((l) => l.cle);
}

export const taille = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1).replace(".", ",")} Mo` : `${Math.max(1, Math.round(n / 1024))} Ko`);
