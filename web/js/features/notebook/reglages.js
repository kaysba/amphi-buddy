/* Gemini Notebook dans les Réglages : état, connexion, déconnexion, et retour de la page Google.
   La section n'apparaît que si /api/me a une clé « notebook » (identifiant Google enregistré). */
import { appel, postJSON, refreshMe, toast } from "../../core/api.js";
import { esc } from "../../core/dom.js";
import { emit } from "../../core/events.js";
import { state } from "../../core/state.js";
import { connecter } from "./connexion.js";
import { CLE_MATIERE, CLE_RETOUR, oublierTout } from "./donnees.js";

export { CLE_RETOUR };
const PERMISSIONS = "https://myaccount.google.com/permissions";
const DEMANDE = 15 * 60000;       // la matière demandée avant de partir chez Google attend au plus un quart d'heure

// `etat` : pourquoi la dernière connexion ou déconnexion n'a pas abouti ({ message, lien }), ou rien.
export const sectionNotebook = (nb, etat = state.notebook) => `
  <section class="panel set-sec" aria-labelledby="set-nb"><h2 id="set-nb">Gemini Notebook</h2>
    <div class="set-row"><span class="set-label">Compte Google</span>
      <span class="set-val"><span class="state"><i class="dot ${nb.connecte ? "ok" : ""}"></i>${nb.connecte ? "Connecté" : "Non connecté"}</span>
      <button class="btn" type="button" id="${nb.connecte ? "nb-deconnecter" : "nb-connecter"}">${nb.connecte ? "Déconnecter" : nb.expire ? "Reconnecter" : "Connecter"}</button></span></div>
    ${nb.expire && !nb.connecte ? '<p class="check bad" role="alert">Ta connexion à Google a expiré.</p>' : ""}
    <p class="set-help">${nb.commun ? "Ton compte Google personnel, pas celui de la fac." : "Choisis le compte Google qui a créé le projet, les autres sont refusés."}</p>
    ${etat ? `<p class="check bad" role="alert">${esc(etat.message)}${etat.lien ? ` <a href="${PERMISSIONS}" target="_blank" rel="noopener">Retirer l'accès chez Google</a>` : ""}</p>` : ""}
  </section>`;

const echec = (e) => {
  if (e.code === "login_required") emit("auth-required", "Ta session a expiré. Reconnecte-toi.");
  toast(e.message, 8000);
};

export function bindNotebook(root, redessiner) {
  root.querySelector("#nb-connecter")?.addEventListener("click", async () => {
    try { await connecter(location.hash); } catch (e) { echec(e); }
  });
  root.querySelector("#nb-deconnecter")?.addEventListener("click", async () => {
    try {
      const r = await postJSON("/api/notebook/deconnexion");
      oublierTout();
      state.notebook = r.revoque ? null : { message: "Déconnecté ici, mais Google n'a pas confirmé le retrait de l'accès.", lien: true };
      await refreshMe();
      if (r.revoque) toast("Gemini Notebook déconnecté");
      redessiner();
    } catch (e) { echec(e); }
  });
}

// Au retour de Google (/?notebook=ok, ou la raison du refus) : on revient où l'on était et on dit le résultat.
export async function retourNotebook() {
  const code = new URLSearchParams(location.search).get("notebook");
  if (!code) return;
  let avant = "", demande = "";
  try {
    avant = sessionStorage.getItem(CLE_RETOUR) || "";
    demande = sessionStorage.getItem(CLE_MATIERE) || "";
    [CLE_RETOUR, CLE_MATIERE].forEach((cle) => sessionStorage.removeItem(cle));      // sert une seule fois
  } catch { /* sans stockage */ }
  history.replaceState(null, "", location.pathname + (avant || location.hash));
  if (code === "ok") {
    const [matiere, quand] = demande.split(":").map(Number);
    if (matiere && Date.now() - quand < DEMANDE) state.notebookMatiere = matiere;
    toast("Gemini Notebook connecté");
    return;
  }
  const message = await appel(`/api/notebook/retour?code=${encodeURIComponent(code)}`).then((r) => r.json()).then((d) => d.message, () => "");
  if (message) state.notebook = { message };
}
