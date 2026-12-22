/* Dépôt : boutons du formulaire, selon le devoir et ce que Moodle autorise. */
import { esc } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { DEPOT_INTERDIT, depotInterdit, remiseInterdite } from "../../core/devoirs.js";

const REMISE_INTERDITE = "Moodle n'autorise pas la remise définitive depuis Amphi Buddy : enregistre ton brouillon ici, puis rends-le sur Moodle.";
const VERS_MOODLE = `${icon("external")}Rendre sur Moodle`;

// Renvoie { note, boutons } : l'explication à afficher au-dessus des boutons ("" le plus souvent), et les boutons.
export function actionsDepot(st) {
  const d = st.depot;
  const pret = d.statut === "brouillon" && !st.staged.length;       // brouillon enregistré, rien n'attend d'être envoyé
  const lien = `<a class="btn" id="dp-moodle" href="${esc(st.a.url)}" target="_blank" rel="noopener">${VERS_MOODLE}</a>`;
  const off = (possible) => (possible && !st.busy ? "" : " disabled");
  if (depotInterdit(d)) return { note: DEPOT_INTERDIT, boutons: lien };
  if (!d.remise_requise) return { note: "", boutons: `<button class="btn danger" type="button" data-act="review"${off(st.staged.length)}>Déposer</button>` };
  const aide = pret ? "" : "Enregistre d'abord ton brouillon";
  const surMoodle = remiseInterdite(d);
  const rendre = !surMoodle ? `<button class="btn danger" type="button" data-act="review"${off(pret)} title="${aide}">Rendre définitivement</button>`
    : pret ? lien : `<button class="btn" type="button" disabled title="${aide}">${VERS_MOODLE}</button>`;
  return { note: surMoodle ? REMISE_INTERDITE : "",
    boutons: `<button class="btn" type="button" data-act="save"${off(st.staged.length)}>Enregistrer le brouillon</button> ${rendre}` };
}

// Suite du message « Brouillon enregistré ».
export const apresBrouillon = (d) => (remiseInterdite(d) ? "Il n'est pas encore rendu : la remise définitive se fait sur Moodle."
  : "Tu peux encore le modifier ou le rendre définitivement.");
