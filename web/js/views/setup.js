/* Assistant de premier lancement ; showAuth choisit entre l'assistant et l'écran de connexion.
   Étapes : l'établissement (seulement s'il y en a plusieurs), le compte, l'emploi du temps. Outlook se connecte plus
   tard, depuis la page Mails : un accueil utile n'en a pas besoin. */
import { listUniversites, refreshMe } from "../core/api.js";
import { $, esc, main } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { emit } from "../core/events.js";
import { choisir, profil } from "../core/etablissement.js";
import { state } from "../core/state.js";
import { adeForm, bindAdeForm } from "../features/ade/form.js";
import { PW_NOTE, accountFields, bindAccount, brandHTML, showLogin } from "./login.js";

export function showAuth(message) {
  if ((state.me || {}).setup) return showSetup();
  return showLogin(message);
}

const wizard = { step: "" };
const etapes = () => [...(state.me.autresEtablissements ? ["etablissement"] : []), "compte", "edt"];
const SERVICES = { moodle: "Moodle", edt: "Emploi du temps", notes: "Notes", mail: "Mails" };

// Compte connecté, emploi du temps pas encore vu : un F5 ou une session expirée ne doit pas faire sauter l'étape.
const EN_COURS = "assistant-emploi-du-temps";
function noter(enCours) {
  try { if (enCours) sessionStorage.setItem(EN_COURS, "1"); else sessionStorage.removeItem(EN_COURS); } catch { /* sans stockage */ }
}
export function assistantInterrompu() {
  let commence = false;
  try { commence = sessionStorage.getItem(EN_COURS) === "1"; } catch { /* sans stockage */ }
  if (commence && state.me.sources.ade) { noter(false); return false; }
  return commence;
}
export function reprendreAssistant() { wizard.step = "edt"; showSetup(); }

function stepsBar(courante) {
  const libelles = { etablissement: "Établissement", compte: profil().libelles.compte, edt: "Emploi du temps" };
  const n = etapes().indexOf(courante);
  return `<ol class="steps" aria-label="Étapes">${etapes().map((id, i) => {
    const st = i < n ? "done" : i === n ? "current" : "";
    return `<li class="${st}"${st === "current" ? ' aria-current="step"' : ""}><b>${i < n ? icon("check") : i + 1}</b><span>${libelles[id]}</span></li>`;
  }).join("")}</ol>`;
}

// Choix de l'établissement : l'université, puis sa composante (IUT, faculté…). Le choix reste dans le navigateur ;
// le serveur ne l'enregistre qu'une fois la connexion réussie.
async function stepEtablissement(wrap) {
  const universites = await listUniversites();
  const actif = profil();
  const options = (items, courant, texte) => items.map((x) => `<option value="${esc(x.id)}"${x.id === courant ? " selected" : ""}>${esc(texte(x))}</option>`).join("");
  main.innerHTML = wrap(`<form id="etab" class="wiz-body">
    <h1>Ton établissement</h1>
    <p class="lead">Choisis ton université, puis ta composante : le dashboard règle tout seul Moodle, l'emploi du temps, les notes et les mails.</p>
    <label>Université<select name="univ">${options(universites, actif.universite.id, (u) => u.nom)}</select></label>
    <label>Composante<select name="compo"></select></label>
    <p class="etab-services" id="etab-services"></p>
    <p class="hint">D'autres établissements arriveront plus tard.</p>
    <div class="wiz-foot"><span></span><button class="btn primary" type="submit">Continuer</button></div>
  </form>`);
  const f = $("#etab");
  const composantes = () => universites.find((u) => u.id === f.univ.value).composantes;
  const montrer = () => {
    const p = composantes().find((c) => c.id === f.compo.value);
    $("#etab-services").textContent = Object.keys(SERVICES).filter((k) => p.services[k]).map((k) => SERVICES[k]).join(" · ");
  };
  const remplir = (courant) => {
    const liste = composantes();
    f.compo.innerHTML = options(liste, liste.some((c) => c.id === courant) ? courant : liste[0].id, (c) => c.composante);
    montrer();
  };
  remplir(actif.id);
  f.univ.addEventListener("change", () => remplir(null));
  f.compo.addEventListener("change", montrer);
  f.univ.focus();
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    choisir(composantes().find((c) => c.id === f.compo.value));
    wizard.step = "compte";
    showSetup();
  });
}

export async function showSetup() {
  document.body.classList.add("locked");
  if (!etapes().includes(wizard.step)) wizard.step = etapes()[0];
  const me = state.me;
  const wrap = (inner) => `<div class="panel wizard">${brandHTML()}${stepsBar(wizard.step)}${inner}</div>`;
  if (wizard.step === "etablissement") return stepEtablissement(wrap);
  if (wizard.step === "compte") {
    main.innerHTML = wrap(`<form id="login" autocomplete="off" class="wiz-body">
      <h1>Bienvenue</h1>
      <p class="lead">Connecte-toi avec ton compte de l'université. Il restera ton emploi du temps, que tu peux aussi ajouter plus tard.</p>
      <div class="msg" role="alert"></div>
      ${accountFields(me)}
      <p class="hint">Ton prénom et ton adresse mail sont lus dans ton profil Moodle : rien d'autre à remplir.</p>
      <div class="wiz-foot"><span></span><button class="btn primary" type="submit">Continuer</button></div>
      <p class="attente" role="status"></p>
      <p class="note">${PW_NOTE}</p>
    </form>`);
    const f = $("#login");
    (f.login.value ? f.password : f.login).focus();
    bindAccount(f, "Continuer", () => { noter(true); wizard.step = "edt"; showSetup(); }, () => ({ etablissement: profil().id }));
    return;
  }
  // Emploi du temps : dernière étape
  main.innerHTML = wrap(`<div class="wiz-body">
    <h1>Ton emploi du temps</h1>
    <p class="lead">${me.prenom ? `Bonjour ${esc(me.prenom)} ! ` : ""}Le dashboard lit ton emploi du temps dans ADE grâce à ton lien d'export personnel.</p>
    ${adeForm()}
    <div class="wiz-foot"><button class="btn ghost" type="button" id="wiz-skip">Passer cette étape</button>
      <button class="btn primary" type="button" id="wiz-done" hidden>Terminer</button></div>
  </div>`);
  bindAdeForm(main, () => { $("#wiz-done").hidden = false; $("#wiz-skip").hidden = true; $("#wiz-done").focus(); });
  $("#wiz-skip").addEventListener("click", finishSetup);
  $("#wiz-done").addEventListener("click", finishSetup);
  $("#ade-url").focus();
}

async function finishSetup() {
  noter(false);    // avant « logged-in », qui sinon rouvrirait l'assistant
  wizard.step = "";
  choisir(null);   // l'établissement est enregistré : /api/me le donne désormais
  await refreshMe();
  if (location.hash && location.hash !== "#/") location.hash = "#/";
  emit("logged-in");
}
