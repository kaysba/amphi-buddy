/* Appels au serveur local, cache des réponses, état des sources, messages. */
import { $, esc } from "./dom.js";
import { iso } from "./dates.js";
import { state } from "./state.js";
import { emit } from "./events.js";

export const store = {};
export const MUET = "Amphi Buddy ne répond plus : relance-le, puis actualise la page.";
export const MIS_A_JOUR = "Amphi Buddy a été mis à jour : quitte-le et relance-le.";
const injoignable = () => { throw new TypeError(MUET); };   // TypeError : voir features/appli/bureau.js
// Route inconnue du serveur : il est plus ancien que la page. Un 404 voulu, lui, est du JSON avec son propre message.
export const routeInconnue = (statut, type) => statut === 404 && !(type || "").includes("json");
export function miseAJour() {
  emit("mise-a-jour");       // main.js affiche le bandeau avec le bouton Quitter
  return Object.assign(new Error(MIS_A_JOUR), { code: "mise_a_jour" });
}
// Tous les appels au serveur local passent par ici.
export async function appel(path, options) {
  const r = await fetch(path, options).catch(injoignable);
  if (routeInconnue(r.status, r.headers?.get("Content-Type"))) throw miseAJour();
  return r;
}
const illisible = (statut) => ({ error: `Réponse illisible (HTTP ${statut}). Actualise la page, ou relance Amphi Buddy.` });
const status = { moodle: "idle", ade: "idle", notes: "idle", mail: "idle" };
let forceNext = false;
export const setForceNext = (v) => { forceNext = v; };
const RETENIR = 50000;     // service en panne : réponse (ou erreur) gardée un peu moins que la minute entre deux actualisations
const CHEMINS = { ade: ["/api/planning"], moodle: ["/api/assignments", "/api/resources"], notes: ["/api/notes"], mail: ["/api/mails"] };
let forceSource = null;

export async function api(path, { maxAge = 300000, source } = {}) {
  const force = forceNext || (!!source && source === forceSource);
  const hit = store[path];
  // « Réessayer » a vidé le cache du service : la page et la pastille partagent alors la même nouvelle requête.
  if (!forceNext && hit && Date.now() - hit.t < (hit.panne ? Math.min(maxAge, RETENIR) : maxAge)) return hit.p;
  const sep = path.includes("?") ? "&" : "?";
  const entree = { t: Date.now(), panne: false };
  const enPanne = () => { entree.panne = true; entree.t = Date.now(); };
  const p = appel(path + (force ? `${sep}refresh=1` : ""))
    .then(async (r) => {
      const data = await r.json().catch(() => illisible(r.status));
      if (!r.ok || data.error) {
        const e = new Error(data.error || `HTTP ${r.status}`);
        e.code = data.code;
        throw e;
      }
      if (data.panne) enPanne();
      if (source) setStatus(source, data.panne ? "down" : "ok", data.panne?.message);
      return data;
    })
    .catch((e) => {
      const down = e.code === "service_indisponible";
      if (down) enPanne(); else if (store[path] === entree) delete store[path];
      if (e.code === "login_required") { emit("auth-required", "Ta session a expiré. Reconnecte-toi."); throw e; }
      const off = ["mail_not_connected", "notes_login_required", "ade_not_set"].includes(e.code);
      if (source) setStatus(source, off ? "off" : down ? "down" : "err", e.message);
      e.source = source;
      throw e;
    });
  entree.p = p;
  store[path] = entree;
  if (source) setStatus(source, "wait");
  return p;
}

// « Réessayer » : redemande au serveur les données d'un seul service. `relancer` redessine la page ; les appels qu'il
// fait à ce service pendant ce temps partent avec refresh=1.
export function reessayer(source, relancer) {
  dropStore(...CHEMINS[source]);
  forceSource = source;
  try { relancer(); } finally { forceSource = null; }
}
export const boutonReessayer = (source) => (source ? `<button class="btn" type="button" data-reessayer="${source}">Réessayer</button>` : "");

