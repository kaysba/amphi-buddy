/* Ce que la page montre du notebook d'une matière : la ligne sous le titre dans Ressources, le bouton de la page d'un DS.
   Affiché tout de suite d'après le suivi, puis vérifié chez Google en arrière-plan. Rien sans identifiant Google enregistré. */
import { toast } from "../../core/api.js";
import { lienRessources } from "../../core/cours.js";
import { emit } from "../../core/events.js";
import { state } from "../../core/state.js";
import { GARDE, aVoir, attente, connecter, connu, controler, envoyerSeul, lire, perdu, reglages, relire, surChangement } from "./donnees.js";
import { ouvrirEnvoi, recreer } from "./modale.js";
import { ouvrirRevisionNotebook } from "./reviser.js";
import { dsHTML, ligneHTML } from "./vues.js";

const ENSEMBLE = 100;      // ms : « focus » et « visibilitychange » arrivent ensemble, une seule vérification
let ecran = null;          // ce qui est affiché : { id, zone, verifier }
let ecoute = false, report, dernierRetour = 0;

const rien = () => {};     // Google ou l'appli ne répond pas : la page reste comme elle était
const visible = () => !document.hidden && !document.body.classList?.contains("locked") && ecran?.zone.isConnected;

// Vérifie ce qui est à l'écran ; trop tôt, une seule vérification est remise à plus tard.
function revoir() {
  clearTimeout(report);
  if (!visible()) return;
  const reste = attente(ecran.id);
  if (reste) report = setTimeout(revoir, reste); else ecran.verifier();
}

// Retour sur l'onglet : c'est le moment où l'on vient de supprimer un notebook chez Google.
function retour() {
  if (!visible() || Date.now() - dernierRetour < ENSEMBLE) return;
  dernierRetour = Date.now();
  revoir();
}

function ecouter() {       // un seul écouteur, posé la première fois, quel que soit le nombre de redessins
  if (ecoute) return;
  ecoute = true;
  document.addEventListener("visibilitychange", retour);
  globalThis.addEventListener("focus", retour);
}

/* Le bouton d'origine a disparu avec le redessin : le même s'il est revenu, sinon le premier de la zone, et si elle est
   vide (page DS après un notebook oublié), le bouton voisin. */
function viser(zone, action) {
  ((action && zone?.querySelector?.(`[data-nbk="${action}"]`)) || zone?.querySelector?.("[data-nbk], a")
    || zone?.parentElement?.querySelector("button, a"))?.focus();
}

// La page a pu être redessinée pendant que la fenêtre était ouverte.
function refocaliser(action) {
  if (!document.activeElement || document.activeElement === document.body) viser(ecran?.zone, action);
}

function signaler(e) {
  if (e.code === "login_required") emit("auth-required", "Ta session a expiré. Reconnecte-toi.");
  toast(e.message, 8000);
}

async function toutSeul(id) {
  const envoi = await envoyerSeul(id);
  if (envoi) toast(`Envoi de ${envoi.total} ${envoi.total > 1 ? "nouveaux documents" : "nouveau document"}`);
}

/* `zone` montre `rendre(donnees)`. `arrivee` : on vient d'ouvrir la matière (pas une recherche ni un filtre) : c'est là qu'on
   vérifie chez Google et que part l'envoi automatique. */
function brancher(zone, cours, { rendre, apres, arrivee = true, delai = GARDE, ds, ouvrir, confirmer }) {
  let affiche = "", minuteur;
  const dessiner = () => {
    if (!zone.isConnected) return;
    const d = connu(cours.id), html = d ? rendre(d) : "";
    if (html !== affiche) {
      const dedans = zone.contains?.(document.activeElement), action = dedans ? document.activeElement.dataset.nbk : "";
      zone.innerHTML = affiche = html;
      if (dedans) viser(zone, action);
    }
    apres?.(html);
    clearTimeout(minuteur);
    // Fenêtre fermée pendant un envoi : la ligne se relit de temps en temps, tant qu'elle est à l'écran.
    if (d?.envoi?.etat === "en_cours" && d.envoi.cours === cours.id)
      minuteur = setTimeout(rafraichir, aVoir.get(cours.id) === "auto" ? Math.min(delai, reglages.suiviAuto) : delai);
  };
  const rafraichir = () => { if (zone.isConnected) relire(cours.id).then(dessiner, rien); };
  const verifier = () => controler(cours.id).then(dessiner, rien);
  const fenetre = (action) => ouvrirEnvoi(cours, { ouvrir, confirmer, fermee: () => refocaliser(action) });

  zone.addEventListener("click", (e) => {
    const action = e.target.closest("[data-nbk]")?.dataset.nbk;
    if (!action) return;
    if (action === "connecter") connecter(lienRessources(cours, "")).catch(signaler);
    else if (action === "reviser") ouvrirRevisionNotebook(cours, { ds: ds?.(), ouvrir }).catch(signaler);
    else if (action === "nouveau") recreer(cours.id, confirmer).then((oui) => oui && fenetre("voir"), signaler);
    else fenetre(action);
  });
  surChangement((id) => { if (id === cours.id) dessiner(); });
  ecran = { id: cours.id, zone, verifier };
  ecouter();
  dessiner();                                           // déjà connue : la recherche redessine la page sans rien redemander
  lire(cours.id).then(dessiner).then(async () => {
    if (!arrivee) return;
    await verifier();
    await toutSeul(cours.id);
  }).catch(rien);
}

export function ligneNotebook(zone, cours, options = {}) {
  if (!state.me?.notebook || !zone) return;
  brancher(zone, cours, { ...options, rendre: (d) => ligneHTML(d, cours.id, { perdu: perdu(cours.id), message: state.notebook?.message }) });
}

/* Page d'un DS. `ds()` : le créneau ; `principal(oui)` : « Réviser avec mon IA » reste-t-il le bouton principal ? */
export function boutonNotebook(zone, cours, { principal, ...options } = {}) {
  if (!state.me?.notebook || !zone) return;
  brancher(zone, cours, { ...options, rendre: (d) => dsHTML(d, cours.id, { perdu: perdu(cours.id) }),
    apres: (html) => principal?.(!html.includes('data-nbk="reviser"')) });
}
