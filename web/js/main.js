/* Amphi Buddy : point d'entrée. Démarrage, rafraîchissement chaque minute, écoute des événements.
   Modules ES natifs, aucune dépendance. */
import { appel, assignments, logout, mailsData, reessayer, refreshMe, setForceNext, setStatus, store, toast } from "./core/api.js";
import { $, main } from "./core/dom.js";
import { on } from "./core/events.js";
import { marqueHTML } from "./core/etablissement.js";
import { hydrateIcons } from "./core/icons.js";
import { state } from "./core/state.js";
import { initTheme, syncTheme } from "./core/theme.js";
import { installBulles } from "./components/bulle.js";
import { installMailClicks } from "./components/mail.js";
import { closeModal } from "./core/modal.js";
import { avertirMiseAJour } from "./features/appli/bureau.js";
import { installAdeClicks } from "./features/ade/modale.js";
import { installDepotClicks, reprendreDepot, suspendreDepot } from "./features/depot/panel.js";
import { ouvrirDemandee } from "./features/notebook/entree.js";
import { retourNotebook } from "./features/notebook/reglages.js";
import { newEvals, notesData } from "./features/notes/data.js";
import { showLogin } from "./views/login.js";
import { assistantInterrompu, reprendreAssistant, showAuth } from "./views/setup.js";
import { route } from "./router.js";

const verrouille = () => document.body.classList.contains("locked");   // connexion ou assistant à l'écran

function badges() {
  if (verrouille()) return;   // pas de session : un appel réafficherait le formulaire, vidé
  assignments().then((list) => {
    const now = Date.now() / 1000;
    const n = list.filter((a) => a.status !== "rendu" && a.due && a.due < now + 7 * 86400).length;
    $("#nav-devoirs").textContent = n || "";
  }).catch(() => {});
  if (state.me.sources.notes) {
    notesData().then((d) => {
      const n = d.releve.publie ? newEvals(d.releve, d.panne).size : 0;
      if (location.hash !== "#/notes") $("#nav-notes").textContent = n || "";
    }).catch(() => {});
  }
  mailsData().then((m) => {
    const el = $("#nav-mails");
    el.textContent = m.unread || "";
    el.classList.add("calm");
  }).catch(() => {});
}

function start() {
  document.body.classList.remove("locked");
  $("#brand-name").innerHTML = marqueHTML();   // la marque vient du profil d'établissement (changé par l'assistant)
  Object.keys(store).forEach((k) => delete store[k]);
  setStatus("moodle", "idle");
  if (!state.me.sources.mail) setStatus("mail", "off");
  if (!state.me.sources.notes) setStatus("notes", "off");
  if (!state.me.sources.ade) setStatus("ade", "off");
  syncTheme();
  route();
  badges();
}

// Une fois connecté : reprendre ce qui a été interrompu (assistant, dépôt), sinon afficher le dashboard.
function demarrer() {
  if (assistantInterrompu()) { reprendreAssistant(); return; }
  start();
  reprendreDepot();
  ouvrirDemandee();                 // « Créer mon notebook » avant la connexion à Google
}

// Session expirée : on redemande la connexion. Un dépôt en cours est mis de côté, puis sa fenêtre fermée.
const reconnecter = (montrer) => (message) => {
  const gardes = suspendreDepot();
  montrer(gardes ? `${message} Tes fichiers sont gardés.` : message);
  closeModal();
};

// Les modules signalent un changement ; ici on redessine la page et les pastilles.
on("data-changed", () => { route(); badges(); });
on("auth-required", reconnecter(showAuth));
on("login-required", reconnecter(showLogin));
on("logged-in", demarrer);
on("mise-a-jour", avertirMiseAJour);

hydrateIcons();
installDepotClicks();
installAdeClicks();
installMailClicks();
installBulles();

$("#refresh").addEventListener("click", async () => {
  const b = $("#refresh");
  b.classList.add("spin");
  setForceNext(true);
  try { await route(); badges(); } finally {
    setForceNext(false);
    setTimeout(() => b.classList.remove("spin"), 600);
  }
});

// « Réessayer » (bandeau ou message de panne) : seul le service concerné est redemandé au serveur.
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-reessayer]");
  if (!b) return;
  b.disabled = true;
  reessayer(b.dataset.reessayer, () => { route(); badges(); });
});

// Transition courte, seulement en réponse à une action : changement de vue ou d'onglet (jamais au rafraîchissement).
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const swap = () => { if (!calm.matches) main.animate?.([{ opacity: .35 }, { opacity: 1 }], { duration: 150, easing: "ease-out" }); };
main.addEventListener("click", (e) => { if (e.target.closest(".seg [data-v], .seg [data-mode], .seg [data-group], .chip, .course")) swap(); });

window.addEventListener("hashchange", () => { route(); main.focus({ preventScroll: true }); window.scrollTo({ top: 0 }); swap(); });

// Un bandeau de panne à l'écran doit disparaître quand la pastille redevient « connecté » : la page est redessinée,
// sauf pendant une saisie ou une simulation de notes, qu'elle effacerait.
const panneAffichee = () => !!main.querySelector("[data-reessayer]")
  && !main.querySelector('#n-sim[aria-pressed="true"]') && !document.activeElement?.matches?.("input, select");

// Rafraîchit l'affichage chaque minute (ligne « maintenant », comptes à rebours).
setInterval(() => {
  if (document.hidden || verrouille()) return;
  const key = location.hash.replace(/^#\/?/, "");
  if (key === "" || key === "planning" || key === "devoirs" || panneAffichee()) route();
  badges();
}, 60000);

initTheme();
$("#logout").addEventListener("click", logout);

// Retour de la page Microsoft : /?outlook=ok, ou la raison du refus (affichée par le formulaire de connexion).
async function retourOutlook() {
  const code = new URLSearchParams(location.search).get("outlook");
  if (!code) return;
  history.replaceState(null, "", location.pathname + location.hash);
  if (code === "ok") { toast("Outlook connecté"); return; }
  state.mailRetour = await appel(`/api/mail/retour?code=${encodeURIComponent(code)}`).then((r) => r.json()).then((d) => d.message, () => "");
}

(async function init() {
  await refreshMe();
  $("#brand-name").innerHTML = marqueHTML();
  syncTheme();
  if (state.me.demo && !state.me.setup && state.me.loggedIn) $("#logout").hidden = true;
  await retourOutlook();
  await retourNotebook();
  if (!state.me.loggedIn) {
    showAuth(state.mailRetour || state.notebook?.message || "");
    state.mailRetour = "";
    state.notebook = null;
    return;
  }
  demarrer();
})();
