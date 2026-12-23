/* Ligne de mail, mail en grand (modale) et formulaire de connexion Outlook. */
import { $, esc } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { ago, fDate, hm } from "../core/dates.js";
import { appel, MUET, saveSettings, store, toast } from "../core/api.js";
import { state } from "../core/state.js";
import { openModal, closeModal } from "../core/modal.js";

const mailStore = [];
export function mailRow(m) {
  const i = mailStore.push(m) - 1;
  return `<button type="button" class="mail${m.unread ? " unread" : ""}" data-mail="${i}">
    <i class="ud"></i><span class="mail-from">${esc(m.from)}</span><span class="mail-time">${esc(ago(m.date))}</span>
    <span class="mail-subj">${esc(m.subject)}${m.attachment ? icon("clip") : ""}</span>
    <span class="mail-snip">${esc(m.snippet)}</span></button>`;
}

function openMail(m) {
  closeModal();
  const url = esc(state.webmail || "https://outlook.office.com/mail/inbox");
  const d = m.date ? new Date(m.date * 1000) : null;
  const { box, close } = openModal({
    id: "mail-modal",
    labelledBy: "mail-title",
    html: `<header class="modal-head">
      <div><h2 id="mail-title">${esc(m.subject)}</h2>
        <p><b>${esc(m.from)}</b>${m.fromAddr && m.fromAddr !== m.from ? ` &lt;${esc(m.fromAddr)}&gt;` : ""}${d ? ` · ${esc(fDate.format(d))}, ${hm(d)}` : ""}${m.attachment ? " · pièce jointe" : ""}</p></div>
      <a class="btn icon" href="${url}" target="_blank" rel="noopener" title="Ouvrir sur Outlook" aria-label="Ouvrir sur Outlook">${icon("external")}</a>
      <button class="btn icon" type="button" id="mail-close" aria-label="Fermer">${icon("close")}</button>
    </header>
    <div class="modal-body">${esc(m.body || m.snippet || "(message vide)")}</div>`,
  });
  $("#mail-close", box).addEventListener("click", close);
  $("#mail-close", box).focus();
}

// Clic sur n'importe quelle ligne de mail de la page : ouvre le mail.
export function installMailClicks() {
  document.addEventListener("click", (e) => {
    const b = e.target.closest?.("[data-mail]");
    if (b) openMail(mailStore[+b.dataset.mail]);
  });
}

// À la main : la seule méthode avec une application Microsoft personnelle (config.py), et le secours sinon.
const collage = (classeBouton) => `<ol>
      <li>Clique sur <b>Ouvrir la connexion Microsoft</b> et connecte-toi dans le nouvel onglet.</li>
      <li>À la fin, cet onglet affiche <b>« La connexion a échoué »</b> (adresse <code>localhost</code>). C'est normal : la connexion a réussi.</li>
      <li>Dans cet onglet, clique dans la barre d'adresse, fais <b>Ctrl+A</b> puis <b>Ctrl+C</b>. Reviens ici et colle avec <b>Ctrl+V</b> dans le champ ci-dessous.</li>
    </ol>
    <form class="mail-collage">
      <button class="btn${classeBouton}" type="button" data-mail-collage>Ouvrir la connexion Microsoft</button>
      <input name="url" placeholder="Colle ici l'adresse copiée (https://localhost/?code=…)" aria-label="Adresse copiée" autocomplete="off" spellcheck="false" inputmode="url">
      <button class="btn" type="submit">Valider</button>
    </form>`;

export function mailConnect({ bare = false, avecAdresse = false } = {}) {
  const me = state.me || {}, c = me.mailConnexion || {}, s = me.settings || {};
  return `<div class="${bare ? "connect bare" : "panel connect"}">
    ${bare ? "" : "<h2>Connecter ta boîte Outlook</h2>"}
    <p>Microsoft demande une connexion unique. Elle se renouvelle ensuite toute seule.</p>
    ${c.thunderbird ? "<p>Microsoft peut afficher le nom <b>Thunderbird</b> : Amphi Buddy emprunte l'identifiant de cette messagerie pour lire tes mails.</p>" : ""}
    ${avecAdresse ? `<label class="field">Ton adresse mail de l'université<input class="inp" name="adresse" type="email" autocomplete="email" spellcheck="false" value="${esc(s.mail || s.mailSuggestion || "")}"></label>` : ""}
    <p class="check bad mail-err" role="alert">${esc(state.mailRetour || "")}</p>
    ${c.direct ? `<button class="btn primary" type="button" id="mail-login">Ouvrir la connexion Microsoft</button>
    <p class="mail-apres">Après la connexion, tu reviens ici tout seul.</p>
    <details class="mail-secours"><summary>Ça n'a pas marché ?</summary>${collage("")}</details>` : collage(" primary")}
  </div>`;
}

export function bindMailConnect(root, after, before) {
  const box = $(".connect", root);
  if (!box) return;
  const err = $(".mail-err", box), form = $(".mail-collage", box), input = form.url;
  const dire = (message) => { state.mailRetour = ""; err.textContent = message; };   // reste affiché, pas de message fugace
  // Adresse modifiable sur la page Mails : une adresse mal devinée empêcherait la lecture des mails.
  const enregistrer = async () => {
    const champ = $("[name=adresse]", box);
    const v = champ ? champ.value.trim() : "";
    if (!v || v === (state.me.settings || {}).mail) return true;
    try { await saveSettings({ MAIL_ADRESSE: v }, null); return true; } catch (e) { dire(e.message); champ.focus(); return false; }
  };
  const demander = async (secours) => {
    if (!(await enregistrer()) || (before && (await before()) === false)) return "";
    try {
      const r = await appel(`/api/mail/auth-url${secours ? "?collage=1" : ""}`).then((x) => x.json());
      dire(r.error || "");
      return r.url || "";
    } catch (e) { dire(e.code === "mise_a_jour" ? e.message : MUET); return ""; }
  };
  $("#mail-login", box)?.addEventListener("click", async () => {
    const url = await demander(false);
    if (url) location.assign(url);            // Microsoft renvoie ensuite vers l'appli
  });
  $("[data-mail-collage]", form).addEventListener("click", async () => {
    const url = await demander(true);
    if (!url) return;
    window.open(url, "_blank", "noopener");
    input.focus();
  });
  let busy = false;
  const submit = async () => {
    const url = input.value.trim();
    if (!url || busy) return;
    busy = true;
    try {
      const r = await appel("/api/mail/finish", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) });
      const data = await r.json();
      if (data.error) { dire(data.error); return; }
      dire("");
      toast("Outlook connecté");
      delete store["/api/mails"];
      after();
    } catch (e) { dire(e.code === "mise_a_jour" ? e.message : MUET); } finally { busy = false; }
  };
  form.addEventListener("submit", (ev) => { ev.preventDefault(); submit(); });
  input.addEventListener("paste", () => setTimeout(() => { if (/[?&]code=/.test(input.value)) submit(); }, 0));
}
