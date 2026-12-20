/* Établissement affiché : celui choisi dans l'assistant, sinon le profil actif de /api/me.
   Les libellés, le nom de la composante et les services viennent du profil (sources/profils/), jamais du code. */
import { esc } from "./dom.js";
import { state } from "./state.js";

let choix = null;

export const choisir = (profil) => { choix = profil; };
export const profil = () => choix || (state.me && state.me.etablissement) || null;

// Vrai si l'établissement a ce service : "moodle", "edt", "notes", "mail" (voir sources/etablissements.py).
export const a = (service) => Boolean(profil() && profil().services[service]);

// Marque : le nom de l'application, et dessous la composante du profil actif.
export const APP_NOM = "Amphi Buddy";
export const marqueHTML = (p = profil()) => `${APP_NOM}${p ? `<small>${esc(p.composante)}</small>` : ""}`;
