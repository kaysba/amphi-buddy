/* Table des routes (#/…), affichage de la vue et lien actif du menu. */
import { viewAssignments } from "./views/devoirs.js";
import { viewDS } from "./views/ds.js";
import { viewHome } from "./views/home.js";
import { viewMails } from "./views/mails.js";
import { viewNotes } from "./views/notes.js";
import { viewPlanning } from "./views/planning.js";
import { viewSettings } from "./views/reglages.js";
import { viewResources } from "./views/ressources.js";
import { viewRevision } from "./views/revision.js";

const ROUTES = { "": ["home", viewHome], planning: ["planning", viewPlanning], ressources: ["ressources", viewResources], revision: ["revision", viewRevision], devoirs: ["devoirs", viewAssignments], notes: ["notes", viewNotes], mails: ["mails", viewMails], reglages: ["reglages", viewSettings],
  ds: ["revision", viewDS] };   // page d'un DS : pas d'entrée à elle, elle appartient à « Révision »

export function route() {
  if (document.body.classList.contains("locked")) return;
  const key = location.hash.replace(/^#\/?/, "").split("?")[0];
  const [name, view] = ROUTES[key] || ROUTES[""];
  document.querySelectorAll(".nav a, .side-link, .roue").forEach((a) => { if (a.dataset.route === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  return view();
}
