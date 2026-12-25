/* Vue : Révision (#/revision). Quoi réviser, en un clic : la connexion à Google, les prochains DS, mes matières. */
import { skel } from "../core/api.js";
import { main } from "../core/dom.js";
import { pageRevision } from "../features/revision/matieres.js";

const bloc = (id, titre, lien = "") => `<section aria-labelledby="rv-t-${id}"><div class="h2"><h2 id="rv-t-${id}">${titre}</h2>${lien}</div><div id="rv-${id}">${skel(4)}</div></section>`;

export function viewRevision() {
  main.innerHTML = `<div class="revision">
    <header class="head"><div><h1>Révision</h1></div></header>
    <section class="rv-connexion" id="rv-connexion" aria-labelledby="rv-t-connexion" hidden></section>
    ${bloc("ds", "Prochains DS", '<a href="#/planning">Planning</a>')}
    ${bloc("matieres", "Mes matières")}
  </div>`;
  pageRevision(main.querySelector(".revision"));
}
