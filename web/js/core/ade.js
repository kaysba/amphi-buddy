/* Lien d'export ADE dans un texte collé (une phrase entière copiée par erreur marche aussi).
   Aucun import : testé tel quel sous Node. Le domaine est vérifié par le serveur. */
const EXPORT = /https:\/\/[^\s"'<>]+\/anonymous_cal\.jsp\?[^\s"'<>]+/;

export const lienAde = (texte) => (String(texte || "").match(EXPORT) || [""])[0];
