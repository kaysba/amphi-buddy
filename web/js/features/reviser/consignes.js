/* « Réviser avec mon IA » et « Réviser dans mon notebook » : le texte à coller. Fonctions pures, sans DOM ni réseau
   (tests/test_reviser.py, tests/test_notebook_consigne.py).
   N'y entrent que la matière, le DS, les noms des fichiers et, si l'étudiant le demande, ses notes dans cette matière.
   Jamais de nom, d'identifiant, de groupe, de classement, d'adresse mail ni de lien. */
import { hm } from "../../core/dates.js";
import { fmt } from "../notes/format.js";
import { moduleDuDS } from "../ds/enjeu.js";

export const TYPES = [["quiz", "Quiz"], ["fiche", "Fiche de révision"], ["blanc", "DS blanc"], ["explique", "Explique-moi"]];
const LISTE = "Fichiers joints :";
const ANNALES = " (annales)";
const CARNET = "documents de ce notebook";
const fJour = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

// ADE écrit le groupe dans le titre du créneau : « DS2 - R305 Système G03 » -> « DS2 - R305 Système ».
const GROUPE = /[\s\-–,(]*(?<![\p{L}\d])(?:[Gg]\d{1,2}[A-Za-z]?|(?:[Gg]r|[Gg]roupe|GR|GROUPE)s?\.?\s*(?:\d{1,2}[A-Za-z]?|[A-Z]))(?![\p{L}\d'’])\)?/gu;
export const sansGroupe = (texte) => String(texte || "").replace(GROUPE, "").replace(/\s{2,}/g, " ").trim();

// Notes de l'étudiant dans la matière du DS : titre, note, coefficient. Ni rang, ni promo, ni absence.
export function notesPourConsigne(releve, cours) {
  const m = releve && releve.publie ? moduleDuDS(releve, cours) : null;
  return m ? m.evaluations.filter((e) => e.note != null).map((e) => ({ titre: e.titre, note: e.note, coef: e.coef })) : [];
}

function regles(documents, carnet, ds) {
  const programme = ds ? ["- Je ne connais pas le programme exact du DS : ne l'invente pas et ne me dis pas ce qui « va tomber »."] : [];
  if (carnet) {
    return [`- Appuie-toi sur les ${CARNET} et cite à chaque fois celui que tu utilises.`,
      "- Si une réponse n'y est pas, dis-le clairement avant de répondre autrement.", ...programme];
  }
  if (!documents.length) {
    return ["- Je n'ai joint aucun fichier : demande-moi d'abord les chapitres vus en cours, et dis-moi quand tu n'es pas sûr de toi.", ...programme];
  }
  return ["- Appuie-toi sur les fichiers joints et cite à chaque fois le nom du fichier utilisé.",
    "- Si une réponse n'est pas dans ces fichiers, dis-le clairement avant de répondre autrement.", ...programme];
}

function duree(debut, fin) {
  const min = debut && fin ? Math.round((fin - debut) / 60000) : 0;
  if (min <= 0) return "";
  const h = Math.floor(min / 60), m = min % 60;
  return h ? `${h} h${m ? ` ${String(m).padStart(2, "0")}` : ""}` : `${m} min`;
}

const EXERCICES = {
  quiz: () => ["Fais-moi un quiz.",
    "- Pose une seule question à la fois et attends ma réponse.",
    "- Après chaque réponse, corrige-la et explique pourquoi, puis pose la question suivante.",
    "- Commence par le plus simple, augmente la difficulté et reviens sur ce que j'ai raté.",
    "- Au bout de 10 questions, dis-moi ce que je dois revoir.",
    "Commence par la première question."],
  fiche: () => ["Fais-moi une fiche de révision.",
    "- Une à deux pages : définitions, formules ou commandes à connaître, méthodes étape par étape, pièges fréquents.",
    "- Un exemple court et résolu pour chaque notion importante.",
    "- Termine par 5 questions pour vérifier que j'ai compris, sans donner les réponses."],
  blanc: ({ documents, debut, fin, carnet }) => ["Fais-moi passer un DS blanc.",
    documents.some((d) => d.annales) ? `- Suis le style des annales ${carnet ? "du notebook" : "jointes"} : mêmes types d'exercices, même longueur, même barème, mais des questions nouvelles.`
      : carnet || documents.length ? `- Je n'ai pas d'annales : inspire-toi des exercices des ${carnet ? CARNET : "fichiers joints"}${debut ? ", et rappelle-moi que le vrai DS peut être différent" : ""}.`
        : "- Je n'ai pas d'annales : propose des exercices classiques sur ces chapitres, et rappelle-moi que le vrai DS peut être différent.",
    ...(duree(debut, fin) ? [`- Il doit tenir en ${duree(debut, fin)}.`] : []),
    "- Donne tout le sujet d'un coup, sans corrigé ni indice, puis attends mes réponses.",
    "- Corrige seulement après mes réponses, question par question, avec une note sur 20 à titre indicatif et ce que je dois revoir."],
  explique: ({ notion, documents, carnet }) => [notion ? `Explique-moi : ${notion}` : "Explique-moi une notion de ce cours : demande-moi d'abord laquelle.",
    "- Commence par l'idée générale avec des mots simples, puis entre dans le détail étape par étape.",
    `- Donne un exemple concret${carnet ? `, tiré des ${CARNET} si possible` : documents.length ? ", tiré des fichiers joints si possible" : ""}.`,
    "- Termine par une question pour vérifier que j'ai compris, et attends ma réponse avant de la corriger."],
};

/* demande : { type, matiere, titre, debut, fin, documents: [{ nom, annales }], notion, notes: [{ titre, note, coef }], support }.
   `support` : « fichiers » (joints à la conversation, une ligne « - fichier » chacun, que accorder() retrouve même dans un
   texte modifié) ou « notebook » (déjà chez Gemini : aucune liste, `documents` sert seulement à savoir s'il y a des annales).
   Sans `debut`, pas de DS : ni épreuve, ni date, ni durée. */
export function construireConsigne({ type, matiere, titre, debut = null, fin = null, documents = [], notion = "", notes = [], support = "fichiers" }) {
  const carnet = support === "notebook";
  const blocs = [
    [debut ? "Je prépare un DS et je veux réviser avec toi." : "Je veux réviser ce cours avec toi.", `Matière : ${sansGroupe(matiere)}`,
      ...(debut ? [`Épreuve : ${sansGroupe(titre)}, le ${fJour.format(debut)} à ${hm(debut)}`] : [])],
    !carnet && documents.length ? [LISTE, ...documents.map((d) => `- ${d.nom}${d.annales ? ANNALES : ""}`)] : [],
    ["Règles, pendant toute la conversation :", ...regles(documents, carnet, debut)],
    notes.length ? ["Mes notes dans cette matière :", ...notes.map((n) => `- ${sansGroupe(n.titre)} : ${fmt(n.note)} sur 20${n.coef != null ? ` (coefficient ${fmt(n.coef)})` : ""}`),
      "Insiste sur ce que ces évaluations montrent de fragile."] : [],
    EXERCICES[type]({ documents, debut, fin, notion: notion.trim(), carnet }),
  ];
  return blocs.filter((b) => b.length).map((b) => b.join("\n")).join("\n\n");
}

/* Après le téléchargement : un fichier renommé dans le dossier change de nom dans la consigne, un fichier manquant en disparaît.
   Seules ces lignes bougent : le reste du texte appartient à l'étudiant. fichiers : [{ nom, final }], final « » s'il manque. */
export function accorder(texte, fichiers) {
  const lignes = texte.split("\n"), faites = new Set();
  for (const { nom, final } of fichiers) {
    const i = lignes.findIndex((l, n) => !faites.has(n) && (l === `- ${nom}` || l === `- ${nom}${ANNALES}`));
    if (i < 0) continue;
    faites.add(i);
    lignes[i] = final ? `- ${final}${lignes[i].slice(`- ${nom}`.length)}` : null;
  }
  const out = lignes.filter((l) => l !== null), tete = out.indexOf(LISTE);
  if (faites.size && tete >= 0 && !(out[tete + 1] || "").startsWith("- ")) out.splice(tete, out[tete + 1] === "" ? 2 : 1);
  return out.join("\n");
}
