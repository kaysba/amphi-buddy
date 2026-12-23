/* Vue : Mails. */
import { appel, errorBox, mailsData, skel, store, toast } from "../core/api.js";
import { $, esc, main } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { emit } from "../core/events.js";
import { state } from "../core/state.js";
import { bindMailConnect, mailConnect, mailRow } from "../components/mail.js";
import { bandeau } from "../components/panne.js";

export async function viewMails() {
  main.innerHTML = `<header class="head"><div><h1>Mails</h1><p>${esc(state.me.mail)}</p></div><div class="toolbar" id="mail-tools"></div></header><div id="mails">${skel(8)}</div>`;
  const holder = $("#mails");
  try {
    const m = await mailsData();
    if (!holder.isConnected) return;
    state.webmail = m.webmail;
    holder.insertAdjacentHTML("beforebegin", bandeau("mail", m.panne));
    $("#mail-tools").innerHTML = `<a class="btn" href="${esc(m.webmail)}" target="_blank" rel="noopener">${icon("external")}Ouvrir Outlook</a>
      <button class="btn ghost" type="button" id="mail-out">Déconnecter</button>`;
    $("#mail-out").addEventListener("click", async () => {
      try { await appel("/api/mail/disconnect", { method: "POST" }); } catch (e) { toast(e.message); return; }
      delete store["/api/mails"];
      toast("Outlook déconnecté");
      viewMails();
    });
    $("#mails").innerHTML = `<p class="mails-count">${m.unread} non lu${m.unread > 1 ? "s" : ""} dans la boîte de réception</p>
      <div class="panel mail-list mails-page">${m.messages.map(mailRow).join("") || '<div class="empty">Boîte de réception vide.</div>'}</div>`;
  } catch (e) {
    const box = holder;
    if (!box.isConnected) return;
    if (e.code === "mail_not_connected") {
      box.innerHTML = mailConnect({ avecAdresse: true });
      bindMailConnect(box, () => emit("data-changed", "mails"));
    } else box.innerHTML = errorBox(e, "Outlook");
  }
}
