/* Document d'un cours Moodle : type, ouverture et téléchargement. Partagé par Ressources et la page d'un DS. */
import { esc } from "../core/dom.js";
import { icon } from "../core/icons.js";

const KIND_LABEL = { pdf: "pdf", slides: "ppt", doc: "doc", sheet: "xls", archive: "zip", code: "code", image: "img", file: "fichier", audio: "son" };

export function extBadge(it) {
  if (KIND_LABEL[it.kind]) {
    const ext = it.files[0]?.name?.split(".").pop()?.toLowerCase();
    const label = ext && ext.length <= 4 ? ext : KIND_LABEL[it.kind];
    return `<span class="ext k-${it.kind}">${esc(label)}</span>`;
  }
  const ic = icon({ link: "link", folder: "folder", page: "page", assign: "upload", quiz: "quiz", forum: "forum", video: "video" }[it.kind] || "page");
  return `<span class="ext round k-${it.kind}">${ic}</span>`;
}

export const fichierUnique = (it) => (it.files.length === 1 && it.files[0].fileurl ? it.files[0] : null);
export const ouvrirDoc = (it) => it.external || it.url;

// Le téléchargement passe par le serveur local : pas besoin d'être connecté à Moodle dans le navigateur.
// `download` : le fichier ne remplace jamais l'application dans l'onglet, même s'il peut s'y afficher (PDF).
export function boutonTelecharger(it) {
  const f = fichierUnique(it);
  return f ? `<a class="btn ghost" href="/api/file?u=${encodeURIComponent(f.fileurl)}" download="${esc(f.name)}" title="Télécharger ${esc(f.name)}">${icon("download")}<span class="sr">Télécharger</span></a>` : "";
}
