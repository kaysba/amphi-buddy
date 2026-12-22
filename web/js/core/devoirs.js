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

// Ce que Moodle annonce pour l'appli (depot.capacites, voir Moodle.capacites) : seul un « interdit » change la page.
// Inconnu ou absent, on propose et Moodle tranche.
const interdit = (d, operation) => d?.capacites?.[operation] === "interdit";
export const depotInterdit = (d) => interdit(d, "envoi") || interdit(d, "brouillon");
export const remiseInterdite = (d) => Boolean(d?.remise_requise) && interdit(d, "remise");   // sans étape de remise, le brouillon suffit
export const DEPOT_INTERDIT = "Moodle n'autorise pas le dépôt depuis Amphi Buddy.";

// "rendu" : voir le dépôt · "panneau" : déposer ici · "ferme" : dépôt fermé, on ne propose que la page Moodle ·
// "interdit" : Moodle annonce qu'il refuse le dépôt depuis l'appli, on le dit et on propose sa page ·
// "moodle" : déposer sur Moodle. depotDesactive : le Moodle de l'établissement a refusé un dépôt depuis l'appli.
export function actionDevoir(a, depotDesactive) {
  if (a.status === "rendu") return "rendu";
  const d = a.depot;
  if (d?.fichiers && !d.ouvert) return "ferme";
  if (depotInterdit(d)) return "interdit";
  if (!d?.fichiers) return "moodle";
  return depotDesactive ? "moodle" : "panneau";
}
