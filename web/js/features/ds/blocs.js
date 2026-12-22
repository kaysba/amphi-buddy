/* Page d'un DS : blocs « À réviser » et « Tes notes dans cette matière ». */
import { $, esc } from "../../core/dom.js";
import { fDate } from "../../core/dates.js";
import { boutonTelecharger, extBadge, ouvrirDoc } from "../../components/document.js";
import { fmt, gradeCls } from "../notes/format.js";
import { lireRevus, marquerRevu, progression, trierDocuments } from "./documents.js";
import { moduleDuDS } from "./enjeu.js";

/* ── À réviser ─────────────────────────────────────────── */
const REPLIE_DES = 15;   // au-delà, seules les annales (ou le premier groupe) sont dépliées : l'enjeu reste à portée
const compte = ({ revus, total }) => `${revus} sur ${total} revu${revus > 1 ? "s" : ""}`;

function ligne(it, revus) {
  return `<div class="item ds-doc">${extBadge(it)}
    <div><a class="item-name" href="${esc(ouvrirDoc(it))}" target="_blank" rel="noopener">${esc(it.name)}</a>
      <div class="item-meta">${it.correction ? '<span class="tag s-done">Corrigé</span>' : ""}<span>${esc(it.section)}</span></div></div>
    <div class="item-act">${boutonTelecharger(it)}<label class="ds-revu"><input type="checkbox" data-revu="${esc(it.id)}"${revus.has(it.id) ? " checked" : ""}><span>Revu<span class="sr"> : ${esc(it.name)}</span></span></label></div></div>`;
}

export function documentsHTML(groupes, ouverts) {
  const revus = lireRevus(), p = progression(groupes, revus);
  const annales = groupes[0].cat === "Examen";
  return `<p class="ds-prog" role="status" id="ds-prog">${compte(p)}</p>
    <div class="ds-jauge" aria-hidden="true"><i id="ds-jauge" style="width:${(p.revus / p.total) * 100}%"></i></div>
    <p class="ds-petit">Ce sont tous les documents du cours : on ne connaît pas le programme du DS.${annales ? "" : " Pas d'annales sur Moodle pour ce cours."}</p>
    ${groupes.map((g, i) => `<details class="ds-groupe" data-cat="${g.cat}"${ouverts[g.cat] ?? (i === 0 || p.total <= REPLIE_DES) ? " open" : ""}>
      <summary><h3>${g.label}</h3><span data-compte="${g.cat}">${compte(progression([g], revus))}</span></summary>
      <div class="items">${g.items.map((it) => ligne(it, revus)).join("")}</div></details>`).join("")}`;
}

// `ouverts` (catégorie -> déplié ou non) appartient à la page : un réaffichage garde les groupes comme on les a laissés.
export function afficherDocuments(box, course, avant, ouverts) {
  const groupes = trierDocuments(course);
  if (!groupes.length) { box.innerHTML = `${avant}<div class="empty">Pas encore de documents sur Moodle pour ce cours.</div>`; return; }
  box.innerHTML = `${avant}<div id="ds-liste">${documentsHTML(groupes, ouverts)}</div>`;
  const liste = $("#ds-liste", box);
  liste.addEventListener("toggle", (e) => { ouverts[e.target.dataset.cat] = e.target.open; }, true);
  liste.addEventListener("change", (e) => {
    const it = groupes.flatMap((g) => g.items).find((x) => String(x.id) === e.target.dataset.revu);
    if (!it) return;
    marquerRevu(it.id, e.target.checked);
    const revus = lireRevus(), p = progression(groupes, revus);
    $("#ds-prog", box).textContent = compte(p);
    $("#ds-jauge", box).style.width = `${(p.revus / p.total) * 100}%`;
    groupes.forEach((g) => { $(`[data-compte="${g.cat}"]`, box).textContent = compte(progression([g], revus)); });
  });
}

/* ── Tes notes dans cette matière ──────────────────────── */
export function notesHTML(r, cours) {
  const vide = (texte) => `<div class="empty">${texte}</div>`;
  if (!r.publie) return vide("Ton relevé n'est pas encore publié.");
  const m = moduleDuDS(r, cours);
  if (!m) return vide("Pas de notes : cette matière n'est pas dans ton relevé.");
  const notees = m.evaluations.filter((e) => e.note != null || e.etat);
  if (!notees.length) return vide("Aucune évaluation notée pour le moment.");
  return notees.map((e) => {
    const infos = [e.date ? fDate.format(new Date(`${e.date}T12:00:00`)) : "", e.type === "bonus" ? "bonus" : e.coef != null ? `coef ${fmt(e.coef)}` : ""].filter(Boolean).join(" · ");
    return `<div class="ev"><div class="t">${esc(e.titre)}<span class="d">${esc(infos)}</span></div>
      ${e.etat ? `<span class="g none">${esc(e.etat)}</span>` : `<span class="g ${gradeCls(e.note)}">${fmt(e.note)}</span>`}
      ${r.options.promo && e.moy != null ? `<div class="sub">Moyenne de la promo : ${fmt(e.moy)}</div>` : ""}</div>`;
  }).join("");
}
