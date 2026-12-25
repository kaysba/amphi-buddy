/* L'écran de choix de la fenêtre d'envoi : cocher, compter, et le réglage « envoyer tout seul ». */
import { reglerAuto } from "./donnees.js";
import { AUTO_NOTE, aEnvoyer, choixHTML, cochables, compte } from "./vues.js";

export function ecranChoix({ box, zone, cours, annoncer, echec }) {
  let d = null, choix = new Set(), autre = false;

  // Les cases changent sur place : la liste n'est pas redessinée, le défilement et le focus restent.
  function maj() {
    const c = compte(d, choix);
    box.querySelectorAll("input[data-cle]:not(:disabled)").forEach((el) => { el.checked = choix.has(el.dataset.cle); });
    zone("#nbk-compte").textContent = c.phrase;
    zone("#nbk-trop").textContent = c.alerte;
    zone("#nbk-envoyer").textContent = c.bouton;
    zone("#nbk-envoyer").disabled = !c.n || autre;
    zone('[data-nbk="tout"]').setAttribute("aria-disabled", String(c.n === cochables(d).length));
    zone('[data-nbk="rien"]').setAttribute("aria-disabled", String(!c.n));
    annoncer(`${c.phrase} ${c.alerte}`.trim());
  }

  async function reglerEnvoiSeul(caseAuto) {
    const actif = caseAuto.checked, note = zone("#nbk-auto-note");
    note.hidden = !actif;
    try {
      await reglerAuto(cours.id, actif);
      annoncer(actif ? `Envoi automatique activé. ${AUTO_NOTE}` : "Envoi automatique coupé.");
    } catch (e) {
      caseAuto.checked = !actif;
      note.hidden = actif;
      echec(e);
    }
  }

  return {
    // `montrer` affiche l'écran ; `occupe` : un envoi tourne pour une autre matière.
    montrer(donnees, occupe, montrer) {
      d = donnees;
      autre = occupe;
      choix = new Set(d.documents.filter((x) => x.coche).map((x) => x.cle));
      montrer(choixHTML(d, choix, { autre }));
      annoncer(compte(d, choix).phrase);
    },
    aEnvoyer: () => aEnvoyer(d, choix),
    // Boutons en aria-disabled et non disabled : sans effet, ils gardent le focus.
    tout() {
      if (aEnvoyer(d, choix).length === cochables(d).length) return;
      choix = new Set(cochables(d));
      maj();
    },
    rien() {
      if (!aEnvoyer(d, choix).length) return;
      choix = new Set();
      maj();
    },
    changer(t) {
      if (t.id === "nbk-auto") { reglerEnvoiSeul(t); return; }
      if (t.dataset.cle === undefined) return;
      if (t.checked) choix.add(t.dataset.cle); else choix.delete(t.dataset.cle);
      maj();
    },
  };
}
