/* Notes : lecture du relevé, notes nouvelles et mot de passe redemandé. */
import { $ } from "../../core/dom.js";
import { api, appel, store, refreshMe } from "../../core/api.js";
import { suivre } from "../visite/comparer.js";
import { ecrireEtat, lireEtat, reprendreAnciennesNotes } from "../visite/etat.js";

export const notesData = (sem) => api(`/api/notes${sem ? `?semestre=${sem}` : ""}`, { source: "notes", maxAge: 600000 });

// Évaluations déjà vues, gardées par compte (features/visite/etat.js) : seulement leurs identifiants. À la première visite,
// tout est vu ; une note reste nouvelle 7 jours. La pastille du menu et le bloc de l'accueil lisent tous deux newEvals.
const PREFIXE = "n|";
function gradedEvals(releve) {
  return releve.modules.flatMap((m) => m.evaluations.filter((e) => e.note != null));
}
// `fige` : relevé d'avant une panne. On le lit sans rien enregistrer.
export function newEvals(releve, fige = false) {
  const graded = gradedEvals(releve), etat = lireEtat();
  const vues = etat.notes || (fige ? null : reprendreAnciennesNotes()) || graded.map((e) => e.id);
  const seen = new Set(vues);
  const { depuis, actifs, perimes } = suivre(etat.depuis, PREFIXE,
    graded.filter((e) => !seen.has(e.id)).map((e) => ({ cle: `${PREFIXE}${e.id}`, id: e.id })), Date.now());
  if (!fige) ecrireEtat({ ...etat, notes: [...vues, ...perimes.map((x) => x.id)], depuis });
  return new Set(actifs.map((x) => x.id));
}
export function markSeen(releve) {
  const etat = lireEtat(), graded = gradedEvals(releve);
  const { depuis } = suivre(etat.depuis, PREFIXE, [], Date.now());
  ecrireEtat({ ...etat, notes: [...new Set([...(etat.notes || []), ...graded.map((e) => e.id)])], depuis });
  $("#nav-notes").textContent = "";
}

// Champ de mot de passe quand il n'y en a plus en mémoire (session « Se souvenir de moi »).
export function notesLoginForm() {
  return `<form class="pw-form" id="notes-pw" autocomplete="off">
    <input type="password" name="password" placeholder="Mot de passe pour afficher tes notes" aria-label="Mot de passe pour afficher tes notes" autocomplete="current-password" required>
    <p class="pw-err" role="alert"></p>
    <button class="btn primary" type="submit">Afficher mes notes</button></form>`;
}
export function bindNotesLogin(root, after) {
  const f = $("#notes-pw", root);
  if (!f) return;
  f.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const btn = $("button", f), err = $(".pw-err", f);
    btn.disabled = true;
    err.textContent = "";
    try {
      const r = await appel("/api/notes/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: f.password.value }) });
      const data = await r.json();
      if (!r.ok || data.error) throw new Error(data.error || `HTTP ${r.status}`);
      f.password.value = "";
      await refreshMe();
      delete store["/api/notes"];
      after();
    } catch (e) {
      err.textContent = e.message;
      btn.disabled = false;
    }
  });
}
