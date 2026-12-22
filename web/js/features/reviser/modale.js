/* « Réviser avec mon IA » : la fenêtre ouverte depuis la page d'un DS. L'application n'appelle aucune IA : elle copie des documents dans un
   dossier et une consigne dans le presse-papiers, l'étudiant fait le reste. */
import { postJSON } from "../../core/api.js";
import { courseFor } from "../../core/cours.js";
import { iso } from "../../core/dates.js";
import { $ } from "../../core/dom.js";
import { dsTitle } from "../../core/ds.js";
import { emit } from "../../core/events.js";
import { openModal } from "../../core/modal.js";
import { trierDocuments } from "../ds/documents.js";
import { accorder, construireConsigne, notesPourConsigne } from "./consignes.js";
import { choixParDefaut, proposer } from "./documents.js";
import { ouvrir, preparer } from "./preparer.js";
import { COPIE_REFUSEE, choixHTML, compteTexte, documentsHTML, dossierHTML, resultatHTML } from "./vues.js";

const deux = (n) => String(n).padStart(2, "0");
async function copier(texte) {
  try { await navigator.clipboard.writeText(texte); return true; } catch { return false; }
}

/* ds : créneau de la page ; cours : celui de l'adresse ; documents et releve : les réponses que la page a déjà demandées. */
export function ouvrirRevision({ ds, cours, documents, releve }) {
  if ($("#revision")) return;
  const cle = { cours, debut: `${iso(ds.s)}T${deux(ds.s.getHours())}:${deux(ds.s.getMinutes())}` };
  const st = { ds, matiere: dsTitle(ds.title), type: "quiz", notion: "", propositions: null, choix: new Set(), panne: null,
    notes: [], notesInfo: "", avecNotes: false, texte: "", modifiee: false, occupe: false, resultat: null };
  const { box, close } = openModal({ id: "revision", className: "rev", labelledBy: "rev-titre" });

  const choisis = () => (st.propositions || []).flatMap((g) => g.items).filter((l) => st.choix.has(l.cle));
  const consigne = (docs = choisis()) => construireConsigne({ type: st.type, matiere: st.matiere, titre: ds.title, debut: ds.s, fin: ds.e,
    documents: docs, notion: st.notion, notes: st.avecNotes ? st.notes : [] });

  // La consigne suit les choix, jusqu'à ce que l'étudiant y touche : son texte n'est jamais remplacé sans qu'il le demande.
  function suivre() {
    if (st.resultat) return;
    if (!st.modifiee) { st.texte = consigne(); $("#rev-consigne", box).value = st.texte; }
    $("#rev-modifiee", box).hidden = !st.modifiee;
    $("#rev-notion", box).hidden = st.type !== "explique";
    $("#rev-compte", box).textContent = compteTexte(st);
  }
  function montrerChoix() {
    st.resultat = null;
    box.innerHTML = choixHTML(st);
    suivre();
  }
  function montrerResultat() {
    box.innerHTML = resultatHTML(st);
    if (st.resultat.copie) $("#rev-suite", box).focus(); else selectionner();
  }
  function selectionner() {
    const t = $("#rev-consigne", box);
    t.focus();
    t.select();
  }
  function occuper(message) {
    st.occupe = !!message;
    $("#rev-corps", box).disabled = st.occupe;
    $("[data-rev=preparer]", box).disabled = st.occupe;
    $("#rev-avance", box).textContent = message;
  }

  async function lancer() {
    const docs = choisis();
    $("#rev-erreur", box).hidden = true;
    occuper(docs.length ? `Téléchargement de ${docs.length} document${docs.length > 1 ? "s" : ""}…` : "Copie de la consigne…");
    const corriger = (fichiers) => (st.modifiee ? accorder(st.texte, fichiers)
      : consigne(docs.map((d, i) => ({ ...d, nom: fichiers[i].final })).filter((d) => d.nom)));
    try {
      const r = await preparer({ ds: cle, choisis: docs, texte: st.texte }, { copier, poster: postJSON, corriger, ouverte: () => box.isConnected });
      if (!r || !box.isConnected) return;
      Object.assign(st, { resultat: r, texte: r.texte, occupe: false });
      montrerResultat();
    } catch (e) {
      if (!box.isConnected) return;
      if (e.code === "login_required") { emit("auth-required", "Ta session a expiré. Reconnecte-toi."); return; }
      occuper("");
      const erreur = $("#rev-erreur", box);
      erreur.textContent = e.message;
      erreur.hidden = false;
      $("[data-rev=preparer]", box).focus();
    }
  }

  const ACTIONS = {
    fermer: close,
    preparer: lancer,
    retour: () => { montrerChoix(); $("[data-rev=preparer]", box).focus(); },
    refaire: () => { st.modifiee = false; suivre(); $("#rev-consigne", box).focus(); },
    copier: async () => {
      const ok = await copier(st.texte);
      $("#rev-etat", box).textContent = ok ? "Consigne copiée." : COPIE_REFUSEE;
      if (!ok) selectionner();
    },
    rouvrir: async () => {
      const d = await ouvrir(cle, postJSON);
      const etat = $("#rev-etat", box);
      if (etat) etat.innerHTML = dossierHTML(d);
    },
  };
  box.addEventListener("click", (e) => ACTIONS[e.target.closest("[data-rev]")?.dataset.rev]?.());
  box.addEventListener("input", ({ target: t }) => {
    if (t.id === "rev-consigne") { st.texte = t.value; st.modifiee = !!st.resultat || t.value !== consigne(); }
    else if (t.name === "rev-type") st.type = t.value;
    else if (t.closest("#rev-notion")) st.notion = t.value;
    else if (t.id === "rev-notes") st.avecNotes = t.checked;
    else if (t.dataset.cle) { if (t.checked) st.choix.add(+t.dataset.cle); else st.choix.delete(+t.dataset.cle); }
    suivre();
  });

  montrerChoix();
  $("input[name=rev-type]", box).focus();

  documents.then((courses) => {
    const course = courseFor(courses, cours);
    if (course) st.matiere = course.name;
    st.propositions = course ? proposer(trierDocuments(course)) : [];
    st.choix = new Set(choixParDefaut(st.propositions));
  }).catch((e) => { st.panne = e; st.propositions = []; }).then(() => {
    if (!box.isConnected) return;
    $("#rev-docs", box).innerHTML = documentsHTML(st);
    $("[data-rev=preparer]", box).disabled = false;
    suivre();
  });
  releve.then((d) => {
    st.notes = notesPourConsigne(d.releve, cours);
    st.notesInfo = st.notes.length ? "" : "Pas encore de note dans cette matière.";
  }).catch((e) => {
    st.notesInfo = e.code === "notes_login_required" ? "Saisis d'abord ton mot de passe des notes, sur la page du DS." : "Tes notes ne sont pas disponibles pour l'instant.";
  }).then(() => {
    const c = $("#rev-notes", box);
    if (!c) return;
    c.disabled = !st.notes.length;
    $("#rev-notes-info", box).textContent = st.notesInfo;
  });
}
