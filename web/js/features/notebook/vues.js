/* Gemini Notebook : le HTML de la ligne de Ressources, du bloc de la page d'un DS et des écrans de la fenêtre d'envoi (les
   clics sont dans entree.js, modale.js et choix.js). Sans DOM : tests/test_notebook_front.py. */
import { skel } from "../../core/api.js";
import { esc } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { taille } from "../reviser/documents.js";

const PLACES = 50;
const GROUPES = [["Examen", "Annales"], ["CM", "Cours"], ["TD", "TD"], ["TP", "TP"], ["Autre", "Autres"]];
const ETATS = {
  nouveau: "Nouveau", modifie: "Modifié", envoye: "Dans ton notebook", traitement: "Google le prépare",
  echec: "Google n'a pas pu le lire", retire: "Retiré de ton notebook", en_attente: "En attente", en_cours: "Envoi…",
};
const TROP = "Gemini Notebook accepte 50 documents en gratuit, 100 avec l'offre Plus.";
// Refus qui demande une action ailleurs : le serveur donne la clé, les adresses sont ici.
const AIDES = {
  ouvrir: ["Ouvrir Gemini Notebook", "https://notebook.google.com"],
  activer: ["Activer dans Google Cloud", "https://console.cloud.google.com/apis/library/notebook.googleapis.com"],
};

export const EXPIREE = "Ta connexion à Google a expiré.";
export const AUTRE_COMPTE = "Tu as peut-être choisi un autre compte Google.";

const s = (n) => (n > 1 ? "s" : "");
const pl = (n, mot) => `${n} ${mot}${s(n)}`;
const envoyable = (x) => x.etat !== "refuse" && x.etat !== "envoye" && x.etat !== "traitement";   // le serveur saute ceux déjà là
const bouton = (action, texte, classe = "btn") => `<button class="${classe}" type="button" data-nbk="${action}">${texte}</button>`;
const dehors = (adresse, texte) => `<a class="btn" href="${esc(adresse)}" target="_blank" rel="noopener noreferrer">${icon("external")}${texte}</a>`;
export const ouvrirCarnet = (lien) => dehors(lien, "Ouvrir mon notebook");
const anciens = (d) => (d.anciens.length ? `<p class="nbk-note">Retire l'ancienne version dans Gemini Notebook : ${d.anciens.map((t) => esc(t)).join(", ")}</p>` : "");

/* ── La ligne et le bloc de la page DS ─────────────────── */
const enLigne = (phrase, actions, erreur = "") => `<div class="nbk-ligne"><p>${phrase}</p><div class="nbk-actions">${actions}</div>${erreur ? `<p class="check bad" role="alert">${esc(erreur)}</p>` : ""}</div>`;
const disparu = () => enLigne(`Ton notebook n'est plus accessible. ${AUTRE_COMPTE}`,
  bouton("nouveau", "Créer un nouveau notebook") + bouton("compte", "Changer de compte", "btn ghost"));
const reconnecter = () => enLigne(EXPIREE, bouton("connecter", "Reconnecter"));
const enRoute = (e, ident) => e?.etat === "en_cours" && e.cours === ident;
const suivreEnvoi = (e) => enLigne(avance(e), bouton("voir", "Voir"));
function nouveautes({ compte: { nouveaux, modifies } }) {
  const quoi = [nouveaux ? `${nouveaux} ${nouveaux > 1 ? "nouveaux" : "nouveau"}` : "", modifies ? pl(modifies, "modifié") : ""].filter(Boolean).join(", ");
  return quoi ? `${quoi}.` : "";
}

export function ligneHTML(d, ident, { perdu = false, message = "" } = {}) {
  const acceptes = d.documents.filter((x) => x.etat !== "refuse").length;
  if (!acceptes) return "";
  const aCreer = (erreur) => enLigne(`${pl(acceptes, "document")} ${acceptes > 1 ? "peuvent" : "peut"} aller dans Gemini Notebook.`, bouton("creer", "Créer mon notebook"), erreur);
  if (!d.connecte) {
    if (!d.lien) return aCreer(message);
    return d.expire ? enLigne(EXPIREE, bouton("connecter", "Reconnecter"), message)
      : enLigne("Révise cette matière avec Gemini Notebook.", bouton("connecter", "Connecter"), message);
  }
  if (enRoute(d.envoi, ident)) return suivreEnvoi(d.envoi);
  if (!d.lien) return aCreer();
  if (perdu) return disparu();
  const quoi = nouveautes(d);
  if (quoi) return enLigne(quoi, ouvrirCarnet(d.lien) + bouton("envoyer", "Envoyer les nouveautés"));
  return enLigne(d.occupees ? `Ton notebook contient ${pl(d.occupees, "document")}.` : "Ton notebook ne contient pas encore de document.",
    ouvrirCarnet(d.lien) + bouton("voir", "Voir les documents", "btn ghost"));
}

