/* « Réviser dans mon notebook » : la consigne à coller dans Gemini Notebook, pour une matière et, s'il y en a un, un DS.
   L'application n'y pose aucune question : elle copie la consigne, puis ouvre le notebook. */
import { longDay } from "../../core/dates.js";
import { copier as copierTexte, esc } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { openModal } from "../../core/modal.js";
import { TYPES, construireConsigne, sansGroupe } from "../reviser/consignes.js";
import { COPIE_REFUSEE } from "../reviser/vues.js";
import { connu, lire } from "./donnees.js";
import { ouvrirCarnet } from "./vues.js";

const COPIEE = "Consigne copiée. Colle-la dans ton notebook avec Ctrl+V.";
const ouvrirOnglet = (adresse) => window.open(adresse, "_blank", "noopener,noreferrer");
let ouverte = null;

const fenetreHTML = (cours, ds, lien) => `<header class="modal-head"><div><h2 id="nbkr-titre">Réviser dans mon notebook</h2>
    <p>${esc(sansGroupe(cours.name))}${ds ? ` · ${esc(longDay(ds.s))}` : ""}</p></div>
  <button class="btn icon" type="button" data-nbk="fermer" aria-label="Fermer">${icon("close")}</button></header>
  <div class="modal-form"><fieldset><legend>Je veux</legend>
    <div class="rev-types">${TYPES.map(([t, nom]) => `<label><input type="radio" name="nbkr-type" value="${t}"${t === "quiz" ? " checked" : ""}> ${nom}</label>`).join("")}</div>
    <label class="rev-notion" id="nbkr-notion" hidden>Quelle notion ?<input class="inp" type="text" id="nbkr-champ" maxlength="200" autocomplete="off"></label></fieldset>
    <label class="rev-label" for="nbkr-consigne">Consigne</label><textarea class="inp nbk-consigne" id="nbkr-consigne" spellcheck="false" autocomplete="off"></textarea>
    <p class="rev-petit rev-modifiee" id="nbkr-modifiee" hidden>Tu l'as modifiée : elle ne suit plus tes choix.<button class="btn ghost" type="button" data-nbk="refaire">La refaire</button></p></div>
  <footer class="modal-foot"><p class="rev-petit nbk-compte" id="nbkr-etat" role="status"></p><span id="nbkr-lien" hidden>${ouvrirCarnet(lien)}</span>
    <button class="btn" type="button" data-nbk="fermer">Fermer</button>
    <button class="btn primary" type="button" id="nbkr-copier" data-nbk="copier">Copier et ouvrir mon notebook</button></footer>`;

/* cours : la matière Moodle ; ds : { title, s, e } du créneau, ou rien (la consigne ne parle alors d'aucun DS). */
export async function ouvrirRevisionNotebook(cours, { ds = null, ouvrir = openModal, copier = copierTexte, onglet = ouvrirOnglet, fermee } = {}) {
  const d = connu(cours.id) || await lire(cours.id);
  if (!d?.lien || ouverte?.isConnected) return;
  const st = { type: "quiz", notion: "", modifiee: false };
  const { box, close } = ouvrir({ id: "notebook-reviser", className: "nbk nbkr", labelledBy: "nbkr-titre", html: fenetreHTML(cours, ds, d.lien), onClose: fermee });
  ouverte = box;
  const zone = (selecteur) => box.querySelector(selecteur);
  const consigne = () => construireConsigne({
    type: st.type, matiere: cours.name, titre: ds?.title, debut: ds?.s, fin: ds?.e, notion: st.notion, support: "notebook",
    // Modifié : l'ancienne version est toujours dans le notebook.
    documents: d.documents.filter((x) => x.etat === "envoye" || x.etat === "modifie").map((x) => ({ annales: x.cat === "Examen" })),
  });

  // La consigne suit les choix, jusqu'à ce que l'étudiant y touche : son texte n'est jamais remplacé sans qu'il le demande.
  function suivre() {
    if (!st.modifiee) zone("#nbkr-consigne").value = consigne();
    zone("#nbkr-modifiee").hidden = !st.modifiee;
    zone("#nbkr-notion").hidden = st.type !== "explique";
    zone("#nbkr-etat").textContent = "";      // ce qui vient d'être copié n'est plus ce qui est affiché
  }

  // La copie finit AVANT l'ouverture de l'onglet : dans l'autre ordre, le navigateur la refuse.
  async function copierPuisOuvrir() {
    const ok = await copier(zone("#nbkr-consigne").value);
    if (!box.isConnected) return;
    zone("#nbkr-lien").hidden = false;                    // toujours là : on ne peut pas savoir si l'onglet a été bloqué
    zone("#nbkr-etat").textContent = ok ? COPIEE : COPIE_REFUSEE;
    if (ok) { onglet(d.lien); return; }
    zone("#nbkr-consigne").focus();
    zone("#nbkr-consigne").select();
  }

  const ACTIONS = {
    fermer: () => close(),
    copier: copierPuisOuvrir,
    refaire: () => { st.modifiee = false; suivre(); zone("#nbkr-consigne").focus(); },
  };
  box.addEventListener("click", (e) => ACTIONS[e.target.closest("[data-nbk]")?.dataset.nbk]?.());
  box.addEventListener("input", ({ target: t }) => {
    if (t.id === "nbkr-consigne") st.modifiee = t.value !== consigne();
    else if (t.name === "nbkr-type") st.type = t.value;
    else if (t.id === "nbkr-champ") st.notion = t.value;
    else return;
    suivre();
  });
  suivre();
  zone("input[name=nbkr-type]").focus();
}
