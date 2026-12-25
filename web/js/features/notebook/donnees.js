/* Gemini Notebook : les appels au serveur, la réponse gardée une minute par matière, les vérifications chez Google et le
   suivi d'un envoi. Sans DOM : tests/test_notebook_front.py, tests/test_notebook_actualite.py. */
import { api, appel, dropStore, postJSON, store } from "../../core/api.js";
import { state } from "../../core/state.js";

export const CLE_RETOUR = "amphi.notebook.retour";      // où l'on était avant de partir chez Google
export const CLE_MATIERE = "amphi.notebook.matiere";   // ce que « Créer mon notebook » demandait : « identifiant:heure »
export const GARDE = 60000;
export const RYTHME = 1000;                             // entre deux nouvelles d'un envoi
// intervalle : jamais deux vérifications d'une matière plus rapprochées. suiviAuto : sans fenêtre ouverte, un envoi
// automatique se relit vite. Les tests raccourcissent les deux.
// revision : la page Révision ne revérifie pas une matière avant une minute.
export const reglages = { intervalle: 10000, suiviAuto: 3000, revision: 60000 };
const ECHECS_MAX = 5;

const adresse = (id) => `/api/notebook/cours?id=${id}`;
const age = (id) => ages.get(id) || 0;
const vieillir = (id) => ages.set(id, age(id) + 1);
const vus = new Map();          // cours -> dernière réponse, pour redessiner sans attendre
const perdus = new Set();       // cours dont Google n'a plus le notebook, tant qu'on ne l'a pas oublié
const verifie = new Map();      // cours -> { quand, propre } : la dernière vérification, et si Google avait répondu sans réserve
const enVol = new Map();        // cours -> vérification partie, pas encore revenue
const ages = new Map();         // cours -> change à chaque envoi ou oubli : une réponse partie avant ne vaut plus
export const aVoir = new Map(); // cours -> « manuel » ou « auto » : un envoi dont le résultat n'a pas encore été montré
let suiveur = null;             // la ligne ou le bouton affichés

export const surChangement = (fn) => { suiveur = fn; };
export const connu = (id) => vus.get(id) || null;
export const perdu = (id) => perdus.has(id);

const garder = (id, d) => { store[adresse(id)] = { t: Date.now(), p: Promise.resolve(d), panne: false }; };

// Ce que Google vient d'apprendre sur la connexion vaut pour toute l'appli : les Réglages la lisent dans /api/me.
export function noterConnexion(d) {
  const nb = state.me?.notebook;
  if (nb && d) Object.assign(nb, { connecte: d.connecte, expire: !!d.expire });
}

function memoriser(id, d) {
  noterConnexion(d);
  vus.set(id, d);
  garder(id, d);
  suiveur?.(id);
  return d;
}

// La réponse d'un cours, ou null si elle ne vient pas : une erreur ici ne casse jamais Ressources, et se retient aussi.
export async function lire(id) {
  try {
    const d = await api(adresse(id), { maxAge: GARDE });
    if (d) vus.set(id, d); else vus.delete(id);
    return d;
  } catch (e) {
    vus.delete(id);
    if (e.code !== "login_required") garder(id, null);
    return null;
  }
}

export const relire = async (id) => memoriser(id, await api(adresse(id), { maxAge: 0 }));

// Avec une vraie relecture du notebook chez Google. Une seule à la fois par matière : les suivantes attendent la même.
export function verifier(id) {
  if (enVol.has(id)) return enVol.get(id);
  const depart = age(id), passage = { quand: Date.now(), propre: false };
  verifie.set(id, passage);
  const p = api(`${adresse(id)}&verifier=1`, { maxAge: 0 }).then((d) => {
    if (depart !== age(id)) return vus.get(id) || d;    // un envoi est parti, ou le notebook a été oublié : déjà vieux
    passage.propre = !d.panne;
    if (d.panne?.code === "introuvable") perdus.add(id);
    else if (!d.panne && d.connecte && d.envoi?.etat !== "en_cours") perdus.delete(id);    // Google a vraiment été relu
    return memoriser(id, d);
  }).finally(() => { if (enVol.get(id) === p) enVol.delete(id); });
  enVol.set(id, p);
  return p;
}

// Temps à laisser passer avant de revérifier ; 0 : maintenant.
export const attente = (id, ecart = reglages.intervalle) => Math.max(0, (verifie.get(id)?.quand || -Infinity) + ecart - Date.now()) || 0;
export const vientDEtreVerifie = (id) => !!verifie.get(id)?.propre && attente(id) > 0;

