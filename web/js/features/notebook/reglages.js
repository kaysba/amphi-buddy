/* Gemini Notebook dans les Réglages : état, connexion, déconnexion, et retour de la page Google.
   La section n'apparaît que si /api/me a une clé « notebook » (identifiant Google enregistré). */
import { appel, postJSON, refreshMe, toast } from "../../core/api.js";
import { esc } from "../../core/dom.js";
import { emit } from "../../core/events.js";
import { state } from "../../core/state.js";

export const CLE_RETOUR = "amphi.notebook.retour";      // où l'on était avant de partir chez Google
const PERMISSIONS = "https://myaccount.google.com/permissions";

// `etat` : pourquoi la dernière connexion ou déconnexion n'a pas abouti ({ message, lien }), ou rien.
export const sectionNotebook = (nb, etat = state.notebook) => `
  <section class="panel set-sec" aria-labelledby="set-nb"><h2 id="set-nb">Gemini Notebook</h2>
    <div class="set-row"><span class="set-label">Compte Google</span>
      <span class="set-val"><span class="state"><i class="dot ${nb.connecte ? "ok" : ""}"></i>${nb.connecte ? "Connecté" : "Non connecté"}</span>
      <button class="btn" type="button" id="${nb.connecte ? "nb-deconnecter" : "nb-connecter"}">${nb.connecte ? "Déconnecter" : "Connecter"}</button></span></div>
    <p class="set-help">Choisis le compte Google qui a créé le projet, les autres sont refusés.</p>
    ${etat ? `<p class="check bad" role="alert">${esc(etat.message)}${etat.lien ? ` <a href="${PERMISSIONS}" target="_blank" rel="noopener">Retirer l'accès chez Google</a>` : ""}</p>` : ""}
  </section>`;

const echec = (e) => {
  if (e.code === "login_required") emit("auth-required", "Ta session a expiré. Reconnecte-toi.");
  toast(e.message, 8000);
};

export function bindNotebook(root, redessiner) {
  root.querySelector("#nb-connecter")?.addEventListener("click", async () => {
    try {
      const { url } = await postJSON("/api/notebook/connexion");
      try { sessionStorage.setItem(CLE_RETOUR, location.hash); } catch { /* sans stockage : retour sur Réglages */ }
      location.assign(url);                             // même onglet : Google renvoie ensuite vers l'appli
    } catch (e) { echec(e); }
  });
  root.querySelector("#nb-deconnecter")?.addEventListener("click", async () => {
    try {
      const r = await postJSON("/api/notebook/deconnexion");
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
  let avant = "";
  try { avant = sessionStorage.getItem(CLE_RETOUR) || ""; sessionStorage.removeItem(CLE_RETOUR); } catch { /* sans stockage */ }
  history.replaceState(null, "", location.pathname + (avant || location.hash));
  if (code === "ok") { toast("Gemini Notebook connecté"); return; }
  const message = await appel(`/api/notebook/retour?code=${encodeURIComponent(code)}`).then((r) => r.json()).then((d) => d.message, () => "");
  if (message) state.notebook = { message };
}
