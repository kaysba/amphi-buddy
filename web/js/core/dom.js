/* Accès au DOM et échappement HTML. */

export const $ = (s, el = document) => el.querySelector(s);
export const main = $("#main");
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// Presse-papiers : dit si le navigateur a accepté.
export async function copier(texte) {
  try { await navigator.clipboard.writeText(texte); return true; } catch { return false; }
}
