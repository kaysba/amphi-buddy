/* Écran de connexion (et pièces communes avec l'assistant : marque, champs du compte). */
import { postJSON, refreshMe } from "../core/api.js";
import { $, esc, main } from "../core/dom.js";
import { emit } from "../core/events.js";
import { state } from "../core/state.js";
import { marqueHTML, profil } from "../core/etablissement.js";
import { quitter } from "../features/appli/bureau.js";

export const brandHTML = () => `<div class="brand"><span class="brand-mark" aria-hidden="true"></span><span translate="no">${marqueHTML()}</span></div>`;

export function accountFields(me) {
  const lib = profil().libelles;
  return `<label>${esc(lib.identifiant)}<input name="login" value="${esc(me.login || "")}" autocomplete="username" autocapitalize="none" spellcheck="false" placeholder="${esc(lib.exempleIdentifiant)}" required></label>
    <label>Mot de passe<input name="password" type="password" autocomplete="current-password"></label>
    <label class="remember"><input name="remember" type="checkbox" checked> Se souvenir de moi</label>
    <p class="remember-hint">Décoche sur un ordinateur partagé.</p>`;
}

// Connexion à Moodle (les notes ouvrent leur session plus tard). onOk est appelé une fois connecté (après relecture de /api/me).
// extra() ajoute des champs à l'envoi : l'assistant y met l'établissement choisi.
export function bindAccount(form, label, onOk, extra = () => ({})) {
  const btn = $("button[type=submit]", form), msg = $(".msg", form);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    btn.disabled = true;
    btn.textContent = "Connexion à Moodle…";
    msg.textContent = "";
    const attente = $(".attente", form);
    const lent = setTimeout(() => { attente.textContent = "L'université met du temps à répondre. Ne recharge pas la page."; }, 8000);
    try {
      await postJSON("/api/login", { login: form.login.value, password: form.password.value, remember: form.remember.checked, ...extra() });
      form.password.value = "";
      await refreshMe();
      onOk();
    } catch (e) {
      msg.textContent = e.message;
      btn.disabled = false;
      btn.textContent = label;
      form.password.focus();
    } finally {
      clearTimeout(lent);
      attente.textContent = "";
    }
  });
}

export const PW_NOTE = "Ton mot de passe n'est jamais enregistré. « Se souvenir de moi » garde seulement une session Moodle et Outlook sur cet ordinateur, jusqu'à ce que tu cliques sur Se déconnecter.";

export function showLogin(message) {
  document.body.classList.add("locked");
  main.innerHTML = `<form class="panel login" id="login" autocomplete="off">
    ${brandHTML()}
    <h1>Connexion</h1>
    <p>Avec ton compte de l'université.</p>
    <div class="msg" role="alert">${esc(message || "")}</div>
    ${accountFields(state.me)}
    <button class="btn primary" type="submit">Se connecter</button>
    <p class="attente" role="status"></p>
    <p class="note">${PW_NOTE} Après un redémarrage, les notes te redemanderont ton mot de passe.</p>
    <p class="note"><button class="linkish" type="button" id="quit">Quitter Amphi Buddy</button></p>
  </form>`;
  const f = $("#login");
  (f.login.value ? f.password : f.login).focus();
  bindAccount(f, "Se connecter", () => emit("logged-in"));
  $("#quit").addEventListener("click", quitter);
}
