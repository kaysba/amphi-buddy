/* Dépôt interrompu par une session expirée : les fichiers choisis attendent la reconnexion, en mémoire seulement.
   Aucun import : testé tel quel sous Node. */
let garde = null;   // { id, staged, garder, login }

export function mettreDeCote(depot) { garde = depot; }

export const fichiersGardes = () => Boolean(garde && garde.staged.length);

// Rend le dépôt mis de côté, une seule fois, et seulement au compte qui l'avait commencé : sur un ordinateur partagé,
// les fichiers de l'un ne sont jamais proposés à l'autre.
export function reprendre(login) {
  const g = garde;
  garde = null;
  const meme = (a, b) => String(a || "").trim().toLowerCase() === String(b || "").trim().toLowerCase();
  return g && meme(g.login, login) ? g : null;
}