// Page d'un DS : rien tant que la matière n'a pas de notebook.
export function dsHTML(d, ident, { perdu = false } = {}) {
  if (!d.lien) return "";
  if (perdu) return disparu();
  const reviser = bouton("reviser", "Réviser dans mon notebook", "btn primary");
  if (!d.connecte) return reviser + (d.expire ? reconnecter() : "");
  if (enRoute(d.envoi, ident)) return reviser + suivreEnvoi(d.envoi);
  const quoi = nouveautes(d);
  return reviser + (quoi ? enLigne(quoi, bouton("envoyer", "Envoyer les nouveautés")) : "");
}

/* ── La fenêtre ────────────────────────────────────────── */
export const cadreHTML = () => `<header class="modal-head"><div><h2 id="nbk-titre" tabindex="-1">Envoyer dans Gemini Notebook</h2><p id="nbk-sous"></p></div>
  <button class="btn icon" type="button" data-nbk="fermer" aria-label="Fermer">${icon("close")}</button></header>
  <div class="modal-form" id="nbk-corps"></div>
  <div class="err nbk-erreur" id="nbk-erreur" role="alert" hidden></div>
  <p class="sr" role="status" id="nbk-annonce"></p>
  <footer class="modal-foot" id="nbk-pied"></footer>`;

const fermer = bouton("fermer", "Fermer");
export const chargementHTML = () => ({ corps: skel(4), pied: fermer });
export const erreurHTML = (message) => ({ corps: `<div class="err">${esc(message)}</div>`, pied: fermer + bouton("recharger", "Réessayer", "btn primary") });
// Expirée : la panne dirait la même chose, elle n'est pas répétée.
export const connexionHTML = (d) => ({
  corps: d.expire ? `<p>${EXPIREE}</p>`
    : `${d.panne ? `<div class="err">${esc(d.panne.message)}</div>` : ""}<p>Révise cette matière avec Gemini Notebook.</p>`,
  pied: fermer + bouton("connecter", d.expire ? "Reconnecter" : "Connecter", "btn primary"),
});
export const introuvableHTML = () => ({
  corps: `<div class="err">Ton notebook n'est plus accessible.</div><p>${AUTRE_COMPTE}</p>`,
  pied: fermer + bouton("compte", "Changer de compte") + bouton("nouveau", "Créer un nouveau notebook", "btn primary"),
});

/* ── Choix ─────────────────────────────────────────────── */
export const cochables = (d) => d.documents.filter(envoyable).map((x) => x.cle);
export const aEnvoyer = (d, choix) => cochables(d).filter((cle) => choix.has(cle));

export function compte(d, choix) {
  const n = aEnvoyer(d, choix).length;
  return {
    n, phrase: n ? `${pl(n, "document")} choisi${s(n)}.` : "Aucun document choisi.",
    alerte: d.occupees + n > PLACES ? TROP : "", bouton: n ? `Envoyer ${pl(n, "document")}` : "Envoyer",
  };
}

function ligne(x, coche) {
  const type = x.nom.includes(".") ? x.nom.split(".").pop().toLowerCase() : "";
  const infos = x.etat === "refuse" ? x.raison : [ETATS[x.etat], type, x.taille ? taille(x.taille) : ""].filter(Boolean).join(" · ");
  return `<label class="rev-doc${x.etat === "refuse" ? " off" : ""}"><input type="checkbox" data-cle="${esc(x.cle)}"${!envoyable(x) ? " disabled" : coche ? " checked" : ""}>
    <span>${esc(x.titre)}<span class="rev-petit">${esc(infos)}</span></span></label>`;
}

export const AUTO_NOTE = "Les nouveaux documents que tu décoches ici partiront aussi.";
const outil = (action, texte, inutile) => `<button class="btn ghost" type="button" data-nbk="${action}" aria-disabled="${inutile}">${texte}</button>`;
function autoHTML(d) {
  if (!d.lien && !d.auto) return "";     // un notebook oublié laisse le réglage actif : il doit rester visible
  return `<div><label class="rev-case"><input type="checkbox" id="nbk-auto"${d.auto ? " checked" : ""}><span>Envoyer tout seul les nouveaux documents de cette matière<span class="rev-petit">Ils partent quand tu ouvres la matière dans Ressources ou la page d'un de ses DS.</span></span></label>
      <p class="rev-petit nbk-auto-note" id="nbk-auto-note"${d.auto ? "" : " hidden"}>${AUTO_NOTE}</p></div>`;
}

