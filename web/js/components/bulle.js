/* Bulle de détail d'un créneau (planning, frise, liste). Un clic sur un bouton `data-creneau` (voir core/creneaux.js) l'ouvre.
   Ordinateur : bulle ancrée au créneau, sans voile ni blocage du défilement. Téléphone : feuille en bas d'écran (openModal).
   Elle s'affiche tout de suite ; le lien vers les Ressources arrive quand Moodle a répondu, et sans lui si Moodle est en panne. */
import { esc } from "../core/dom.js";
import { hm, longDay } from "../core/dates.js";
import { resources } from "../core/api.js";
import { subjectOf, subjStyle } from "../core/subjects.js";
import { icon } from "../core/icons.js";
import { creneau } from "../core/creneaux.js";
import { cherchable, liensCours } from "../core/cours.js";
import { isDS, lienDS } from "../core/ds.js";
import { openModal, trapFocus } from "../core/modal.js";

const MOBILE = "(max-width: 759px)";   // même seuil que la barre du bas et la liste de créneaux (components.css)
let ouverte = null;                    // { opener, close } : une seule bulle à la fois

function infos(ev) {
  const lignes = [["Salle", ev.room], ["Enseignant", ev.teacher], ["Groupes", (ev.groups || []).filter(Boolean).join(", ")]].filter(([, v]) => v);
  return lignes.length ? `<dl class="bulle-infos">${lignes.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` : "";
}

// DS à venir ou en cours : sa page de préparation est l'action principale. Hors de la zone « cours », que Moodle redessine.
const preparable = (ev) => isDS(ev.title) && ev.e > new Date();

function zoneCours(ev, etat) {
  if (etat.phase === "charge") return '<p class="bulle-note">Recherche du cours sur Moodle…</p>';
  if (etat.phase === "erreur") return '<p class="bulle-note">Ressources indisponibles pour le moment.</p>';
  const { liens, note } = liensCours(ev, etat.courses);
  if (!liens.length) return `<p class="bulle-note">${esc(note)}</p>`;
  return `<div class="bulle-liens">${liens.map((l, i) => `<a class="btn ${i || preparable(ev) ? "ghost" : "primary"}" href="${esc(l.href)}" data-bulle-lien>${esc(l.label)}</a>`).join("")}</div>`;
}

function contenu(ev, etat) {
  return `<div class="bulle-corps" style="${subjStyle(subjectOf(ev.title))}">
    <header class="bulle-tete"><h2 id="bulle-titre">${esc(ev.title)}</h2>
      <button class="btn icon ghost" type="button" data-bulle-fermer aria-label="Fermer">${icon("close")}</button></header>
    <p class="bulle-quand"><span class="tag subj">${esc(ev.type === "Autre" ? "Cours" : ev.type)}</span><span>${esc(`${longDay(ev.s)}, ${hm(ev.s)} – ${hm(ev.e)}`)}</span></p>
    ${infos(ev)}
    ${preparable(ev) ? `<p class="bulle-ds"><a class="btn primary" href="${esc(lienDS(ev))}" data-bulle-lien>Préparer ce DS</a></p>` : ""}
    <div class="bulle-cours" aria-live="polite">${zoneCours(ev, etat)}</div></div>`;
}

// Sous le créneau, sinon au-dessus, sinon à droite, sinon à gauche ; toujours dans la fenêtre (créneaux en bord de grille, en bas de page).
function placer(box, opener) {
  const r = opener.getBoundingClientRect();
  const vw = document.documentElement.clientWidth, vh = window.innerHeight, M = 8, G = 6;
  const w = box.offsetWidth, h = box.offsetHeight;
  const bx = (x) => Math.max(M, Math.min(x, vw - w - M));
  const by = (y) => Math.max(M, Math.min(y, vh - h - M));
  let x, y;
  if (r.bottom + G + h <= vh - M) { x = bx(r.left); y = r.bottom + G; }
  else if (r.top - G - h >= M) { x = bx(r.left); y = r.top - G - h; }
  else if (r.right + G + w <= vw - M) { x = r.right + G; y = by(r.top); }
  else if (r.left - G - w >= M) { x = r.left - G - w; y = by(r.top); }
  else { x = bx(r.left); y = by(r.bottom + G); }
  box.style.left = `${x}px`;
  box.style.top = `${y}px`;
}

function popover(html, opener, retour) {
  const box = document.createElement("div");
  box.className = "bulle-pop";
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-labelledby", "bulle-titre");
  box.tabIndex = -1;
  box.innerHTML = html;
  document.body.appendChild(box);
  const replacer = () => { if (!opener.isConnected) close(); else placer(box, opener); };
  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === "Tab") trapFocus(e, box);
  };
  const dehors = (e) => { if (!box.contains(e.target) && !opener.contains(e.target)) close(); };   // le clic sur le créneau lui-même bascule (voir installBulles)
  const close = () => {
    if (!box.isConnected) return;
    box.remove();
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("pointerdown", dehors, true);
    window.removeEventListener("resize", replacer);
    window.removeEventListener("scroll", replacer, true);
    if (ouverte && ouverte.box === box) ouverte = null;
    retour.focus();
  };
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("pointerdown", dehors, true);
  window.addEventListener("resize", replacer);
  window.addEventListener("scroll", replacer, true);
  placer(box, opener);
  box.focus({ preventScroll: true });
  return { box, close, replacer };
}

function ouvrir(ev, opener) {
  fermer();
  const etat = { phase: cherchable(ev.title) ? "charge" : "ok", courses: [] };   // rien à chercher : inutile d'interroger Moodle
  let rendreLeFocus = true;
  const retour = {   // un clic dehors déplace le focus après le mousedown : on le reprend s'il est tombé sur la page vide
    focus: () => {
      if (!rendreLeFocus) return;
      opener.focus();
      setTimeout(() => { if (document.activeElement === document.body) opener.focus(); }, 0);
    },
  };
  let surface;
  if (matchMedia(MOBILE).matches) {
    const m = openModal({ className: "bulle-feuille", labelledBy: "bulle-titre", html: contenu(ev, etat), opener: retour, onClose: () => { ouverte = null; } });
    m.box.tabIndex = -1;
    m.box.focus({ preventScroll: true });
    surface = { box: m.box, close: m.close, replacer: () => {} };
  } else {
    surface = popover(contenu(ev, etat), opener, retour);
  }
  ouverte = { opener, box: surface.box, close: (rendre = true) => { rendreLeFocus = rendre; surface.close(); } };
  surface.box.addEventListener("click", (e) => {
    if (e.target.closest("[data-bulle-lien]")) ouverte.close(false);   // la navigation déplace le focus vers la page
    else if (e.target.closest("[data-bulle-fermer]")) ouverte.close();
  });
  if (etat.phase !== "charge") return;
  const montrer = (phase, courses = []) => {
    if (!surface.box.isConnected) return;   // fermée entre-temps
    Object.assign(etat, { phase, courses });
    const zone = surface.box.querySelector(".bulle-cours");
    if (zone) zone.innerHTML = zoneCours(ev, etat);
    surface.replacer();
  };
  resources().then((courses) => montrer("ok", courses), () => montrer("erreur"));
}

export function fermer(rendreLeFocus = true) {
  if (ouverte) ouverte.close(rendreLeFocus);
}

export function installBulles() {
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-creneau]");
    if (!b) return;
    const ev = creneau(b.dataset.creneau);
    if (!ev) return;
    if (ouverte && ouverte.opener === b) fermer();   // second clic sur le même créneau : on referme
    else ouvrir(ev, b);
  });
  window.addEventListener("hashchange", () => fermer(false));
}
