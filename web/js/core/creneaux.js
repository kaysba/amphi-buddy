/* Créneaux cliquables : les vues posent les attributs d'un vrai bouton, components/bulle.js ouvre la bulle.
   Les créneaux sont gardés ici par clé pour que le HTML n'ait besoin que d'un attribut (pas de JSON dans le DOM). */
import { esc } from "./dom.js";

const registre = new Map();

export function creneauAttrs(ev) {
  const cle = [ev.start, ev.title, ev.room, (ev.groups || []).join(",")].join("|");
  registre.set(cle, ev);
  return `type="button" data-creneau="${esc(cle)}" aria-haspopup="dialog"`;
}

export const creneau = (cle) => registre.get(cle) || null;
