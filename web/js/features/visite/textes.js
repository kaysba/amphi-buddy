/* Lignes du bloc « Depuis ta dernière visite » : phrase, lien et ordre. Sans DOM : tests/test_derniere_visite.py. */
import { courseCode, lienRessources } from "../../core/cours.js";
import { addDays, fDate, hm, iso, relDay, sameDay } from "../../core/dates.js";
import { isDS } from "../../core/ds.js";

const pluriel = (n, un, des) => (n === 1 ? un : des);
// « TBFTR305 » -> « R3.05 », « SAÉ3.01 » -> « SAÉ 3.01 » ; sans code, le texte tel quel.
const codeDit = (texte) => courseCode(texte).replace(/^S/, "SAÉ ") || String(texte || "").trim();

// « TD - R306 Réseaux G03 » -> « R3.06 TD » ; « DS - R3.08 Probabilités » -> « DS de R3.08 ».
function coursDit(titre) {
  const code = courseCode(titre);
  if (!code) return String(titre || "").trim();
  if (isDS(titre)) return `DS de ${codeDit(titre)}`;
  const type = (/\b(CM|TD|TP)\b/i.exec(titre) || [""])[0].toUpperCase();
  return `${codeDit(titre)}${type ? ` ${type}` : ""}`;
}

const salles = (x) => x.s.join(", ");
function salleDite(avant, apres) {
  const a = salles(avant), b = salles(apres), numero = /^salle\s+/i;
  if (numero.test(a) && numero.test(b)) return `salle ${a.replace(numero, "")} → ${b.replace(numero, "")}`;
  return a ? `${a} → ${b}` : b.replace(numero, "salle ");
}

function planningDit({ genre, avant, apres }, now) {
  const jour = (x) => relDay(new Date(x.d), now), h = (t) => hm(new Date(t));
  const nom = coursDit((apres || avant).t);
  if (genre === "salle") return `${nom} ${jour(apres)} : ${salleDite(avant, apres)}`;
  if (genre === "annule") return `${nom} ${jour(avant)} à ${h(avant.d)} : annulé`;
  if (genre === "ajoute") return `${nom} ajouté : ${jour(apres)} à ${h(apres.d)}${apres.s.length ? `, ${salles(apres)}` : ""}`;
  const salle = apres.s.length && salles(avant) !== salles(apres) ? `, ${salles(apres)}` : "";
  if (avant.d === apres.d) return `${nom} ${jour(apres)} : fin à ${h(apres.f)} au lieu de ${h(avant.f)}${salle}`;
  if (sameDay(new Date(avant.d), new Date(apres.d))) return `${nom} ${jour(apres)} : ${h(avant.d)} → ${h(apres.d)}${salle}`;
  return `${nom} déplacé : ${jour(avant)} ${h(avant.d)} → ${jour(apres)} ${h(apres.d)}${salle}`;
}

function devoirDit({ genre, nom, cours, avant, apres }) {
  if (genre === "nouveau") return `Nouveau devoir${cours ? ` en ${codeDit(cours)}` : ""} : ${nom}`;
  const a = new Date(avant * 1000), b = new Date(apres * 1000);
  if (!avant) return `Date limite ajoutée : ${nom}, ${fDate.format(b)}`;
  if (!apres) return `Date limite retirée : ${nom}`;
  if (sameDay(a, b)) return `Date limite déplacée : ${nom}, ${fDate.format(b)}, ${hm(a)} → ${hm(b)}`;
  const memeMois = a.getMonth() === b.getMonth() && a.getFullYear() === b.getFullYear();
  return `Date limite déplacée : ${nom}, ${memeMois ? a.getDate() : fDate.format(a)} → ${fDate.format(b)}`;
}

function documentsDits(liste) {
  const ou = `en ${codeDit(liste[0].cours.short || liste[0].cours.name)}`;
  const n = liste.filter((x) => x.genre === "nouveau").length, m = liste.length - n;
  if (liste.length === 1) return `${n ? "Nouveau document" : "Document modifié"} ${ou} : ${liste[0].nom}`;
  const nouveaux = `${n} ${pluriel(n, "nouveau document", "nouveaux documents")}`;
  if (!m) return `${nouveaux} ${ou}`;
  return n ? `${nouveaux} et ${m} ${pluriel(m, "modifié", "modifiés")} ${ou}` : `${m} documents modifiés ${ou}`;
}

// { planning, notes: [{ code, n }], devoirs, documents } -> [{ icone, texte, href }], le plus urgent d'abord.
export function lignes({ planning, notes, devoirs, documents }, now) {
  const demain = addDays(now, 1);
  const proche = (x) => [x.avant, x.apres].some((c) => c && (sameDay(new Date(c.d), now) || sameDay(new Date(c.d), demain)));
  const debut = (x) => Math.min(...[x.avant, x.apres].filter(Boolean).map((c) => c.d));
  const cours = [...planning].sort((a, b) => debut(a) - debut(b)).map((x) => ({
    proche: proche(x), icone: "calendar", texte: planningDit(x, now), href: `#/planning?jour=${iso(new Date((x.apres || x.avant).d))}`,
  }));
  const parCours = new Map();
  for (const x of documents) parCours.set(x.cours.short, [...(parCours.get(x.cours.short) || []), x]);
  return [
    ...cours.filter((l) => l.proche),
    ...notes.map(({ code, n }) => ({ icone: "bars", texte: `${n === 1 ? "Nouvelle note" : `${n} nouvelles notes`} en ${codeDit(code)}`, href: "#/notes" })),
    ...devoirs.map((x) => ({ icone: "todo", texte: devoirDit(x), href: "#/devoirs" })),
    ...cours.filter((l) => !l.proche),
    ...[...parCours.values()].map((l) => ({ icone: "folder", texte: documentsDits(l), href: lienRessources(l[0].cours, l[0].cours.name) })),
  ];
}
