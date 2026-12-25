/* Vue : préparer un DS (#/ds?cours=…&debut=…). Quand, quoi réviser, et ce que la note peut changer.
   Chaque bloc attend son service et tombe en panne seul. L'adresse donne le cours et la date : les documents et l'enjeu
   s'affichent même si l'emploi du temps ne répond pas. */
import { errorBox, planning, resources, skel } from "../core/api.js";
import { courseFor, lienRessources } from "../core/cours.js";
import { cap, hm, iso, longDay, relDay } from "../core/dates.js";
import { $, esc, main } from "../core/dom.js";
import { dsTitle, echeance, lireLienDS, seancesRestantes, tranches, trouverDS, urgence } from "../core/ds.js";
import { emit } from "../core/events.js";
import { icon } from "../core/icons.js";
import { subjTag, subjectOf } from "../core/subjects.js";
import { bandeau } from "../components/panne.js";
import { afficherDocuments, notesHTML } from "../features/ds/blocs.js";
import { brancherCurseur, enjeuHTML } from "../features/ds/curseur.js";
import { preparerEnjeu } from "../features/ds/enjeu.js";
import { boutonNotebook } from "../features/notebook/entree.js";
import { bindNotesLogin, notesData, notesLoginForm } from "../features/notes/data.js";
import { ouvrirRevision } from "../features/reviser/modale.js";

// Ce que l'étudiant a réglé sur la page : gardé quand elle est redessinée, oublié quand il change de DS.
// ds : le créneau de l'emploi du temps, une fois connu.
let page = { cle: "", note: 10, ouverts: {}, ds: null };
let minuterie = 0;
const MONTREES = 3;   // séances citées avant « puis N autres »

function message(titre, texte, avant = "") {
  main.innerHTML = `<header class="head"><div><h1>${titre}</h1><p>${texte}</p></div></header>${avant}
    <p><a class="btn primary" href="#/revision">Retour à Révision</a></p>`;
}
const passe = () => message("Ce DS est passé", "Ta note apparaîtra dans la page Notes quand elle sera publiée.");
const introuvable = (avant) => message("DS introuvable", "Il n'est plus dans ton emploi du temps à cette heure : il a peut-être été déplacé ou annulé.", avant);

function seancesTexte(evs, ds, now) {
  const s = seancesRestantes(evs, ds, now);
  if (!s) return "";
  if (!s.length) return "Plus de séance de ce cours avant le DS.";
  const dit = s.slice(0, MONTREES).map((e) => `${e.type === "Autre" ? "cours" : e.type} ${relDay(e.s)} à ${hm(e.s)}`).join(", ");
  const reste = s.length - MONTREES;
  return `Encore ${s.length} séance${s.length > 1 ? "s" : ""} : ${dit}${reste > 0 ? `, puis ${reste} autre${reste > 1 ? "s" : ""}` : ""}.`;
}

function teteHTML(ds, now, seances) {
  const titre = dsTitle(ds.title), sujet = subjectOf(titre);
  return `<div class="ds-titre"><div>
      <p class="ds-mat">${subjTag(sujet, sujet.name || "DS")}</p><h1>${esc(titre)}</h1>
      <p>${esc(longDay(ds.s))}, ${hm(ds.s)}${ds.e ? ` – ${hm(ds.e)}` : ""}${ds.room ? ` · ${esc(ds.room)}` : ""}</p></div>
    <p class="ds-rebours ${urgence(ds, now)}" id="ds-rebours">${esc(cap(echeance(ds, now)))}</p></div>
    <p class="ds-seances" id="ds-seances">${esc(seances)}</p>`;
}

function chargerTete(box, demande, reponse) {
  box.innerHTML = teteHTML(trouverDS(null, demande, new Date()).ds, new Date(), "");   // tout de suite, d'après l'adresse
  reponse.then((listes) => {
    if (!box.isConnected) return;
    const evs = listes.flat(), alerte = bandeau("ade", listes.find((l) => l.panne)?.panne);
    const { etat, ds } = trouverDS(evs, demande, new Date());
    if (etat === "passe") { passe(); return; }
    if (etat === "introuvable") { introuvable(alerte); return; }
    page.ds = ds;
    box.innerHTML = alerte + teteHTML(ds, new Date(), seancesTexte(evs, ds, new Date()));
    minuterie = setInterval(() => {   // seulement ces deux textes : le reste de la page ne bouge pas
      if (!box.isConnected) { clearInterval(minuterie); return; }
      const now = new Date();
      if (ds.e <= now) { clearInterval(minuterie); passe(); return; }
      $("#ds-rebours", box).textContent = cap(echeance(ds, now));
      $("#ds-seances", box).textContent = seancesTexte(evs, ds, now);
    }, 30000);
  }).catch((e) => { if (box.isConnected) box.insertAdjacentHTML("beforeend", errorBox(e, "Emploi du temps")); });
}

