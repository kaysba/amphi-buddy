/* Page Révision : son HTML. Les données et les clics sont dans matieres.js. Sans DOM : tests/test_revision.py. */
import { lienRessources } from "../../core/cours.js";
import { cap, hm, longDay } from "../../core/dates.js";
import { esc } from "../../core/dom.js";
import { dsTitle, echeance, lienDS, urgence } from "../../core/ds.js";
import { subjStyle, subjectOf } from "../../core/subjects.js";
import { AUTRE_COMPTE, EXPIREE, avance } from "../notebook/vues.js";

export const DS_MONTRES = 5;

const s = (n) => (n > 1 ? "s" : "");
const documents = (n) => `${n} document${s(n)}`;

/* ── La connexion ──────────────────────────────────────── */
// Expirée : l'étudiant connaît déjà les trois étapes, on lui propose seulement de revenir.
export const connexionHTML = (erreur, expire) => `${expire ? `<h2 id="rv-t-connexion">${EXPIREE}</h2>
  <button class="btn primary" type="button" data-rv="connecter">Reconnecter</button>` : `<h2 id="rv-t-connexion">Révise avec Gemini, à partir de tes cours.</h2>
  <ol class="rv-etapes"><li>Connecte Google</li><li>Envoie tes cours</li><li>Révise</li></ol>
  <p class="rv-petit">Prends ton compte Google personnel, pas celui de la fac.</p>
  <button class="btn primary" type="button" data-rv="connecter">Connecter Google</button>`}
  ${erreur ? `<p class="check bad" role="alert">${esc(erreur)}</p>` : ""}`;

/* ── Les prochains DS ──────────────────────────────────── */
function ligneDS(ds, i) {
  const titre = dsTitle(ds.title), now = new Date();
  return `<li class="rv-ds subj" style="${subjStyle(subjectOf(titre))}">
    <div class="rv-quoi"><a class="rv-nom" href="${esc(lienDS(ds))}">${esc(titre)}</a>
      <p class="rv-petit">${esc(cap(longDay(ds.s)))}, ${hm(ds.s)} · <span class="rv-rebours ${urgence(ds, now)}" data-rebours="${i}">${esc(echeance(ds, now))}</span></p></div>
    <div class="rv-actions" data-acte="${i}"></div></li>`;
}

// Le seul bouton d'un DS : « Réviser » si sa matière a un notebook (`idCours`), sinon « Préparer ».
export function acteHTML(ds, i, idCours) {
  const nom = esc(dsTitle(ds.title));
  return idCours ? `<button class="btn primary" type="button" data-rv="reviser" data-id="${idCours}" data-ds="${i}">Réviser<span class="sr"> pour ${nom}</span></button>`
    : `<a class="btn" href="${esc(lienDS(ds))}">Préparer<span class="sr"> le DS ${nom}</span></a>`;
}

export function dsHTML(liste, { tout = false } = {}) {
  if (!liste.length) return '<div class="empty">Aucun DS dans les deux prochains mois.</div>';
  const montres = tout ? liste : liste.slice(0, DS_MONTRES), reste = liste.length - montres.length;
  return `<ul class="rv-lignes">${montres.map(ligneDS).join("")}</ul>
    ${reste ? `<button class="btn ghost rv-plus" type="button" data-rv="autres">Voir les autres (${reste})</button>` : ""}`;
}

/* ── Mes matières ──────────────────────────────────────── */
const matiereHTML = (c) => `<li class="rv-matiere subj" style="${subjStyle(subjectOf(c.name, c.short))}" data-cours="${c.id}">
  <div class="rv-quoi"><a class="rv-nom" href="${esc(lienRessources(c, ""))}">${esc(c.name)}</a></div><div class="rv-etat" data-etat="${c.id}"></div></li>`;

// Les lignes sont posées une fois ; matieres.js remplit ensuite chaque état, et ne redessine que ceux qui changent.
export function listeHTML(matieres, sans, deplie) {
  if (!matieres.length && !sans.length) return '<div class="empty">Aucun cours Moodle pour le moment.</div>';
  return `<ul class="rv-lignes rv-liste">${matieres.map(matiereHTML).join("")}</ul>
    ${sans.length ? `<details class="rv-sans"${deplie ? " open" : ""}><summary>Sans document utilisable (${sans.length})</summary><ul class="rv-lignes">${sans.map(matiereHTML).join("")}</ul></details>` : ""}`;
}

export const renvoiHTML = '<p>Tes cours sont dans <a class="linkish" href="#/ressources">Ressources</a>.</p>';

/* m : la ligne de /api/notebook/matieres. `nom` complète les boutons pour un lecteur d'écran. */
export function etatHTML(m, { connecte, envoi, perdu, nom = "" }) {
  const bouton = (action, texte, classe = "btn") => `<button class="${classe}" type="button" data-rv="${action}" data-id="${m.id}">${texte}<span class="sr"> : ${esc(nom)}</span></button>`;
  const dire = (phrase, ...boutons) => `<p>${phrase}</p>${boutons.length ? `<div class="rv-actions">${boutons.join(" ")}</div>` : ""}`;

  if (m.erreur) return dire("Ce cours n'a pas pu être lu.");
  if (envoi?.etat === "en_cours" && envoi.cours === m.id) return dire(avance(envoi), bouton("voir", "Voir"));
  if (m.lien && perdu) return dire(`Ton notebook n'est plus accessible. ${AUTRE_COMPTE}`,
    bouton("nouveau", "Créer un nouveau notebook"), bouton("compte", "Changer de compte", "btn ghost"));
  if (!m.lien) return dire(`${documents(m.acceptes)} à envoyer`, bouton("creer", "Créer mon notebook"));
  if (!m.occupees) return dire("Aucun document envoyé", bouton("choisir", "Choisir les documents"));
  const { nouveaux, modifies } = m.compte;
  const quoi = [nouveaux ? `${nouveaux} ${nouveaux > 1 ? "nouveaux" : "nouveau"}` : "", modifies ? `${modifies} modifié${s(modifies)}` : ""].filter(Boolean).join(", ");
  return dire(`${documents(m.occupees)}${quoi ? ` · ${quoi}` : ""}`, bouton("reviser", "Réviser"),
    ...(quoi && connecte ? [bouton("envoyer", "Envoyer les nouveautés", "btn ghost")] : []));
}
