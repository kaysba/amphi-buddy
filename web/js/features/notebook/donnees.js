/* Gemini Notebook depuis Ressources : les appels au serveur, la réponse gardée une minute par matière et le suivi d'un envoi.
   Sans DOM : tests/test_notebook_front.py. */
import { api, appel, dropStore, postJSON, store } from "../../core/api.js";

export const CLE_RETOUR = "amphi.notebook.retour";      // où l'on était avant de partir chez Google
export const GARDE = 60000;
export const RYTHME = 1000;                             // entre deux nouvelles d'un envoi
const ECHECS_MAX = 5;

const adresse = (id) => `/api/notebook/cours?id=${id}`;
const vus = new Map();          // cours -> dernière réponse, pour redessiner sans attendre
const perdus = new Set();       // cours dont Google n'a plus le notebook, tant qu'on ne l'a pas oublié
let suiveur = null;             // la ligne affichée

export const surChangement = (fn) => { suiveur = fn; };
export const connu = (id) => vus.get(id) || null;
export const perdu = (id) => perdus.has(id);

const garder = (id, d) => { store[adresse(id)] = { t: Date.now(), p: Promise.resolve(d), panne: false }; };

function memoriser(id, d) {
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

// Avec une vraie relecture du notebook chez Google : la fenêtre seulement.
export async function verifier(id) {
  const d = await api(`${adresse(id)}&verifier=1`, { maxAge: 0 });
  if (d.panne?.code === "introuvable") perdus.add(id); else if (!d.panne) perdus.delete(id);
  return memoriser(id, d);
}

export function noterEnvoi(id, envoi) {
  if (envoi.etat === "introuvable") perdus.add(id);
  const d = vus.get(id);
  if (d) d.envoi = envoi;       // le même objet que celui gardé
  suiveur?.(id);
}

export async function envoyer(id, cles) {
  const { envoi } = await postJSON("/api/notebook/envoyer", { cours: id, cles });
  noterEnvoi(id, envoi);
  return envoi;
}

export const arreter = () => postJSON("/api/notebook/annuler");

export async function oublier(id) {
  await postJSON("/api/notebook/oublier", { cours: id });
  perdus.delete(id);
  vus.delete(id);
  delete store[adresse(id)];
}

// Google déconnecté : ce qui était gardé ne vaut plus.
export function oublierTout() {
  vus.clear();
  perdus.clear();
  dropStore("/api/notebook/");
}

export async function connecter(retour) {
  const { url } = await postJSON("/api/notebook/connexion");
  try { sessionStorage.setItem(CLE_RETOUR, retour); } catch { /* sans stockage : retour sur Réglages */ }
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
