/* Page d'un DS : bloc « L'enjeu ». Une note de 0 à 20 (curseur ou clavier), et les moyennes qu'elle donnerait. */
import { $, esc } from "../../core/dom.js";
import { ueStyle } from "../../core/subjects.js";
import { fmt, gradeCls } from "../notes/format.js";
import { calculerEnjeu } from "./enjeu.js";

const virgule = (n) => String(n).replace(".", ",");

// Pourquoi aucun chiffre n'est montré, en une phrase.
const RAISONS = {
  non_publie: () => "Ton relevé n'est pas encore publié : impossible de calculer ce que ce DS peut changer.",
  absent: () => "Cette matière n'est pas dans ton relevé : impossible de calculer ce que ce DS peut changer.",
  fige: () => "Cette matière contient une absence, un rattrapage ou une session 2 : la règle de calcul n'est pas connue, donc pas de simulation.",
  sans_ue: () => "D'après le relevé, cette évaluation ne compte dans aucune UE : elle ne change pas tes moyennes.",
  ecart: (p) => `Le calcul ne redonne pas la moyenne officielle (${p.ues.map((u) => u.code).join(", ")}), sans doute à cause d'un bonus ou d'une règle particulière : pas de simulation pour ce DS.`,
};

function source(p) {
  if (p.mode === "date") return `<p class="ds-petit">Évaluation « ${esc(p.evaluation.titre)} » du relevé, coef ${fmt(p.coef)}.</p>`;
  if (p.mode === "seule") return `<p class="ds-estim"><b>Estimation</b> : aucune évaluation à la date du DS dans le relevé. Calcul avec « ${esc(p.evaluation.titre)} », la seule encore sans note (coef ${fmt(p.coef)}).</p>`;
  return `<p class="ds-estim"><b>Estimation : coefficient pas encore publié.</b> Calcul avec un coef de ${fmt(p.coef)}, d'après les autres évaluations.</p>`;
}

const valeurs = (avant, apres) => `<span class="ds-val"><span class="sr">avant </span><span class="${gradeCls(avant)}">${fmt(avant)}</span>
  <span class="sim-arrow" aria-hidden="true">→</span><span class="sr">, après </span><b class="sim-val ${gradeCls(apres)}">${fmt(apres)}</b></span>`;

function besoin(b) {
  if (b?.statut === "note") return `<p class="ds-besoin">Il te faut <b>${fmt(b.note)}</b> pour passer au-dessus de 10.</p>`;
  if (b?.statut === "impossible") return '<p class="ds-besoin">Ce DS ne suffit pas à lui seul pour passer au-dessus de 10.</p>';
  return "";
}

function effets(p, note) {
  const c = note == null ? { module: null, ues: {} } : calculerEnjeu(p, note);
  const matiere = p.ecart ? `<span class="ds-val ${gradeCls(p.avant)}">${fmt(p.avant)}</span>` : valeurs(p.avant, c.module);
  return `<div class="ds-matiere"><div class="ds-ligne"><span class="nom">Moyenne de la matière</span>${matiere}</div>
      ${p.ecart ? '<p class="ds-besoin">Le calcul ne redonne pas la moyenne officielle de la matière : elle n\'est pas simulée.</p>' : ""}</div>
    ${p.ues.map((u) => {
      const apres = c.ues[u.code] ?? null;
      const tete = `<div class="ds-ligne"><span class="nom"><span class="code">${esc(u.code)}</span> ${esc(u.titre)}</span>`;
      if (u.ecart) return `<div class="ds-ue" style="${ueStyle(u.rang)}">${tete}<span class="ds-val ${gradeCls(u.avant)}">${fmt(u.avant)}</span></div>
        <p class="ds-besoin">Le calcul ne redonne pas cette moyenne officielle : pas de simulation pour cette UE.</p></div>`;
      const v = apres ?? u.avant ?? 0;
      return `<div class="ds-ue" style="${ueStyle(u.rang)}">${tete}${valeurs(u.avant, apres)}</div>
        <div class="bar" aria-hidden="true"><i class="${gradeCls(v)}" style="width:${Math.max(0, Math.min(100, v * 5))}%"></i><span class="m10"></span></div>${besoin(u.besoin)}</div>`;
    }).join("")}`;
}

// Une phrase pour les lecteurs d'écran, dite quand la note ne bouge plus.
function annonce(p, note) {
  const c = calculerEnjeu(p, note);
  return [`Avec ${virgule(note)} sur 20`, c.module == null ? "" : `matière ${fmt(c.module)}`, ...Object.entries(c.ues).map(([k, v]) => `${k} ${fmt(v)}`)].filter(Boolean).join(", ");
}

export function enjeuHTML(p, note) {
  if (p.statut !== "ok") return `<p class="empty">${esc(RAISONS[p.statut](p))}</p>`;
  return `${source(p)}
    <div class="ds-note"><label for="ds-num">Si tu as</label>
      <span class="ds-saisie"><input class="sim-in" id="ds-num" type="number" min="0" max="20" step="0.25" inputmode="decimal" value="${note}" aria-label="Note simulée à ce DS, sur 20"> / 20</span>
      <input id="ds-curseur" type="range" min="0" max="20" step="0.25" value="${note}" aria-label="Note simulée à ce DS" aria-valuetext="${virgule(note)} sur 20">
      <div class="ds-bornes" aria-hidden="true"><span>0</span><span>10</span><span>20</span></div></div>
    <div id="ds-effets">${effets(p, note)}</div>
    <p class="sr" role="status" id="ds-annonce"></p>
    <p class="ds-petit">Les autres évaluations à venir ne sont pas comptées. Rien n'est enregistré ni envoyé.</p>`;
}

// `page.note` : la note choisie, gardée si la page est redessinée (Réessayer, panne finie).
export function brancherCurseur(box, p, page) {
  if (p.statut !== "ok") return;
  const num = $("#ds-num", box), curseur = $("#ds-curseur", box);
  let attente = 0;
  const montrer = (note) => {
    $("#ds-effets", box).innerHTML = effets(p, note);
    clearTimeout(attente);
    if (note == null) return;
    page.note = note;
    curseur.setAttribute("aria-valuetext", `${virgule(note)} sur 20`);
    attente = setTimeout(() => { $("#ds-annonce", box).textContent = annonce(p, note); }, 700);
  };
  curseur.addEventListener("input", () => { num.value = curseur.value; num.setAttribute("aria-invalid", "false"); montrer(+curseur.value); });
  num.addEventListener("input", () => {
    const v = num.value.trim() === "" ? null : parseFloat(num.value.replace(",", "."));
    const faux = v != null && !(v >= 0 && v <= 20);
    num.setAttribute("aria-invalid", String(faux || num.validity?.badInput === true));
    if (v != null && !faux) curseur.value = v;
    montrer(faux ? null : v);
  });
}