// En arrière-plan : seulement si un notebook existe, Google connecté, aucun envoi, et pas trop tôt.
export async function controler(id) {
  let d = vus.get(id);
  if (d?.envoi?.etat === "en_cours") d = await relire(id);     // local : l'envoi est peut-être fini
  if (!d?.connecte || !d.lien || d.envoi?.etat === "en_cours" || attente(id)) return;
  await verifier(id);
}

// L'envoi automatique : le serveur choisit les documents. Rien sur un notebook douteux. Renvoie l'envoi parti, ou null.
export async function envoyerSeul(id) {
  const d = vus.get(id);
  if (!d?.auto || !d.connecte || !d.lien || d.panne || perdus.has(id) || !d.compte.nouveaux || d.envoi?.etat === "en_cours") return null;
  if (verifie.has(id) && !verifie.get(id).propre) return null;
  const { envoi } = await postJSON("/api/notebook/envoyer", { cours: id, auto: true });
  if (!envoi) return null;
  vieillir(id);
  aVoir.set(id, "auto");
  noterEnvoi(id, envoi);
  return envoi;
}

export async function reglerAuto(id, actif) {
  await postJSON("/api/notebook/auto", { cours: id, actif });
  const d = vus.get(id);
  if (d) d.auto = actif;        // le même objet que celui gardé
}

export function noterEnvoi(id, envoi) {
  if (envoi.etat === "introuvable") perdus.add(id);
  const d = vus.get(id);
  if (d) d.envoi = envoi;       // le même objet que celui gardé
  suiveur?.(id);
}

export async function envoyer(id, cles) {
  const { envoi } = await postJSON("/api/notebook/envoyer", { cours: id, cles });
  vieillir(id);
  aVoir.set(id, "manuel");
  noterEnvoi(id, envoi);
  return envoi;
}

export const arreter = () => postJSON("/api/notebook/annuler");

export async function oublier(id) {
  await postJSON("/api/notebook/oublier", { cours: id });
  vieillir(id);
  verifie.delete(id);
  enVol.delete(id);
  aVoir.delete(id);
  perdus.delete(id);
  vus.delete(id);
  delete store[adresse(id)];
}

// Google déconnecté : ce qui était gardé ne vaut plus.
export function oublierTout() {
  [...vus.keys(), ...enVol.keys()].forEach(vieillir);
  [vus, perdus, verifie, enVol, aVoir].forEach((x) => x.clear());
  dropStore("/api/notebook/");
}

// `matiere` : celle dont la fenêtre d'envoi devra s'ouvrir au retour. Sans elle, une ancienne demande abandonnée s'efface.
export async function connecter(retour, matiere) {
  const { url } = await postJSON("/api/notebook/connexion");
  try {
    sessionStorage.setItem(CLE_RETOUR, retour);
    if (matiere) sessionStorage.setItem(CLE_MATIERE, `${matiere}:${Date.now()}`); else sessionStorage.removeItem(CLE_MATIERE);
  } catch { /* sans stockage : retour sur Réglages */ }
  location.assign(url);                                 // même onglet : Google renvoie ensuite vers l'appli
}

async function lireEnvoi() {
  const r = await appel("/api/notebook/envoi");
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.error) throw Object.assign(new Error(d.error || `HTTP ${r.status}`), { code: d.code });
  return d.envoi;
}

// Demande des nouvelles de l'envoi tant qu'il tourne, une requête après l'autre. Renvoie de quoi arrêter.
export function suivre(recevoir, { delai = RYTHME, erreur } = {}) {
  let arrete = false, minuteur, echecs = 0;
  const plus = () => { minuteur = setTimeout(tour, delai); };
  async function tour() {
    let envoi;
    try {
      envoi = await lireEnvoi();
    } catch (e) {
      if (arrete) return;
      if (e.code !== "login_required" && ++echecs < ECHECS_MAX) { plus(); return; }
      arrete = true;
      erreur?.(e);
      return;
    }
    if (arrete) return;                                 // réponse arrivée après la fermeture
    echecs = 0;
    recevoir(envoi);
    if (!arrete && envoi?.etat === "en_cours") plus();
  }
  plus();
  return () => { arrete = true; clearTimeout(minuteur); };
}
