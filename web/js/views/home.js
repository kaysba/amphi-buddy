/* Vue : Aujourd'hui (accueil). */
import { assignments, errorBox, mailsData, planning, resources, skel } from "../core/api.js";
import { addDays, hm, longDay, relDay, sameDay, startOfDay } from "../core/dates.js";
import { pourAccueil } from "../core/devoirs.js";
import { $, esc, main } from "../core/dom.js";
import { state } from "../core/state.js";
import { renderDS } from "../components/ds.js";
import { dueRow } from "../components/due.js";
import { mailRow } from "../components/mail.js";
import { bandeau } from "../components/panne.js";
import { slots, strip } from "../components/strip.js";
import { renderNotesCard } from "../features/notes/card.js";
import { notesData } from "../features/notes/data.js";
import { blocVisite } from "../features/visite/bloc.js";

export async function viewHome() {
  const today = startOfDay(new Date());
  const me = state.me;
  main.innerHTML = `<div class="home-grid">
    <header class="head">
      <div><h1>Bonjour${me.prenom ? ` ${esc(me.prenom)}` : ""}</h1><p id="next">${longDay(today)}</p></div>
      ${me.demo ? '<span class="demo-banner">Mode démo : données fictives</span>' : ""}
    </header>
    <div class="home-body">
      <section class="visite" id="visite" aria-label="Depuis ta dernière visite" hidden></section>
      <section class="day" id="day"><div class="day-top"><h2>Ta journée</h2><span></span></div>${skel(2)}</section>
      <section><div class="h2"><h2>À rendre</h2><a href="#/devoirs">Tous les devoirs</a></div><div id="home-due">${skel(4)}</div></section>
      <section id="home-ds"><div class="h2"><h2>DS à venir</h2><a href="#/planning">Planning</a></div>${skel(3)}</section>
      <section><div class="h2"><h2>Mails récents</h2><a href="#/mails">Boîte de réception</a></div><div id="home-mail">${skel(4)}</div></section>
    </div>
    <aside class="notes-col" aria-label="Notes"><div class="notes-card" id="home-notes">${skel(5)}</div></aside>
  </div>`;
  // Les réponses peuvent arriver après qu'on a quitté l'accueil : on n'écrit que si la page est encore là.
  const here = (sel) => main.querySelector(sel);

  // Chaque réponse est demandée une fois et partagée avec le bloc « Depuis ta dernière visite ». Les documents, plus longs à
  // réunir, partent après les devoirs et personne ne les attend.
  const deuxMois = planning(today, addDays(today, 60)), devoirs = assignments(), releve = notesData();
  const documents = devoirs.then(() => resources());
  blocVisite(here("#visite"), { planning: deuxMois, notes: releve, devoirs, documents });
  renderNotesCard(releve);

  planning(today, addDays(today, 7)).then((evs) => {
    if (!here("#day")) return;
    const now = new Date();
    const todays = evs.filter((e) => sameDay(e.s, today));
    const next = evs.find((e) => e.e > now);
    const live = evs.find((e) => e.s <= now && now < e.e);
    let line = longDay(today);
    if (live) line += `. En ce moment : <strong>${esc(live.title)}</strong>, ${esc(live.room || "salle ?")}, jusqu'à ${hm(live.e)}`;
    else if (next) {
      const mins = Math.round((next.s - now) / 60000);
      const when = sameDay(next.s, now) ? (mins < 90 ? `dans ${mins} min` : `à ${hm(next.s)}`) : `${relDay(next.s)} à ${hm(next.s)}`;
      line += `. Prochain cours ${when} : <strong>${esc(next.title)}</strong>, ${esc(next.room || "salle ?")}`;
    }
    $("#next").innerHTML = line;
    const day = $("#day");
    const end = todays.length ? todays[todays.length - 1].e : null;
    day.innerHTML = `<div class="day-top"><h2>Ta journée</h2><span>${todays.length
      ? `${todays.length} créneau${todays.length > 1 ? "x" : ""}, fin à ${hm(end)}` : ""}</span></div>
      ${bandeau("ade", evs.panne)}${todays.length ? strip(todays, today) + `<div class="day-list">${slots(todays)}</div>`
        : `<div class="day-empty">Pas de cours aujourd'hui.${next ? ` Prochain : ${esc(next.title)}, ${relDay(next.s)} à ${hm(next.s)}.` : ""}</div>`}`;
  }).catch((e) => { const b = here("#day"); if (b) b.innerHTML = errorBox(e, "Emploi du temps"); });

  deuxMois.then(renderDS).catch((e) => {
    const b = here("#home-ds");
    if (!b) return;
    // Lien absent ou ADE en panne : « Ta journée » le dit déjà, une fois suffit.
    if (e.code === "ade_not_set" || e.code === "service_indisponible") b.hidden = true;
    else b.innerHTML = errorBox(e, "Emploi du temps");
  });

  devoirs.then((list) => {
    if (!here("#home-due")) return;
    const { visibles, retardsCaches: n } = pourAccueil(list, Date.now() / 1000);
    const autres = visibles.length ? `Et ${n} autre${n > 1 ? "s" : ""} devoir${n > 1 ? "s" : ""}` : `${n} devoir${n > 1 ? "s" : ""}`;
    $("#home-due").innerHTML = bandeau("moodle", list.panne) + (visibles.length ? `<div class="due-list">${visibles.map(dueRow).join("")}</div>`
      : '<div class="empty">Rien à rendre pour le moment.</div>')
      + (n ? `<p class="due-more"><a class="linkish" href="#/devoirs">${autres} en retard</a></p>` : "");
  }).catch((e) => { const b = here("#home-due"); if (b) b.innerHTML = errorBox(e, "Moodle"); });

  mailsData().then((m) => {
    state.webmail = m.webmail;
    if (!here("#home-mail")) return;
    $("#home-mail").innerHTML = bandeau("mail", m.panne) + (m.messages.length
      ? `<div class="mail-list">${m.messages.slice(0, 6).map(mailRow).join("")}</div>`
      : '<div class="empty">Boîte de réception vide.</div>');
  }).catch((e) => {
    const box = here("#home-mail");
    if (!box) return;
    box.innerHTML = e.code === "mail_not_connected"
      ? `<div class="empty">Outlook n'est pas encore connecté. <a class="linkish" href="#/mails">Connecter ma boîte</a></div>`
      : errorBox(e, "Outlook");
  });
}
