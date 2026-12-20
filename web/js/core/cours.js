/* Cours Moodle d'un créneau : code (R3.06 ou R306, S3.01, « SAÉ 3.01 » = S3.01), recherche du cours, liens vers Ressources.
   Partagé par la carte « DS à venir », la bulle des créneaux et la vue Ressources. Aucun import : tests/test_bulle.py l'exécute sous Node. */

// Le point est facultatif (ADE écrit « R311 », la démo « R3.11 ») et des lettres peuvent précéder le code : le nom court
// Moodle est « TBFTR305 ». Forme canonique : « R3.05 ».
const CODE = /(?<!\d)([RS])(\d)\.?(\d{2})(?!\d)|\bSA[ÉéEe]\s*(\d)\.?(\d{2})(?!\d)/i;

// « R3.06 Réseaux CM », « TD - R306 … G03 », « TBFTR306 » -> « R3.06 » ; « SAÉ 3.01 Projet » -> « S3.01 » ; sans code : « ».
export function courseCode(texte) {
  const m = CODE.exec(String(texte || ""));
  if (!m) return "";
  return m[1] ? `${m[1].toUpperCase()}${m[2]}.${m[3]}` : `S${m[4]}.${m[5]}`;
}

const norm = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[’‘]/g, "'").toLowerCase();

// « TD - SAÉ : Intitulé du projet G03 » -> « intitulé du projet » : les SAÉ n'ont pas toujours de code dans ADE.
function sujetSae(titre) {
  const m = /\bsae\s*:\s*(.+)$/.exec(norm(titre));
  const sujet = m ? m[1].replace(/\s+g\d+\b.*$/, "").trim() : "";
  return sujet.length >= 8 ? sujet : "";
}

// Le titre donne-t-il de quoi chercher un cours (un code, ou l'intitulé d'une SAÉ) ? Sinon inutile d'interroger Moodle.
export const cherchable = (titre) => Boolean(courseCode(titre) || sujetSae(titre));

// Cours dont le nom court (ou, à défaut, le code du nom) est celui demandé. `texte` : un code ou un nom court.
export function courseByCode(courses, texte) {
  const brut = String(texte || "").trim().toUpperCase();
  if (!brut) return null;
  const code = courseCode(brut) || brut;
  return courses.find((c) => (c.short || "").toUpperCase() === brut)
    || courses.find((c) => (c.short || "").toUpperCase() === code)
    || courses.find((c) => courseCode(c.short) === code || courseCode(c.name) === code) || null;
}

// Cours d'un créneau : par le code de son titre ; à défaut, pour une SAÉ sans code, par l'intitulé que le nom du cours reprend.
// null si rien ne correspond.
export function courseFor(courses, titre) {
  const code = courseCode(titre);
  if (code) return courseByCode(courses, code);
  const sujet = sujetSae(titre);
  return sujet ? courses.find((c) => norm(c.name).includes(sujet)) || null : null;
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
