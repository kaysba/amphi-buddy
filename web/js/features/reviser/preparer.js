/* « Préparer » : copie de la consigne, téléchargement, ouverture du dossier, dans cet ordre. Sans DOM : tests/test_reviser.py.
   La copie passe d'abord : le navigateur ne l'accepte que juste après le clic, et tant que la page est au premier plan (l'explorateur de
   fichiers prend sa place dès qu'il s'ouvre). Si un fichier manque ou change de nom, la consigne corrigée est recopiée avant l'ouverture. */

/* demande : { ds: { cours, debut }, choisis: [{ nom, url }], texte }.
   outils : { copier(texte) -> bool, poster(chemin, corps), corriger(fichiers) -> texte, ouverte() -> bool }.
   -> { texte, copie, fichiers: [{ nom, final, raison }], panne, dossier: { ouvert, chemin } | null }, ou null si la fenêtre a été fermée.
   Une erreur qui empêche tout (session expirée, trop de fichiers…) est levée ; une panne de Moodle laisse la consigne utilisable. */
export async function preparer({ ds, choisis, texte }, { copier, poster, corriger, ouverte }) {
  let copie = copier(texte), fichiers = [], panne = null;
  if (choisis.length) {
    try {
      fichiers = (await poster("/api/reviser", { ...ds, fichiers: choisis.map(({ nom, url }) => ({ nom, url })) })).fichiers;
    } catch (e) {
      if (e.code !== "service_indisponible") throw e;
      panne = e;
      fichiers = choisis.map(({ nom }) => ({ nom, final: "", raison: "" }));
    }
  }
  if (!ouverte()) return null;
  const corrige = fichiers.some((f) => f.final !== f.nom) ? corriger(fichiers) : texte;
  if (corrige !== texte) { await copie; copie = copier(corrige); }
  copie = await copie;
  if (!ouverte()) return null;
  const dossier = fichiers.some((f) => f.final) ? await ouvrir(ds, poster) : null;
  return { texte: corrige, copie, fichiers, panne, dossier };
}

// L'échec d'une ouverture ne doit pas faire perdre le reste : la page le dit, avec le chemin si le serveur l'a donné.
export async function ouvrir(ds, poster) {
  try { return await poster("/api/reviser/ouvrir", ds); } catch (e) { return { ouvert: false, chemin: "", erreur: e.message }; }
}
