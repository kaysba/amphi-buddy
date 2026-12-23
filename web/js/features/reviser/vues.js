/* « Réviser avec mon IA » : les deux écrans de la fenêtre, choix puis résultat (HTML seulement, les clics sont dans modale.js). */
import { errorBox, skel } from "../../core/api.js";
import { longDay } from "../../core/dates.js";
import { esc } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { TYPES, sansGroupe } from "./consignes.js";
import { CONSEILLES, taille } from "./documents.js";

// Pages d'accueil seulement : rien n'est transmis dans l'adresse, et noreferrer tait même d'où l'on vient.
const IAS = [["ChatGPT", "https://chatgpt.com/"], ["Claude", "https://claude.ai/"], ["Gemini", "https://gemini.google.com/"], ["Le Chat", "https://chat.mistral.ai/"]];
const RAPPEL = '<p class="rev-petit">L\'IA peut se tromper : vérifie avec ton cours. Ces documents appartiennent à tes profs, ne les publie pas.</p>';
const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;

const tete = (st) => `<header class="modal-head"><div><h2 id="rev-titre">Réviser avec mon IA</h2><p>${esc(sansGroupe(st.matiere))} · ${esc(longDay(st.ds.s))}</p></div>
  <button class="btn icon" type="button" data-rev="fermer" aria-label="Fermer">${icon("close")}</button></header>`;
const consigne = (st) => `<textarea class="inp" id="rev-consigne" spellcheck="false" autocomplete="off">${esc(st.texte)}</textarea>`;

/* ── Choix ─────────────────────────────────────────────── */
export function choixHTML(st) {
  return `${tete(st)}<div class="modal-form"><fieldset class="rev-corps" id="rev-corps"${st.occupe ? " disabled" : ""}><legend class="sr">Préparer la séance</legend>
    <div class="rev-col">
      <fieldset><legend>Je veux</legend>
        <div class="rev-types">${TYPES.map(([t, nom]) => `<label><input type="radio" name="rev-type" value="${t}"${t === st.type ? " checked" : ""}> ${nom}</label>`).join("")}</div>
        <label class="rev-notion" id="rev-notion"${st.type === "explique" ? "" : " hidden"}>Quelle notion ?<input class="inp" type="text" maxlength="200" autocomplete="off" value="${esc(st.notion)}"></label></fieldset>
      <fieldset><legend>Avec ces documents</legend><p class="rev-petit" id="rev-compte" role="status"></p><div id="rev-docs">${documentsHTML(st)}</div></fieldset>
    </div>
    <div class="rev-col">
      <label class="rev-label" for="rev-consigne">Consigne</label>${consigne(st)}
      <p class="rev-petit rev-modifiee" id="rev-modifiee" hidden>Tu l'as modifiée : elle ne suit plus tes choix.<button class="btn ghost" type="button" data-rev="refaire">La refaire</button></p>
      <label class="rev-case"><input type="checkbox" id="rev-notes"${st.avecNotes ? " checked" : ""}${st.notes.length ? "" : " disabled"}><span>Ajouter mes notes dans cette matière<span class="rev-petit" id="rev-notes-info">${esc(st.notesInfo)}</span></span></label>
      ${RAPPEL}
    </div></fieldset></div>
  <div class="err rev-erreur" id="rev-erreur" role="alert" hidden></div>
  <footer class="modal-foot"><p class="rev-petit rev-avance" id="rev-avance" role="status"></p><button class="btn" type="button" data-rev="fermer">Annuler</button>
    <button class="btn primary" type="button" data-rev="preparer"${st.propositions ? "" : " disabled"}>Préparer</button></footer>`;
}

function ligne(l, coches) {
  const infos = l.raison || [l.nom.includes(".") ? l.nom.split(".").pop().toLowerCase() : "", l.taille ? taille(l.taille) : "", l.dossier ? `dossier ${l.dossier}` : ""].filter(Boolean).join(" · ");
  return `<label class="rev-doc${l.raison ? " off" : ""}"><input type="checkbox" data-cle="${l.cle}"${l.raison ? " disabled" : coches.has(l.cle) ? " checked" : ""}>
    <span>${esc(l.titre)}<span class="rev-petit">${esc(infos)}</span></span></label>`;
}

