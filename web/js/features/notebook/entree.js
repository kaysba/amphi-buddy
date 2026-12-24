/* La ligne « Gemini Notebook » sous le titre d'une matière, dans Ressources. Rien sans identifiant Google enregistré. */
import { toast } from "../../core/api.js";
import { lienRessources } from "../../core/cours.js";
import { emit } from "../../core/events.js";
import { state } from "../../core/state.js";
import { GARDE, connecter, connu, lire, perdu, relire, surChangement, verifier } from "./donnees.js";
import { ouvrirEnvoi } from "./modale.js";
import { ligneHTML } from "./vues.js";

// La ligne a pu être redessinée pendant que la fenêtre était ouverte : le bouton d'origine n'existe plus.
function refocaliser(action) {
  if (document.activeElement && document.activeElement !== document.body) return;
  (document.querySelector(`#res-nb [data-nbk="${action}"]`) || document.querySelector("#res-nb [data-nbk], #res-nb a"))?.focus();
}

export function ligneNotebook(zone, cours, { delai = GARDE } = {}) {
  if (!state.me?.notebook || !zone) return;
  let affiche = "", minuteur;
  const dessiner = () => {
    if (!zone.isConnected) return;
    const d = connu(cours.id);
    const html = d ? ligneHTML(d, cours.id, { perdu: perdu(cours.id), message: state.notebook?.message }) : "";
    if (html !== affiche) zone.innerHTML = affiche = html;
    clearTimeout(minuteur);
    // Fenêtre fermée pendant un envoi : la ligne se relit de temps en temps, tant qu'elle est à l'écran.
    if (d?.envoi?.etat === "en_cours" && d.envoi.cours === cours.id) minuteur = setTimeout(rafraichir, delai);
  };
  const rafraichir = () => { if (zone.isConnected) relire(cours.id).then(dessiner, () => {}); };

  zone.addEventListener("click", (e) => {
    const action = e.target.closest("[data-nbk]")?.dataset.nbk;
    if (!action) return;
    // Le lien s'ouvre comme un lien. La ligne « à jour » n'a que lui : c'est là qu'on apprend qu'un notebook a disparu.
    if (action === "ouvrir") { verifier(cours.id).catch(() => {}); return; }
    if (action !== "connecter") { ouvrirEnvoi(cours, { fermee: () => refocaliser(action) }); return; }
    connecter(lienRessources(cours, "")).catch((err) => {
      if (err.code === "login_required") emit("auth-required", "Ta session a expiré. Reconnecte-toi.");
      toast(err.message, 8000);
    });
  });
  surChangement((id) => { if (id === cours.id) dessiner(); });
  dessiner();                                           // déjà connue : la recherche redessine la page sans rien redemander
  lire(cours.id).then(dessiner);
}
