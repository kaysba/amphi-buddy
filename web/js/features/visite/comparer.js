/* Ce qui a changé depuis l'état de référence (le dernier état que l'étudiant a vu). Fonctions pures : ni page, ni réseau,
   ni stockage. tests/test_derniere_visite.py les exécute sous Node.
   Chaque comparaison rend { ref, changements } : la référence à garder, sans y intégrer les changements signalés (une salle
   104 → 210 → 305 reste donc une seule ligne, et un retour à 104 l'enlève). `changements` vaut null quand les données
   n'inspirent pas confiance : rien n'est comparé. */
import { courseCode } from "../../core/cours.js";
import { DAY } from "../../core/dates.js";
import { isDS } from "../../core/ds.js";

const JOURS = 14, EXPIRE = 7;
const norm = (t) => String(t || "").replace(/\s+/g, " ").trim().toLowerCase();

/* ── Planning ── Un créneau gardé : { t: titre, d: début, f: fin, s: [salles], u: [uid], m: fins différentes selon le groupe } ── */
const cleCreneau = (x) => `${norm(x.t)}|${x.d}`;
const cleChangement = (genre, a, n) => `p|${genre}|${norm((n || a).t)}|${a ? a.d : ""}|${n ? [n.d, n.f, ...n.s].join("|") : ""}`;

// ADE renvoie parfois un créneau par groupe : même titre et même début ne font qu'un cours.
function grouper(evs) {
  const out = new Map();
  for (const e of evs) {
    const x = { t: e.title, d: +e.s, f: +e.e, s: [], u: [] };
    const g = out.get(cleCreneau(x)) || x;
    if (g.f !== x.f) { g.m = 1; g.f = Math.max(g.f, x.f); }
    const salle = String(e.room || "").trim();
    if (salle && !g.s.some((s) => norm(s) === norm(salle))) g.s = [...g.s, salle].sort();
    if (e.uid) g.u.push(e.uid);
    out.set(cleCreneau(g), g);
  }
  return out;
}

// Même créneau avant et après : salle ou fin changée, sinon la référence prend l'état actuel.
function comparerCreneau(a, n) {
  const fin = !a.m && !n.m && a.f !== n.f;
  const salle = a.s.length <= 1 && n.s.length === 1 && norm(a.s[0]) !== norm(n.s[0]);
  if (!fin && !salle) return { garde: { ...n, s: n.s.length ? n.s : a.s } };
  const garde = { ...a, t: n.t, u: n.u }, genre = fin ? "deplace" : "salle";
  return { garde, changement: { genre, cle: cleChangement(genre, garde, n), avant: garde, apres: n } };
}

// `connus` : clés des changements déjà signalés. Un cours déplacé le reste, même une fois son ancienne heure passée.
export function comparerPlanning(ref, evs, now, connus = new Set()) {
  if (!evs.length) return { ref, changements: null };   // calendrier vide : vacances ou réponse creuse, on ne sait pas
  const horizon = now + JOURS * DAY;
  const actuels = grouper(evs);
  const neuve = () => ({ ref: { h: horizon, c: [...actuels.values()].filter((x) => x.f > now && x.d <= horizon) }, changements: [] });
  if (!ref || ref.h <= now) return neuve();

  const garde = [], changements = [], libres = new Map([...actuels].filter(([, x]) => x.f > now));
  let absents = [];
  const rapprocher = (a, n) => {
    libres.delete(cleCreneau(n));
    const r = comparerCreneau(a, n);
    garde.push(r.garde);
    if (r.changement) changements.push(r.changement);
  };
  const deplacer = (a, n) => {
    libres.delete(cleCreneau(n));
    garde.push(a);
    changements.push({ genre: "deplace", cle: cleChangement("deplace", a, n), avant: a, apres: n });
  };
  // Apparie chaque absent au seul créneau libre qui convient.
  const apparier = (convient, faire) => {
    absents = absents.filter((a) => {
      const trouves = [...libres.values()].filter((n) => convient(a, n));
      if (trouves.length === 1) faire(a, trouves[0]);
      return trouves.length !== 1;
    });
  };

  for (const a of ref.c) {
    const n = actuels.get(cleCreneau(a));
    if (!n) absents.push(a);
    else if (n.f > now) rapprocher(a, n);
  }
  const memeTitre = (a, n) => norm(a.t) === norm(n.t);
  apparier((a, n) => connus.has(cleChangement("deplace", a, n)), deplacer);
  absents = absents.filter((a) => a.d > now);           // commencé ou terminé : ce n'est pas une annulation
  apparier((a, n) => memeTitre(a, n) && n.u.some((u) => (a.u || []).includes(u)), deplacer);
  // Même heure et même code de cours : le titre a été réécrit. Un cours qui devient un DS reste un vrai changement.
  apparier((a, n) => a.d === n.d && courseCode(a.t) && courseCode(a.t) === courseCode(n.t) && isDS(a.t) === isDS(n.t), rapprocher);

  // Reste, titre par titre : un disparu et un apparu = déplacé ; que des disparus ou que des apparus ; sinon doute, on se tait.
  // Au-delà de l'ancienne période, un cours n'est pas nouveau : il entre avec le temps.
  const apparus = [...libres.values()].filter((n) => n.d <= ref.h);
  for (const titre of new Set([...absents, ...apparus].map((x) => norm(x.t)))) {
    const a = absents.filter((x) => norm(x.t) === titre), n = apparus.filter((x) => norm(x.t) === titre);
    if (a.length === 1 && n.length === 1) deplacer(a[0], n[0]);
    else if (a.length && n.length) garde.push(...n);
    else {
      for (const x of a) { garde.push(x); changements.push({ genre: "annule", cle: cleChangement("annule", x), avant: x, apres: null }); }
      for (const x of n) {
        if (x.d <= now) garde.push(x);
        else changements.push({ genre: "ajoute", cle: cleChangement("ajoute", null, x), avant: null, apres: x });
      }
    }
  }

  // Plus de la moitié des cours disparus d'un coup : réponse amputée plutôt qu'annulations. Si rien ne change en un jour, on l'accepte.
  const perdus = changements.filter((x) => x.genre === "annule" && !connus.has(x.cle)).length;
  if (perdus >= 3 && perdus * 2 > ref.c.filter((x) => x.d > now).length) {
    const doute = ref.doute || now;
    return now - doute < DAY ? { ref: { ...ref, doute }, changements: null } : neuve();
  }
  // L'inverse : la plupart des cours apparus d'un coup. ADE se remet, ou un planning entier vient d'être publié : pas une ligne par cours.
  const ajouts = changements.filter((x) => x.genre === "ajoute" && !connus.has(x.cle));
  const enBloc = ajouts.length >= 3 && ajouts.length * 2 > [...actuels.values()].filter((x) => x.d > now && x.d <= ref.h).length;
  if (enBloc) garde.push(...ajouts.map((x) => x.apres));
  garde.push(...[...libres.values()].filter((n) => n.d > ref.h && n.d <= horizon));
  return { ref: { h: horizon, c: garde }, changements: enBloc ? changements.filter((x) => !ajouts.includes(x)) : changements };
}