export function documentsHTML(st) {
  if (st.panne) return `${errorBox({ code: st.panne.code, message: st.panne.message }, "Moodle")}<p class="rev-petit">Tu peux quand même utiliser la consigne, sans document.</p>`;
  if (!st.propositions) return skel(3);
  if (!st.propositions.length) return '<div class="empty">Pas de document sur Moodle pour ce cours.</div>';
  return `<div class="rev-docs">${st.propositions.map((g) => `<h3>${g.label}</h3>${g.items.map((l) => ligne(l, st.choix)).join("")}`).join("")}</div>`;
}

export function compteTexte(st) {
  const n = st.choix.size;
  if (!st.propositions || !st.propositions.length) return "";
  if (!n) return "Aucun document choisi : la consigne seule reste utilisable.";
  return `${pluriel(n, "fichier")} choisi${n > 1 ? "s" : ""}.${n > CONSEILLES ? ` ChatGPT gratuit accepte environ ${CONSEILLES} fichiers par jour.` : ""}`;
}

/* ── Résultat ──────────────────────────────────────────── */
export const COPIE_REFUSEE = "Ton navigateur a refusé la copie : la consigne est sélectionnée, fais Ctrl+C (⌘C sur Mac).";
export function dossierHTML(d) {
  if (d.ouvert) return "Le dossier est ouvert, peut-être derrière cette fenêtre.";
  return d.chemin ? `Le dossier ne s'est pas ouvert tout seul. Il est ici : <code>${esc(d.chemin)}</code>` : esc(d.erreur || "Le dossier ne s'est pas ouvert.");
}

function manquantsHTML(r) {
  const manquants = r.fichiers.filter((f) => !f.final);
  if (r.panne) return `${errorBox({ code: r.panne.code, message: r.panne.message }, "Moodle")}<p class="rev-petit">La consigne reste utilisable : ajoute tes documents toi-même, ou reviens en arrière pour réessayer.</p>`;
  if (!manquants.length) return "";
  return `<div class="err"><b>Il manque ${manquants.length} document${manquants.length > 1 ? "s" : ""} sur ${r.fichiers.length}</b>
    <ul>${manquants.map((f) => `<li>${esc(f.nom)} : ${esc(f.raison)}</li>`).join("")}</ul>La consigne ne ${manquants.length > 1 ? "les" : "le"} cite plus.</div>`;
}

export function resultatHTML(st) {
  const r = st.resultat, recus = r.fichiers.filter((f) => f.final);
  return `${tete(st)}<div class="modal-form"><div class="rev-corps">
    <div class="rev-col">
      <h3 class="rev-suite" id="rev-suite" tabindex="-1">${recus.length ? "Glisse ces fichiers dans ton IA et colle la consigne" : "Colle la consigne dans ton IA"}</h3>
      ${recus.length ? `<ul class="rev-fichiers">${recus.map((f) => `<li>${icon("check")}<span>${esc(f.final)}</span></li>`).join("")}</ul>` : ""}
      <p class="rev-etat" id="rev-etat" role="status">${r.copie ? "Consigne copiée." : COPIE_REFUSEE}${r.dossier ? ` ${dossierHTML(r.dossier)}` : ""}</p>
      ${manquantsHTML(r)}
      <div class="rev-ias">${IAS.map(([nom, url]) => `<a class="btn" href="${url}" target="_blank" rel="noopener noreferrer">${icon("external")}${nom}</a>`).join("")}</div>
      ${RAPPEL}
    </div>
    <div class="rev-col"><label class="rev-label" for="rev-consigne">Consigne</label>${consigne(st)}</div></div></div>
  <footer class="modal-foot"><button class="btn ghost rev-retour" type="button" data-rev="retour">${icon("left")}Retour</button>
    ${r.dossier ? '<button class="btn" type="button" data-rev="rouvrir">Rouvrir le dossier</button>' : ""}
    <button class="btn primary" type="button" data-rev="copier">Copier la consigne</button></footer>`;
}
