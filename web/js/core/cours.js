/* Cours Moodle d'un créneau : code (R3.06, S3.01, « SAÉ 3.01 » = S3.01), recherche du cours, liens vers Ressources.
   Partagé par la carte « DS à venir », la bulle des créneaux et la vue Ressources. Aucun import : tests/test_bulle.py l'exécute sous Node. */

const CODE = /\b[RS]\d\.\d{2}\b|\bSA[ÉéEe]\s*(\d)\.(\d{2})\b/i;

// « R3.06 Réseaux CM » -> « R3.06 » ; « SAÉ 3.01 Projet » -> « S3.01 » ; sans code : « ».
export function courseCode(texte) {
  const m = CODE.exec(String(texte || ""));
  return m ? (m[1] ? `S${m[1]}.${m[2]}` : m[0].toUpperCase()) : "";
}

// Cours dont le nom court (ou, à défaut, le code du nom) est celui demandé. `texte` : un code ou un nom court.
export function courseByCode(courses, texte) {
  const brut = String(texte || "").trim().toUpperCase();
  const code = courseCode(brut) || brut;
  if (!code) return null;
  return courses.find((c) => (c.short || "").toUpperCase() === code)
    || courses.find((c) => courseCode(c.short) === code || courseCode(c.name) === code) || null;
}

// Cours d'un créneau d'après le code de son titre ; null sans code ou si Moodle ne connaît pas ce code.
export function courseFor(courses, titre) {
  const code = courseCode(titre);
  return code ? courseByCode(courses, code) : null;
}

const items = (course) => (course.sections || []).flatMap((s) => s.items || []);
const hasItems = (course, cat) => items(course).some((it) => !cat || it.category === cat);

// Type ADE du créneau -> catégorie de la vue Ressources (CM, TD, TP) ; « » pour les autres.
export const catOf = (type) => (["CM", "TD", "TP"].includes(type) ? type : "");

export function lienRessources(course, titre, cat = "") {
  const code = course.short || courseCode(titre);
  return `#/ressources?cours=${encodeURIComponent(code)}${cat ? `&cat=${cat}` : ""}`;
}

// Lien « Annales » d'un DS : seulement si le cours a des documents d'examen (sinon la vue serait vide).
export function lienAnnales(courses, titre) {
  const course = courseFor(courses, titre);
  return course && hasItems(course, "Examen") ? lienRessources(course, titre, "Examen") : "";
}

// Liens de la bulle d'un créneau. `note` explique l'absence de lien : jamais de lien vers une page vide.
export function liensCours(ev, courses) {
  const course = courseFor(courses, ev.title);
  if (!course) return { liens: [], note: "Aucun cours Moodle associé à ce créneau." };
  if (!hasItems(course)) return { liens: [], note: "Pas encore de documents sur Moodle pour ce cours." };
  const cat = catOf(ev.type);
  const liens = [{ label: "Ressources du cours", href: lienRessources(course, ev.title, cat && hasItems(course, cat) ? cat : "") }];
  const annales = ev.type === "Examen" ? lienAnnales(courses, ev.title) : "";
  if (annales) liens.push({ label: "Annales", href: annales });
  return { liens, note: "" };
}
