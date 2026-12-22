/* Ligne de devoir (accueil, page Devoirs) et registre des devoirs affichés, lu par le panneau de dépôt. */
import { esc } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { fDate, fShortMonth, countdown } from "../core/dates.js";
import { subjectOf, subjTag } from "../core/subjects.js";
import { DEPOT_INTERDIT, actionDevoir } from "../core/devoirs.js";

export const depotStore = {};            // id du devoir -> devoir (pour le panneau)
export const knownFiles = new Map();     // nom de fichier (minuscules) -> devoir où il a déjà été rendu (cette session)
let depotOff = false;                    // le Moodle de l'IUT refuse le dépôt externe : on masque pour la session
try { depotOff = sessionStorage.getItem("depotOff") === "1"; } catch { /* sans stockage */ }

export function disableDepot() {
  depotOff = true;
  try { sessionStorage.setItem("depotOff", "1"); } catch { /* sans stockage */ }
}

export function rememberFiles(a) {
  const d = a.depot;
  if (d && d.statut === "remis") d.fichiers_actuels.forEach((f) => knownFiles.set(f.nom.toLowerCase(), { id: a.id, name: a.name }));
}

export function dueRow(a) {
  const now = Date.now() / 1000;
  const done = a.status === "rendu";
  const late = !done && a.due && a.due < now;
  const soon = !done && a.due && a.due >= now && a.due < now + 3 * 86400;
  const d = a.due ? new Date(a.due * 1000) : null;
  const stateTag = done ? '<span class="tag s-done">Rendu</span>'
    : late ? '<span class="tag s-late">En retard</span>'
    : a.status === "brouillon" ? '<span class="tag s-draft">Brouillon</span>'
    : soon ? '<span class="tag s-soon">Bientôt</span>' : "";
  const when = !d ? "pas de date limite" : done ? `date limite : ${fDate.format(d)}` : countdown(a.due);
  depotStore[a.id] = a;
  rememberFiles(a);
  const hot = late || soon ? " hot" : "";
  const quoi = actionDevoir(a, depotOff);
  const action = quoi === "rendu" ? `<a class="btn ghost" href="${esc(a.url)}" target="_blank" rel="noopener">Voir le dépôt</a>`
    : quoi === "panneau" ? `<button class="btn${hot}" type="button" data-depot="${a.id}">${icon("upload")}Déposer</button>`
    : quoi === "ferme" ? `<a class="btn" href="${esc(a.url)}" target="_blank" rel="noopener">${icon("external")}Voir sur Moodle</a>`
    : quoi === "interdit" ? `<a class="btn${hot}" href="${esc(a.url)}" target="_blank" rel="noopener">${icon("external")}Rendre sur Moodle</a>`
    : `<a class="btn${hot}" href="${esc(a.submitUrl)}" target="_blank" rel="noopener">${icon("upload")}Déposer</a>`;
  const raison = quoi === "ferme" ? a.depot.raison_fermeture : quoi === "interdit" ? DEPOT_INTERDIT : "";
  const closed = raison ? `<span class="due-closed">${esc(raison)}</span>` : "";
  return `<div class="due${done ? " done" : late ? " late" : soon ? " soon" : ""}">
    <div class="due-date">${d ? `<b>${d.getDate()}</b><span>${esc(fShortMonth.format(d))}</span>` : "<b>–</b>"}</div>
    <div><a class="due-name" href="${esc(a.url)}" target="_blank" rel="noopener">${esc(a.name)}</a>
      <div class="due-meta">${subjTag(subjectOf(a.course, a.courseShort), a.courseShort || a.course)}<span>${esc(when)}</span>${stateTag}${closed}</div></div>
    <div class="due-act">${action}</div></div>`;
}
