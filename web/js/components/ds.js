/* DS à venir (page d'accueil). */
import { $, esc } from "../core/dom.js";
import { fShortMonth, hm } from "../core/dates.js";
import { resources } from "../core/api.js";
import { subjectOf, subjTag } from "../core/subjects.js";
import { courseCode, lienAnnales } from "../core/cours.js";
import { dsTitle, joursAvant, lienDS, upcomingDS, urgence } from "../core/ds.js";

function dsRow(e, courses) {
  const now = new Date();
  const days = joursAvant(e, now);
  const live = e.s <= now && now < e.e;
  const title = dsTitle(e.title);
  const when = live ? `En cours, jusqu'à ${hm(e.e)}` : days === 0 ? "aujourd'hui" : days === 1 ? "demain" : `dans ${days} jours`;
  const lien = lienAnnales(courses, e.title);
  const page = esc(lienDS(e));
  const annales = lien ? `<a class="btn ghost ds-annales" href="${esc(lien)}">Annales</a>` : "";
  return `<div class="due ds ${urgence(e, now)}">
    <div class="due-date"><b>${e.s.getDate()}</b><span>${esc(fShortMonth.format(e.s))}</span></div>
    <div><a class="due-name" href="${page}">${esc(title)}</a>
      <div class="due-meta">${subjTag(subjectOf(title), courseCode(title) || subjectOf(title).name)}<span>${hm(e.s)} – ${hm(e.e)}</span>${e.room ? `<span>${esc(e.room)}</span>` : ""}</div></div>
    <div class="due-act"><span class="ds-when">${esc(when)}</span>
      <span class="ds-liens"><a class="btn ghost" href="${page}">Préparer<span class="sr"> le DS ${esc(title)}</span></a>${annales}</span></div></div>`;
}

export function renderDS(evs) {
  const all = upcomingDS(evs);
  const title = `DS à venir${all.length > 3 ? ` · ${all.length}` : ""}`;
  const head = `<div class="h2"><h2>${title}</h2><a href="#/planning">Planning</a></div>`;
  const box = $("#home-ds");
  if (!box) return;
  if (!all.length) { box.innerHTML = head + '<div class="empty">Aucun DS prévu dans les deux prochains mois.</div>'; return; }
  const draw = (courses) => { const b = $("#home-ds"); if (b) b.innerHTML = head + `<div class="due-list">${all.slice(0, 3).map((e) => dsRow(e, courses)).join("")}</div>`; };
  draw([]);
  resources().then(draw).catch(() => {});   // le bouton « Annales » apparaît si le cours a des annales ; sans Moodle, il n'y en a pas
}
