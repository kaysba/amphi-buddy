/* Gemini Notebook depuis Ressources : le HTML de la ligne et des écrans de la fenêtre (les clics sont dans entree.js et modale.js).
   Sans DOM : tests/test_notebook_front.py. */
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

const s = (n) => (n > 1 ? "s" : "");
const pl = (n, mot) => `${n} ${mot}${s(n)}`;
const envoyable = (x) => x.etat !== "refuse" && x.etat !== "envoye" && x.etat !== "traitement";   // le serveur saute ceux déjà là
const bouton = (action, texte, classe = "btn") => `<button class="${classe}" type="button" data-nbk="${action}">${texte}</button>`;
const ouvrirCarnet = (lien, attributs = "") => `<a class="btn" href="${esc(lien)}" target="_blank" rel="noopener noreferrer"${attributs}>${icon("external")}Ouvrir mon notebook</a>`;
const anciens = (d) => (d.anciens.length ? `<p class="nbk-note">Retire l'ancienne version dans Gemini Notebook : ${d.anciens.map((t) => esc(t)).join(", ")}</p>` : "");

/* ── La ligne sous le titre ────────────────────────────── */
export function ligneHTML(d, ident, { perdu = false, message = "" } = {}) {
  const acceptes = d.documents.filter((x) => x.etat !== "refuse").length;
  if (!acceptes) return "";
  const rendre = (phrase, actions, erreur = "") => `<div class="nbk-ligne"><p>${phrase}</p><div class="nbk-actions">${actions}</div>${erreur ? `<p class="check bad" role="alert">${esc(erreur)}</p>` : ""}</div>`;
  if (!d.connecte) return rendre("Révise cette matière avec Gemini Notebook.", bouton("connecter", "Connecter"), message);
  const e = d.envoi;
  if (e?.etat === "en_cours" && e.cours === ident) return rendre(`Envoi : ${e.faits} sur ${e.total}.`, bouton("voir", "Voir"));
  if (!d.lien) return rendre(`${pl(acceptes, "document")} ${acceptes > 1 ? "peuvent" : "peut"} aller dans Gemini Notebook.`, bouton("creer", "Créer mon notebook"));
  if (perdu) return rendre("Ce notebook n'existe plus.", bouton("voir", "Voir"));
  const { nouveaux, modifies } = d.compte;
  const carnet = ouvrirCarnet(d.lien, ' data-nbk="ouvrir"');
  if (nouveaux || modifies) {
    const quoi = [nouveaux ? `${nouveaux} ${nouveaux > 1 ? "nouveaux" : "nouveau"}` : "", modifies ? pl(modifies, "modifié") : ""].filter(Boolean);
    return rendre(`${quoi.join(", ")}.`, carnet + bouton("envoyer", "Envoyer les nouveautés"));
  }
  return rendre(d.occupees ? `Ton notebook contient ${pl(d.occupees, "document")}.` : "Ton notebook ne contient pas encore de document.", carnet);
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
export const connexionHTML = (d) => ({
  corps: `${d.panne ? `<div class="err">${esc(d.panne.message)}</div>` : ""}<p>Révise cette matière avec Gemini Notebook.</p>`,
  pied: fermer + bouton("connecter", "Connecter", "btn primary"),
});
export const introuvableHTML = () => ({
  corps: '<div class="err">Ce notebook n\'existe plus.</div>',
  pied: fermer + bouton("nouveau", "Créer un nouveau notebook", "btn primary"),
});

/* ── Choix ─────────────────────────────────────────────── */
export const aEnvoyer = (d, choix) => d.documents.filter((x) => choix.has(x.cle) && envoyable(x)).map((x) => x.cle);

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

export function choixHTML(d, choix, { autre = false } = {}) {
  const c = compte(d, choix);
  const groupes = GROUPES.map(([cat, label]) => {
    const docs = d.documents.filter((x) => x.cat === cat);
    return docs.length ? `<h3>${label}</h3>${docs.map((x) => ligne(x, choix.has(x.cle))).join("")}` : "";
  }).join("");
  return {
    corps: `${d.panne ? `<div class="err">${esc(d.panne.message)}<p>${bouton("recharger", "Réessayer")}</p></div>` : ""}
      ${autre ? '<p class="nbk-note">Un envoi est en cours pour une autre matière : attends qu\'il finisse.</p>' : ""}
      <div class="rev-docs">${groupes}</div>${anciens(d)}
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
  const suite = fini ? (echecs.length ? SUITES.panne : null) : SUITES[envoi.etat];
  return {
    corps: `${fini ? "" : `<div class="err">${esc(envoi.message)}</div>`}${bilan ? `<p class="nbk-bilan">${bilan}</p>` : ""}
      ${echecs.length ? `<ul class="nbk-echecs">${echecs.map((x) => `<li>${esc(x.titre)} : ${esc(x.raison || "échec")}</li>`).join("")}</ul>` : ""}
      ${anciens(d)}
      ${d.lien ? `<p>${ouvrirCarnet(d.lien)}</p><p class="rev-petit">Page introuvable ? Choisis le bon compte Google en haut à droite.</p>` : ""}`,
    pied: fermer + (suite ? bouton(suite[0], suite[1], "btn primary") : ""),
  };
}