export function choixHTML(d, choix, { autre = false } = {}) {
  const c = compte(d, choix);
  const groupes = GROUPES.map(([cat, label]) => {
    const docs = d.documents.filter((x) => x.cat === cat);
    return docs.length ? `<h3>${label}</h3>${docs.map((x) => ligne(x, choix.has(x.cle))).join("")}` : "";
  }).join("");
  return {
    corps: `${d.panne ? `<div class="err">${esc(d.panne.message)}<p>${bouton("recharger", "Réessayer")}</p></div>` : ""}
      ${autre ? '<p class="nbk-note">Un envoi est en cours pour une autre matière : attends qu\'il finisse.</p>' : ""}
      <div class="nbk-outils">${outil("tout", "Tout cocher", c.n === cochables(d).length)}${outil("rien", "Tout décocher", !c.n)}</div>
      <div class="rev-docs">${groupes}</div>${anciens(d)}${autoHTML(d)}
      <p class="rev-petit">Ces documents partent chez Google, dans ton compte. Rien d'autre n'est envoyé. Ils appartiennent à tes profs : ne partage pas ton notebook publiquement.</p>`,
    pied: `<p class="rev-petit nbk-compte"><span id="nbk-compte">${c.phrase}</span> <span id="nbk-trop">${c.alerte}</span></p>${bouton("fermer", "Annuler")}
      <button class="btn primary" type="button" id="nbk-envoyer" data-nbk="envoyer"${!c.n || autre ? " disabled" : ""}>${c.bouton}</button>`,
  };
}

/* ── Envoi ─────────────────────────────────────────────── */
// [clé, titre] des documents de l'envoi, dans l'ordre du cours.
export function lignesEnvoi(d, envoi) {
  const connus = d.documents.filter((x) => envoi.documents[x.cle]).map((x) => [x.cle, x.titre]);
  const autres = Object.keys(envoi.documents).filter((c) => !d.documents.some((x) => x.cle === c)).map((c) => [c, c]);
  return [...connus, ...autres];
}

export const libelle = (e) => (e.etat === "echec" ? e.raison || "Échec" : ETATS[e.etat] || "");
export const avance = (envoi) => `Envoi : ${envoi.faits} sur ${envoi.total}.`;

export function envoiHTML(d, envoi) {
  return {
    corps: `<p class="nbk-avance" id="nbk-avance">${avance(envoi)}</p>
      <progress id="nbk-barre" max="${envoi.total}" value="${envoi.faits}" aria-label="Documents traités"></progress>
      <ul class="nbk-liste">${lignesEnvoi(d, envoi).map(([cle, titre], i) => `<li><span>${esc(titre)}</span><span class="rev-petit" id="nbk-e${i}">${esc(libelle(envoi.documents[cle]))}</span></li>`).join("")}</ul>
      <p class="rev-petit">Tu peux fermer cette fenêtre, l'envoi continue.</p>`,
    pied: `<p class="rev-petit nbk-compte" id="nbk-arret"></p>${fermer}<button class="btn" type="button" id="nbk-arreter" data-nbk="arreter">Arrêter</button>`,
  };
}

/* ── Résultat ──────────────────────────────────────────── */
const SUITES = {
  limite: ["reessayer", "Réessayer"], panne: ["reessayer", "Réessayer"], deconnecte: ["connecter", "Connecter"],
  session: ["reconnecter", "Me reconnecter"], annule: ["retour", "Revoir les documents"],
};

export function finHTML(d, envoi) {
  const docs = lignesEnvoi(d, envoi).map(([cle, titre]) => ({ titre, ...envoi.documents[cle] }));
  const prets = docs.filter((x) => x.etat === "envoye").length, encore = docs.filter((x) => x.etat === "traitement").length;
  const echecs = docs.filter((x) => x.etat === "echec"), fini = envoi.etat === "fini";
  const bilan = [prets ? `${pl(prets, "document")} prêt${s(prets)}.` : "", encore ? `Google en prépare encore ${encore}.` : ""].filter(Boolean).join(" ")
    || (fini && !echecs.length ? "Rien de nouveau à envoyer." : "");
  const expiree = envoi.etat === "deconnecte" && d.expire;
  const suite = fini ? (echecs.length ? SUITES.panne : null) : expiree ? ["connecter", "Reconnecter"] : SUITES[envoi.etat];
  const reviser = fini && d.lien && (prets || !echecs.length);    // même avec des échecs, dès qu'un document est prêt
  const aide = AIDES[envoi.aide];
  return {
    corps: `${fini ? "" : `<div class="err">${esc(envoi.message)}${aide ? `<p>${dehors(aide[1], aide[0])}</p>` : ""}</div>`}${bilan ? `<p class="nbk-bilan">${bilan}</p>` : ""}
      ${echecs.length ? `<ul class="nbk-echecs">${echecs.map((x) => `<li>${esc(x.titre)} : ${esc(x.raison || "échec")}</li>`).join("")}</ul>` : ""}
      ${anciens(d)}
      ${d.lien ? `<p>${ouvrirCarnet(d.lien)}</p><p class="rev-petit">Page introuvable ? Choisis le bon compte Google en haut à droite.</p>` : ""}`,
    pied: fermer + (suite ? bouton(suite[0], suite[1], reviser ? "btn" : "btn primary") : "") + (reviser ? bouton("reviser", "Réviser", "btn primary") : ""),
  };
}
