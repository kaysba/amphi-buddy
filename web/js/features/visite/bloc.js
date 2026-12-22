/* Bloc « Depuis ta dernière visite » de l'accueil. Il ne demande rien au serveur : l'accueil lui passe les réponses qu'il attend
   déjà, et chaque service est comparé quand il répond, sans attendre les autres. */
import { $, esc, main } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { markSeen, newEvals } from "../notes/data.js";
import { accepterDevoirs, accepterDocuments, accepterPlanning, comparerDevoirs, comparerDocuments, comparerPlanning, suivre } from "./comparer.js";
import { ecrireEtat, lireEtat, reperes } from "./etat.js";
import { lignes } from "./textes.js";

const MONTREES = 5;
const SECTIONS = {
  planning: {
    prefixe: "p|", lire: (etat) => etat.planning, ranger: (etat, ref) => { etat.planning = ref && { ...ref, a: reperes().ade }; },
    comparer: comparerPlanning, accepter: accepterPlanning,
  },
  devoirs: {
    prefixe: "v|", lire: (etat) => etat.moodle.devoirs, ranger: (etat, ref) => { etat.moodle.devoirs = ref; },
    comparer: comparerDevoirs, accepter: accepterDevoirs,
  },
  documents: {
    prefixe: "d|", lire: (etat) => etat.moodle.documents, ranger: (etat, ref) => { etat.moodle.documents = ref; },
    comparer: comparerDocuments, accepter: accepterDocuments,
  },
};

// Derniers changements connus : l'accueil se redessine chaque minute, et une panne ne les efface pas.
const vide = () => ({ planning: [], devoirs: [], documents: [], releve: null, fige: false });
let vus = { pour: "", ...vide() };
let deplie = false;
const identite = () => { const r = reperes(); return [r.compte, r.ade, r.filtre, r.lancement].join("|"); };

function comparerSection(nom, donnees) {
  const s = SECTIONS[nom], now = Date.now(), etat = lireEtat(), avant = s.lire(etat);
  const connus = new Set(Object.keys(etat.depuis).filter((k) => k.startsWith(s.prefixe)));
  const { ref, changements } = s.comparer(avant, donnees, now, connus);
  if (changements) {
    const { depuis, actifs, perimes } = suivre(etat.depuis, s.prefixe, changements, now);
    etat.depuis = depuis;
    vus[nom] = actifs;
    s.ranger(etat, perimes.length ? s.accepter(ref, perimes) : ref);
  } else s.ranger(etat, ref);
  if (ref) ecrireEtat(etat);
}

// Une ligne par matière, à partir des mêmes notes nouvelles que la pastille du menu.
function notesNouvelles() {
  if (!vus.releve) return [];
  const ids = newEvals(vus.releve, vus.fige);
  return vus.releve.modules.map((m) => ({ code: m.code, n: m.evaluations.filter((e) => ids.has(e.id)).length })).filter((x) => x.n);
}

function dessiner(boite) {
  if (!boite.isConnected) return;
  const now = Date.now();
  const encore = vus.planning.filter((x) => (x.apres ? x.apres.f : x.avant.d) > now);
  const toutes = lignes({ ...vus, planning: encore, notes: notesNouvelles() }, new Date(now));
  boite.hidden = !toutes.length;
  if (!toutes.length) { boite.innerHTML = ""; return; }
  const reste = toutes.length - MONTREES;
  const plus = reste > 0 ? `<button class="linkish" type="button" data-visite-tout aria-expanded="${deplie}">${deplie ? "Voir moins" : `Voir ${reste > 1 ? `les ${reste} autres` : "1 autre"}`}</button>` : "";
  boite.innerHTML = `<div class="visite-top"><h2>Depuis ta dernière visite</h2>${plus}<button class="linkish" type="button" data-visite-vu>C'est vu</button></div>
    <ul>${toutes.slice(0, deplie ? undefined : MONTREES).map((l) => `<li><a href="${esc(l.href)}">${icon(l.icone, 16)}<span title="${esc(l.texte)}">${esc(l.texte)}</span></a></li>`).join("")}</ul>`;
}

function toutVu() {
  const etat = lireEtat();
  for (const [nom, s] of Object.entries(SECTIONS)) {
    const ref = s.lire(etat);
    if (ref) s.ranger(etat, s.accepter(ref, vus[nom]));
    etat.depuis = Object.fromEntries(Object.entries(etat.depuis).filter(([k]) => !k.startsWith(s.prefixe)));
    vus[nom] = [];
  }
  ecrireEtat(etat);
  if (vus.releve) markSeen(vus.releve);
  deplie = false;
}

// `reponses` : promesses planning (60 jours), devoirs, documents et notes, celles que l'accueil affiche.
export function blocVisite(boite, reponses) {
  const pour = identite();
  if (vus.pour !== pour) { vus = { pour, ...vide() }; deplie = false; }
  boite.addEventListener("click", (ev) => {
    if (ev.target.closest("[data-visite-vu]")) { toutVu(); dessiner(boite); main.focus({ preventScroll: true }); }
    else if (ev.target.closest("[data-visite-tout]")) { deplie = !deplie; dessiner(boite); $("[data-visite-tout]", boite)?.focus(); }
  });
  dessiner(boite);
  for (const [nom, promesse] of Object.entries(reponses)) {
    promesse.then((d) => {
      if (identite() !== pour || vus.pour !== pour) return;   // compte, lien ADE ou cours masqués changés entre-temps
      if (nom === "notes") { vus.releve = d.releve.publie ? d.releve : null; vus.fige = !!d.panne; }
      else if (d.panne) return;                               // données d'avant la panne : ni comparées, ni enregistrées
      else comparerSection(nom, d);
      dessiner(boite);
    }).catch((e) => { if (!e.source) console.error("Depuis ta dernière visite :", e); });   // panne : la carte du service le dit déjà
  }
}