export function setStatus(src, s, msg) {
  status[src] = s;
  const labels = { moodle: "Moodle", ade: "Emploi du temps", notes: "Notes", mail: "Outlook" };
  const text = { ok: "connecté", err: "erreur", down: "indisponible", wait: "…", off: "non connecté", idle: "" };
  $("#sources").innerHTML = Object.keys(labels).map((k) => {
    const st = status[k];
    const cls = st === "ok" ? "ok" : st === "err" || st === "down" ? "ko" : st === "wait" ? "wait" : "";
    return `<li title="${esc(k === src && msg ? msg : "")}"><i class="dot ${cls}"></i>${labels[k]}<span>${text[st]}</span></li>`;
  }).join("");
}

export function errorBox(e, what) {
  if (e.code === "ade_not_set") {
    return `<div class="empty">Ton emploi du temps n'est pas encore relié au dashboard.
      <p><button class="btn" type="button" data-ade>Ajouter mon lien ADE</button></p></div>`;
  }
  if (e.code === "service_indisponible") {
    return `<div class="err"><b>${esc(what)} : service indisponible</b>${esc(e.message)}<p>${boutonReessayer(e.source)}</p></div>`;
  }
  return `<div class="err"><b>${esc(what)} indisponible</b>${esc(e.message)}</div>`;
}

export const skel = (n = 3) => Array.from({ length: n }, (_, i) => `<div class="skel" style="width:${92 - i * 14}%"></div>`).join("");

export function toast(msg, duree = 2400) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), duree);
}

/* ── Données communes ──────────────────────────────────── */
// Les listes gardent la marque « panne » de la réponse (données d'avant la panne) : les vues affichent le bandeau.
const avecPanne = (liste, d) => Object.assign(liste, { panne: d.panne });
export const planning = (start, end) => api(`/api/planning?start=${iso(start)}&end=${iso(end)}`, { source: "ade" })
  .then((d) => avecPanne(d.events.map((e) => ({ ...e, s: new Date(e.start), e: new Date(e.end) })), d));
export const assignments = () => api("/api/assignments", { source: "moodle" }).then((d) => avecPanne(d.assignments, d));
export const mailsData = () => api("/api/mails", { source: "mail", maxAge: 120000 });
export const resources = () => api("/api/resources", { source: "moodle", maxAge: 300000 }).then((d) => avecPanne(d.courses, d));

/* ── Envoi JSON commun (connexion, réglages) ───────────── */
export async function postJSON(path, body) {
  const r = await appel(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  const data = await r.json().catch(() => illisible(r.status));
  if (!r.ok || data.error) throw Object.assign(new Error(data.error || `HTTP ${r.status}`), { code: data.code });
  return data;
}
export const refreshMe = async () => { state.me = await appel("/api/me").then((x) => x.json()); return state.me; };
// Établissements proposés par l'assistant (route publique, utilisable avant la connexion).
// Réponse : des universités, chacune avec ses composantes (un profil complet par composante).
export const listUniversites = () => appel("/api/etablissements").then((r) => r.json()).then((d) => d.universites);
export const dropStore = (...prefixes) => Object.keys(store).forEach((k) => { if (prefixes.some((p) => k.startsWith(p))) delete store[k]; });

// Enregistre tout de suite (POST /api/settings) ; le serveur valide et vide le cache concerné.
export async function saveSettings(changes, msg = "Enregistré") {
  const data = await postJSON("/api/settings", changes).catch((e) => {
    if (e.code === "login_required") emit("auth-required", "Ta session a expiré. Reconnecte-toi.");
    throw e;
  });
  state.me = data.me;
  const keys = Object.keys(changes);
  if (keys.some((k) => k === "ADE_ICAL_URL" || k === "CACHE_PLANNING")) dropStore("/api/planning");
  if (keys.some((k) => k === "COURS_MASQUES" || k === "CACHE_MOODLE")) dropStore("/api/resources", "/api/assignments");
  if (keys.some((k) => k === "MAIL_ADRESSE" || k === "CACHE_MAILS")) dropStore("/api/mails");
  if (msg) toast(msg);
  return data.me;
}

export async function logout() {
  await appel("/api/logout", { method: "POST" });
  location.hash = "";
  location.reload();
}
