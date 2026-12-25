/* Application de bureau : version, raccourci, arrêt depuis la page, et la page « Amphi Buddy est arrêté ».
   Les deux routes (POST /api/quit, /api/raccourci) ne répondent qu'à la page elle-même (en-tête Origin). */
import { MIS_A_JOUR, postJSON, toast } from "../../core/api.js";
import { esc } from "../../core/dom.js";
import { marqueHTML } from "../../core/etablissement.js";
import { closeModal, confirmModal } from "../../core/modal.js";

// Le logo de la page « arrêté » : sous 760 px le menu est masqué et ne l'a pas chargé, et le serveur sera éteint.
const logo = typeof Image === "function" ? new Image() : null;
if (logo) logo.src = "/img/logo.png";

// Section « Application » des Réglages. `app` vient de /api/me.
export const sectionApplication = (app) => `
  <section class="panel set-sec" aria-labelledby="set-app"><h2 id="set-app">Application</h2>
    <div class="set-row"><span class="set-label">Version</span><span class="set-val">Amphi Buddy ${esc(app.version)}</span></div>
    ${app.raccourci ? `<div class="set-row top"><span class="set-label">Raccourci</span><span class="set-val col">
      <span><button class="btn" type="button" id="app-raccourci">Créer un raccourci sur le bureau</button></span>
      <span class="set-help">Ajoute aussi Amphi Buddy au menu des applications.</span></span></div>` : ""}
    <div class="set-row top"><span class="set-label">Arrêt</span><span class="set-val col">
      <span><button class="btn" type="button" id="app-quitter">Quitter Amphi Buddy</button></span>
      <span class="set-help">Arrête le programme sur cet ordinateur. Pour le réutiliser, relance-le.</span></span></div>
  </section>`;

export function pageArret() {
  closeModal();
  document.body.classList.remove("locked");
  document.body.classList.add("stopped");
  document.body.insertAdjacentHTML("beforeend", `<main class="stopped-page" role="status" tabindex="-1">
    <div class="brand"><span class="brand-mark" aria-hidden="true"></span><span translate="no">${marqueHTML()}</span></div>
    <h1>Amphi Buddy est arrêté</h1>
    <p>Tu peux fermer cet onglet.</p>
    <p class="note">Pour le relancer, ouvre-le depuis ton bureau ou ton menu des applications.</p></main>`);
  document.querySelector(".stopped-page").focus();
  document.title = "Amphi Buddy est arrêté";
}

export async function quitter() {
  if (!await confirmModal({ title: "Quitter Amphi Buddy ?", text: "Le programme s'arrête sur cet ordinateur. Il faudra le relancer pour le réutiliser.", ok: "Quitter" })) return;
  try {
    await postJSON("/api/quit", {});
  } catch (e) {
    if (!(e instanceof TypeError)) { toast(e.message); return; }   // TypeError : le serveur s'est déjà arrêté, c'est le but
  }
  pageArret();
}

// Le serveur ne connaît pas une route que la page appelle : il a démarré avant la mise à jour. Bandeau unique, qui reste.
export function avertirMiseAJour() {
  if (document.querySelector(".perime")) return;
  document.body.insertAdjacentHTML("beforeend", `<div class="perime" role="alert"><span>${esc(MIS_A_JOUR)}</span>
    <button class="btn" type="button">Quitter</button></div>`);
  document.querySelector(".perime").querySelector("button").addEventListener("click", quitter);
}

async function creerRaccourci(bouton) {
  bouton.disabled = true;
  try {
    await postJSON("/api/raccourci", {});
    toast("Raccourci créé sur le bureau et dans le menu des applications.");
  } catch (e) { toast(e.message); }
  bouton.disabled = false;
}

export function bindApplication(root) {
  root.querySelector("#app-quitter")?.addEventListener("click", quitter);
  const r = root.querySelector("#app-raccourci");
  if (r) r.addEventListener("click", () => creerRaccourci(r));
}
