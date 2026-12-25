/* Partir chez Google. Toutes les entrées passent par ici : avec l'identifiant commun (version d'essai), une fenêtre dit
   d'abord ce que Google va afficher. Avec l'identifiant personnel, on part directement. */
import { openModal } from "../../core/modal.js";
import { state } from "../../core/state.js";
import { connecter as partir } from "./donnees.js";

const HTML = `<header class="modal-head"><div><h2 id="nbk-avant-titre" tabindex="-1">Connecter Google</h2></div></header>
  <div class="modal-form nbk-avant-texte"><p><strong>Prends ton compte Google personnel, pas celui de la fac.</strong></p>
    <p>Google va t'avertir qu'il n'a pas validé Amphi Buddy : c'est normal pendant l'essai. Continue seulement si l'appli vient directement de la personne qui la développe.</p>
    <p>L'accès demandé par Google couvre tous tes notebooks. Amphi Buddy n'utilise que ceux qu'il crée.</p>
    <p>Si Google refuse l'accès, ton adresse n'est pas encore dans la liste d'essai : demande à être ajouté.</p></div>
  <footer class="modal-foot"><button class="btn" type="button" data-nbk="fermer">Annuler</button>
    <button class="btn primary" type="button" data-nbk="continuer">Continuer vers Google</button></footer>`;
let ouverte = null;

// Résout true sur « Continuer » ; false sur « Annuler », Échap ou un clic sur le fond.
function prevenir(ouvrir) {
  if (ouverte?.isConnected) return Promise.resolve(false);
  return new Promise((repondre) => {
    let oui = false;
    const { box, close } = ouvrir({ id: "notebook-avant", className: "confirm nbk-avant", labelledBy: "nbk-avant-titre",
      html: HTML, onClose: () => repondre(oui) });
    ouverte = box;
    box.addEventListener("click", (e) => {
      const action = e.target.closest("[data-nbk]")?.dataset.nbk;
      if (!action) return;
      oui = action === "continuer";
      close();
    });
    box.querySelector("#nbk-avant-titre").focus();
  });
}

// `retour`, `matiere` : voir donnees.connecter. Rien n'est demandé ni gardé tant qu'on n'a pas continué.
export async function connecter(retour, matiere, ouvrir = openModal) {
  if (state.me?.notebook?.commun && !(await prevenir(ouvrir))) return;
  await partir(retour, matiere);
}