function chargerDocuments(box, lien, cours, reponse) {
  reponse.then((courses) => {
    if (!box.isConnected) return;
    const alerte = bandeau("moodle", courses.panne), course = courseFor(courses, cours);
    if (!course) { box.innerHTML = `${alerte}<div class="empty">Aucun cours Moodle associé à ce DS.</div>`; return; }
    lien.innerHTML = `<a href="${esc(lienRessources(course, cours))}">Ressources du cours</a>`;
    afficherDocuments(box, course, alerte, page.ouverts);
  }).catch((e) => { if (box.isConnected) box.innerHTML = errorBox(e, "Moodle"); });
}

// L'enjeu et les notes viennent du même service : sa panne (ou son mot de passe) n'est montrée qu'une fois, dans l'enjeu.
function chargerNotes(enjeu, notes, demande, reponse) {
  reponse.then((d) => {
    if (!enjeu.isConnected) return;
    const p = preparerEnjeu(d.releve, demande.cours, iso(demande.debut));
    enjeu.innerHTML = bandeau("notes", d.panne) + enjeuHTML(p, page.note);
    brancherCurseur(enjeu, p, page);
    notes.innerHTML = notesHTML(d.releve, demande.cours);
  }).catch((e) => {
    if (!enjeu.isConnected) return;
    const mdp = e.code === "notes_login_required";
    enjeu.innerHTML = mdp ? notesLoginForm() : errorBox(e, "Notes");
    if (mdp) bindNotesLogin(enjeu, () => emit("data-changed", "notes"));
    notes.innerHTML = `<div class="empty">Tes notes s'afficheront ici ${mdp ? "une fois ton mot de passe saisi" : "quand le service répondra"}.</div>`;
  });
}

export function viewDS() {
  clearInterval(minuterie);
  const demande = lireLienDS(location.hash), now = new Date();
  if (!demande) { introuvable(); return; }
  if (trouverDS(null, demande, now).etat === "passe") { passe(); return; }
  const cle = `${demande.cours}|${+demande.debut}`;
  if (page.cle !== cle) page = { cle, note: 10, ouverts: {}, ds: null };

  // Les requêtes partent ensemble, tout de suite : « Actualiser » et « Réessayer » ne forcent que celles-là.
  const emploi = Promise.all(tranches(demande.debut, now).map(([de, a]) => planning(de, a)));
  const documents = resources(), releve = notesData();

  const bloc = (id, titre, lien = "", avant = "") => `<section class="ds-bloc" aria-labelledby="ds-t-${id}"><div class="h2"><h2 id="ds-t-${id}">${titre}</h2>${lien}</div>${avant}<div id="ds-${id}">${skel(4)}</div></section>`;
  main.innerHTML = `<div class="ds-page">
    <a class="btn ghost ds-retour" href="#/revision">${icon("left")}Révision</a>
    <header id="ds-tete"></header>
    <div class="ds-cols">
      ${bloc("docs", "À réviser", '<span id="ds-lien"></span>', '<div class="ds-ia"><span id="ds-nb"></span><button class="btn primary" type="button" id="ds-ia">Réviser avec mon IA</button></div>')}
      <div>${bloc("enjeu", "L'enjeu")}${bloc("notes", "Tes notes dans cette matière", '<a href="#/notes">Relevé</a>')}</div>
    </div></div>`;
  chargerTete($("#ds-tete"), demande, emploi);
  chargerDocuments($("#ds-docs"), $("#ds-lien"), demande.cours, documents);
  chargerNotes($("#ds-enjeu"), $("#ds-notes"), demande, releve);
  // Toujours là, même si Moodle ou l'emploi du temps ne répond pas : la consigne seule reste utile.
  const creneau = () => page.ds || trouverDS(null, demande, now).ds;
  const ia = $("#ds-ia"), carnet = $("#ds-nb");
  ia.addEventListener("click", () => ouvrirRevision({ ds: creneau(), cours: demande.cours, documents, releve }));
  // La matière a un notebook : il passe devant, et ce bouton-ci devient secondaire.
  documents.then((courses) => {
    const course = courseFor(courses, demande.cours);
    if (course && carnet.isConnected) boutonNotebook(carnet, course, { ds: creneau, principal: (oui) => ia.classList.toggle("primary", oui) });
  }).catch(() => {});
}
