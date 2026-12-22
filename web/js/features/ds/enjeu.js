/* L'enjeu d'un DS : quelle évaluation du relevé lui correspond, ce qu'une note change, et la note qu'il faut.
   Fonctions pures, sans DOM ni réseau (tests/test_page_ds.py). Tous les calculs viennent de features/notes/simulate.js. */
import { courseCode } from "../../core/cours.js";
import { isDS } from "../../core/ds.js";
import { ECART_MAX, avecAjouts, coefParDefaut, moduleFige, noteMinimale, recalculer, restantes, verifier } from "../notes/simulate.js";

const ID_AJOUT = -1;   // id négatif : celui d'une note ajoutée (voir avecAjouts)

// Module du relevé pour ce cours ; le code peut y être écrit autrement (« TBFTR306 », « SAÉ3.01 »).
export const moduleDuDS = (r, cours) => (courseCode(cours) && r.modules.find((m) => courseCode(m.code) === courseCode(cours))) || null;

/* Évaluation du DS dans ScoDoc -> { mode, evaluation } :
   "date" : sans note, le même jour ; "seule" : la seule sans note (estimation) ; "ajout" : pas trouvée (coefficient estimé).
   Une évaluation sans coefficient ne pèse rien : elle ne permet pas de calculer. */
export function choisirEvaluation(m, jour) {
  const sansNote = m.evaluations.filter((e) => e.note == null && !e.etat && (e.type || "normale") === "normale" && e.coef > 0);
  const memeJour = sansNote.filter((e) => e.date === jour);
  if (memeJour.length) return { mode: "date", evaluation: memeJour.find((e) => isDS(e.titre)) || memeJour[0] };
  if (sansNote.length === 1) return { mode: "seule", evaluation: sansNote[0] };
  return { mode: "ajout", evaluation: null };
}

/* Tout ce qu'il faut pour le curseur. `jour` : date du DS, « 2026-12-23 ».
   -> { statut, module, mode, evaluation, id, coef, ues, avant, releve }
   statut : "ok", ou la raison de ne montrer aucun chiffre : "non_publie", "absent" (cours hors du relevé), "fige"
   (rattrapage, ABS…), "sans_ue" (cette évaluation ne compte dans aucune UE), "ecart" (la formule ne redonne aucune des
   moyennes officielles concernées).
   avant, ecart : moyenne actuelle de la matière, et si la formule ne la redonne pas.
   ues : UE où ce DS compte, { code, titre, rang, avant, ecart, besoin } ; besoin : voir noteMinimale, seulement sous 10. */
export function preparerEnjeu(r, cours, jour) {
  if (!r.publie) return { statut: "non_publie", module: null };
  const m = moduleDuDS(r, cours);
  if (!m) return { statut: "absent", module: null };
  if (moduleFige(m)) return { statut: "fige", module: m };
  const { mode, evaluation } = choisirEvaluation(m, jour);
  const id = evaluation ? evaluation.id : ID_AJOUT, coef = evaluation ? evaluation.coef : coefParDefaut(m);
  const releve = evaluation ? r : avecAjouts(r, new Map([[m.code, [{ id, coef }]]]));
  const { ecarts, base } = verifier(r);

  // « Ce DS seul » : les autres évaluations à venir sont fixées à « pas de note », noteMinimale ne cherche que celle du DS.
  const autres = new Map(releve.ues.flatMap((u) => restantes(u, releve)).filter((e) => e.id !== id).map((e) => [e.id, null]));
  const ues = releve.ues.map((u, rang) => ({ u, rang })).filter(({ u }) => restantes(u, releve).some((e) => e.id === id)).map(({ u, rang }) => {
    const ecart = ecarts.some((x) => x.code === u.code);
    const avant = u.moyenne ?? base.ues[u.code];
    const min = ecart || avant == null || avant >= 10 ? null : noteMinimale(u, releve, autres);
    return { code: u.code, titre: u.titre, rang, avant, ecart, besoin: min && { statut: min.statut, note: min.note } };
  });
  const statut = !ues.length ? "sans_ue" : ues.every((u) => u.ecart) ? "ecart" : "ok";
  const calcul = base.modules[m.code], avant = m.moyenne ?? calcul;
  const ecart = m.moyenne != null && (calcul == null || Math.abs(calcul - m.moyenne) > ECART_MAX);
  return { statut, module: m, mode, evaluation, id, coef, ues, avant, ecart, releve };
}

// Moyennes avec cette note au DS : { module, ues: { code: moyenne } }, sans celles dont le calcul n'est pas vérifié.
export function calculerEnjeu(p, note) {
  const apres = recalculer(p.releve, new Map([[p.id, note]]));
  return { module: p.ecart ? null : apres.modules[p.module.code], ues: Object.fromEntries(p.ues.filter((u) => !u.ecart).map((u) => [u.code, apres.ues[u.code]])) };
}
