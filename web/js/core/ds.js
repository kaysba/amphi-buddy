/* DS : règle de détection, titre, adresse de la page de préparation (#/ds), créneau retrouvé, séances restantes.
   Partagé par la carte « DS à venir », la bulle des créneaux et la page d'un DS. Sans DOM ni réseau : tests/test_page_ds.py. */
import { courseCode } from "./cours.js";
import { DAY, addDays, hm, startOfDay } from "./dates.js";

// Un créneau est un DS si son titre contient « DS » (avec numéro éventuel) comme mot entier : pas ADS, DSI, Deds.
// Même règle côté Python (sources/ds.py, pour l'export .ics) : tests/test_calendar.py vérifie qu'elles restent identiques.
export const DS_RE = /(^|[\s\-–(])DS\d*(?=$|[\s\-–:)])/i;
export const isDS = (titre) => DS_RE.test(String(titre || ""));

// « DS - R3.06 Réseaux » -> « R3.06 Réseaux » ; le numéro est gardé : « DS2 - R3.05 Prog » -> « R3.05 Prog (DS2) ».
export function dsTitle(titre) {
  const m = DS_RE.exec(titre);
  if (!m) return titre;
  const num = (m[0].match(/\d+/) || [""])[0];
  const clean = titre.replace(DS_RE, (_, pre) => pre).replace(/\s{2,}/g, " ").replace(/^[\s\-–:]+|[\s\-–:]+$/g, "");
  return clean ? (num ? `${clean} (DS${num})` : clean) : titre;
}

// DS en cours ou à venir, sans doublons (ADE renvoie parfois un créneau par groupe), du plus proche au plus lointain.
export function upcomingDS(evs, now = new Date()) {
  const seen = new Set();
  return evs.filter((e) => isDS(e.title) && e.e > now)
    .sort((a, b) => a.s - b.s)
    .filter((e) => { const k = `${e.title.trim().toLowerCase()}|${e.start}`; if (seen.has(k)) return false; seen.add(k); return true; });
}

/* ── Adresse : #/ds?cours=R3.08&debut=<début du créneau> ── */
const coursDe = (titre) => courseCode(titre) || String(titre).trim();   // sans code de cours, le titre entier identifie le DS
export const lienDS = (ev) => `#/ds?cours=${encodeURIComponent(coursDe(ev.title))}&debut=${encodeURIComponent(ev.start)}`;

// -> { cours, debut (Date) } ; null si l'adresse est incomplète.
export function lireLienDS(hash) {
  const q = new URLSearchParams(String(hash).split("?")[1] || "");
  const cours = coursDe(q.get("cours") || ""), debut = new Date(q.get("debut") || "");
  return cours && !Number.isNaN(debut.getTime()) ? { cours, debut } : null;
}

// Périodes de planning à charger : d'abord celle de l'accueil (même réponse, déjà en cache), puis d'autres si le DS est
// plus loin (la bulle du planning en montre) : le serveur refuse plus de deux mois d'un coup.
export function tranches(debut, now) {
  const out = [];
  for (let de = startOfDay(now); out.length < 6 && (!out.length || de <= debut); de = addDays(de, 61)) out.push([de, addDays(de, 60)]);
  return out;
}

/* Créneau demandé -> { etat: "ok" | "passe" | "introuvable", ds }.
   evs null : l'emploi du temps ne répond pas. L'adresse suffit alors (cours et début), sans fin ni salle. */
export function trouverDS(evs, { cours, debut }, now) {
  if (debut < startOfDay(now)) return { etat: "passe" };
  if (!evs) return { etat: "ok", ds: { title: cours, s: debut, e: null, room: "" } };
  const memes = evs.filter((e) => isDS(e.title) && +e.s === +debut && coursDe(e.title) === cours);
  if (!memes.length) return { etat: debut < now ? "passe" : "introuvable" };
  if (memes.every((e) => e.e <= now)) return { etat: "passe" };
  return { etat: "ok", ds: { ...memes[0], room: [...new Set(memes.map((e) => e.room).filter(Boolean))].join(", ") } };
}

// Séances du même cours qui commencent d'ici le DS : ni lui, ni un autre DS, ni les doublons par groupe.
// null si le titre n'a pas de code de cours : on ne peut pas les reconnaître.
export function seancesRestantes(evs, ds, now) {
  const code = courseCode(ds.title);
  if (!code) return null;
  const vues = new Set();
  return evs.filter((e) => e.s > now && e.s < ds.s && !isDS(e.title) && courseCode(e.title) === code)
    .sort((a, b) => a.s - b.s)
    .filter((e) => !vues.has(+e.s) && vues.add(+e.s));
}

// Jours du calendrier d'ici le DS, et couleur de l'urgence (classes de components.css) : rouge dès la veille, orange dans la semaine.
export const joursAvant = (ds, now) => Math.round((startOfDay(ds.s) - startOfDay(now)) / DAY);
export const urgence = (ds, now) => { const j = joursAvant(ds, now); return j <= 1 ? "late" : j <= 7 ? "soon" : ""; };

// Compte à rebours : à la minute le jour même, en jours ensuite.
export function echeance(ds, now) {
  const ms = ds.s - now;
  if (ms <= 0) return ds.e ? `En cours, jusqu'à ${hm(ds.e)}` : "En cours";
  const jours = joursAvant(ds, now);
  if (jours === 0 || ms < 6 * 3600000) {
    const min = Math.ceil(ms / 60000), h = Math.floor(min / 60), m = min % 60;
    return h ? `dans ${h} h${m ? ` ${String(m).padStart(2, "0")}` : ""}` : `dans ${min} min`;
  }
  return jours === 1 ? "demain" : `dans ${jours} jours`;
}
