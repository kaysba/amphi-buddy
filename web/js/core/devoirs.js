/* Quels devoirs montrer sur l'accueil, et quelle action proposer pour chacun. Aucun import : testé tel quel sous Node. */
const SEMAINE = 7 * 86400;

// Ceux à venir d'abord (le plus proche en tête), puis les retards qu'on peut encore déposer (le plus récent en tête) :
// trois retards ne doivent pas cacher le rendu de ce soir. retardsCaches compte les retards de la semaine non montrés.
export function pourAccueil(devoirs, maintenant, n = 3) {
  const aFaire = devoirs.filter((a) => a.status !== "rendu" && a.due && a.due > maintenant - SEMAINE);
  const aVenir = aFaire.filter((a) => a.due >= maintenant).sort((a, b) => a.due - b.due);
  const retards = aFaire.filter((a) => a.due < maintenant).sort((a, b) => b.due - a.due);
  const visibles = [...aVenir, ...retards.filter((a) => !a.depot || a.depot.ouvert)].slice(0, n);
  return { visibles, retardsCaches: retards.filter((a) => !visibles.includes(a)).length };
}

// "rendu" : voir le dépôt · "panneau" : déposer ici · "ferme" : dépôt fermé, on ne propose que la page Moodle ·
// "moodle" : déposer sur Moodle. depotDesactive : le Moodle de l'établissement a refusé le dépôt depuis l'appli.
export function actionDevoir(a, depotDesactive) {
  if (a.status === "rendu") return "rendu";
  const d = a.depot;
  if (!d || !d.fichiers) return "moodle";
  if (!d.ouvert) return "ferme";
  return depotDesactive ? "moodle" : "panneau";
}