// Référence où ces changements sont acceptés (vus, ou signalés depuis 7 jours).
export function accepterPlanning(ref, changements) {
  const c = new Map(ref.c.map((x) => [cleCreneau(x), x]));
  for (const x of changements) {
    if (x.avant) c.delete(cleCreneau(x.avant));
    if (x.apres && x.apres.d <= ref.h) c.set(cleCreneau(x.apres), x.apres);
  }
  return { ...ref, c: [...c.values()] };
}

/* ── Devoirs ── Référence : { id: date limite }. Un identifiant connu le reste : une liste amputée ne rend rien « nouveau ». ── */
export function comparerDevoirs(ref, liste, now) {
  if (!liste.length) return { ref, changements: null };
  const garde = { ...ref }, changements = [];
  for (const a of liste) {
    const connu = Object.hasOwn(garde, a.id), avant = garde[a.id], apres = a.due || 0;
    const passe = apres && apres * 1000 < now;
    if (connu ? avant === apres : passe) { garde[a.id] = apres; continue; }
    if (!ref || a.status === "rendu") { garde[a.id] = apres; continue; }
    const x = { cle: `v|${a.id}|${apres}`, id: a.id, nom: a.name, cours: a.courseShort || "", apres };
    changements.push(connu ? { genre: "date", ...x, avant } : { genre: "nouveau", ...x });
  }
  return { ref: garde, changements };
}
export const accepterDevoirs = (ref, changements) => ({ ...ref, ...Object.fromEntries(changements.map((x) => [x.id, x.apres])) });

/* ── Documents ── Référence : { cours: { document: date de modification } }. Ni forum, ni test ; les devoirs ont leur ligne. ── */
const PAS_DOCUMENT = ["assign", "forum", "quiz"];
export function comparerDocuments(ref, liste) {
  if (!liste.length) return { ref, changements: null };
  const garde = { ...ref }, changements = [];
  for (const c of liste) {
    if (c.error) continue;
    const connu = ref && Object.hasOwn(ref, c.id), docs = { ...garde[c.id] };
    for (const it of (c.sections || []).flatMap((s) => s.items || [])) {
      if (PAS_DOCUMENT.includes(it.kind) || PAS_DOCUMENT.includes(it.mod)) continue;
      const vu = Object.hasOwn(docs, it.id), avant = docs[it.id], apres = Math.round(it.modified || 0);
      if (!connu || (vu && (!avant || apres <= avant))) { docs[it.id] = apres; continue; }
      const x = { cle: `d|${it.id}|${apres}`, id: it.id, nom: it.name, cours: { id: c.id, short: c.short, name: c.name }, apres };
      changements.push(vu ? { genre: "modifie", ...x, avant } : { genre: "nouveau", ...x });
    }
    garde[c.id] = docs;
  }
  return { ref: garde, changements };
}
export function accepterDocuments(ref, changements) {
  const out = { ...ref };
  for (const x of changements) out[x.cours.id] = { ...out[x.cours.id], [x.id]: x.apres };
  return out;
}

/* ── Durée d'affichage ── `depuis` : { clé: première détection }, toutes sections confondues ; `prefixe` désigne la section. ── */
export function suivre(depuis, prefixe, changements, now) {
  const out = Object.fromEntries(Object.entries(depuis).filter(([k]) => !k.startsWith(prefixe)));
  const actifs = [], perimes = [];
  for (const x of changements) {
    const t = depuis[x.cle] ?? now;
    if (now - t >= EXPIRE * DAY) { perimes.push(x); continue; }
    out[x.cle] = t;
    actifs.push(x);
  }
  return { depuis: out, actifs, perimes };
}
