/* « Ajouter mon lien ADE » depuis l'accueil ou le planning : le formulaire dans une fenêtre, sans détour par les Réglages. */
import { toast } from "../../core/api.js";
import { $ } from "../../core/dom.js";
import { emit } from "../../core/events.js";
import { icon } from "../../core/icons.js";
import { openModal } from "../../core/modal.js";
import { adeForm, bindAdeForm, coursCount } from "./form.js";

function ouvrirAde() {
  if ($("#ade-modal")) return;
  const { box, close } = openModal({
    id: "ade-modal",
    labelledBy: "ade-modal-title",
    html: `<header class="modal-head"><div><h2 id="ade-modal-title">Ton emploi du temps</h2></div>
        <button class="btn icon" type="button" data-close aria-label="Fermer">${icon("close")}</button></header>
      <div class="modal-form">${adeForm()}</div>`,
  });
  bindAdeForm(box, (r) => {
    close();
    toast(`Enregistré : ${coursCount(r.count).toLowerCase()}`);
    emit("data-changed", "settings");
  });
  $("[data-close]", box).addEventListener("click", close);
  $("#ade-url", box).focus();
}

export function installAdeClicks() {
  document.addEventListener("click", (e) => { if (e.target.closest?.("[data-ade]")) ouvrirAde(); });
}
