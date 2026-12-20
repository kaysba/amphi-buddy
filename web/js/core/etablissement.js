/* Établissement affiché : celui choisi dans l'assistant, sinon le profil actif de /api/me.
   Les libellés, la marque et les services viennent du profil (sources/profils/), jamais du code. */
import { esc } from "./dom.js";
import { state } from "./state.js";

let choix = null;

export const choisir = (profil) => { choix = profil; };
export const profil = () => choix || (state.me && state.me.etablissement) || null;

// Vrai si l'établissement a ce service : "moodle", "edt", "notes", "mail" (voir sources/etablissements.py).
export const a = (service) => Boolean(profil() && profil().services[service]);

export const marqueHTML = (p = profil()) => (p
  ? `${esc(p.marque.titre)}<small>${esc(p.marque.sousTitre)}</small>` : "");
