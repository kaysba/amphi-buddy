/* Page Révision : ses données et ses clics. Chaque partie attend son service et tombe en panne seule.
   Aucun envoi ne part d'ici tout seul : ils restent à l'ouverture d'une matière ou d'un DS (notebook/entree.js). */
import { api, errorBox, planning, resources } from "../../core/api.js";
import { bandeau } from "../../components/panne.js";
import { courseFor } from "../../core/cours.js";
import { addDays, startOfDay } from "../../core/dates.js";
import { echeance, upcomingDS, urgence } from "../../core/ds.js";
import { state } from "../../core/state.js";
import { connecter } from "../notebook/connexion.js";
import { attente, connu, noterConnexion, perdu, reglages, relire, surChangement, verifier } from "../notebook/donnees.js";
import { afficher, signaler, viser } from "../notebook/entree.js";
import { ouvrirEnvoi, recreer } from "../notebook/modale.js";
import { ouvrirRevisionNotebook } from "../notebook/reviser.js";
import { DS_MONTRES, acteHTML, connexionHTML, dsHTML, etatHTML, listeHTML, renvoiHTML } from "./vues.js";

const RETOUR = "#/revision";
const MARGE = 20;                      // ms : un minuteur peut sonner un rien avant l'heure que donne Date.now()
let tout = false, deplie = false;      // « Voir les autres » et le bloc replié restent ouverts d'un affichage à l'autre
let file = Promise.resolve();          // les vérifications se suivent, même d'une page redessinée à la suivante

const rien = () => {};
const resume = (d, id) => ({ id, lien: d.lien, auto: d.auto, occupees: d.occupees, compte: d.compte,
  acceptes: d.documents.filter((x) => x.etat !== "refuse").length });

/* Les matières qui ont un DS à venir (le plus proche d'abord), puis celles qui ont un notebook, puis les autres ; à égalité,
   l'ordre de Moodle. `prochains` : matière -> date de son DS ; `carnets` : celles qui ont un notebook. */
export function ordre(ids, prochains, carnets) {
  const rang = (id) => (prochains.has(id) ? [0, +prochains.get(id)] : [carnets.has(id) ? 1 : 2, 0]);
  return [...ids].sort((a, b) => rang(a)[0] - rang(b)[0] || rang(a)[1] - rang(b)[1]);
}

/* `zone` : la page posée par views/revision.js, avec #rv-connexion, #rv-ds et #rv-matieres. */
export function pageRevision(zone, { ouvrir, confirmer } = {}) {
  const google = !!state.me?.notebook;
  let connecte = google && state.me.notebook.connecte, envoi = null;
  let cours = new Map(), matieres = new Map(), examens = null, panneDS = null;
  let posees = null, sans = [];                        // l'ordre des lignes à l'écran, et les matières repliées
  let suite, reprise, minuterie;
  const ecrit = new Map();                             // sélecteur -> dernier HTML posé
  const partie = (selecteur) => zone.querySelector(selecteur);

  // Seulement ce qui a changé : le focus et le défilement du reste de la page ne bougent pas.
  function ecrire(selecteur, html) {
    const noeud = partie(selecteur);
    if (!noeud || ecrit.get(selecteur) === html) return;
    const actif = document.activeElement, dedans = noeud.contains?.(actif), action = dedans ? actif.dataset.rv : "";
    noeud.innerHTML = html;
    ecrit.set(selecteur, html);
    if (dedans) viser(noeud, action, "rv");
  }

  function connexion() {
    if (!google) return;
    const html = connecte ? "" : connexionHTML(state.notebook && !state.notebook.lien ? state.notebook.message : "", state.me.notebook.expire);
    ecrire("#rv-connexion", html);
    partie("#rv-connexion").hidden = !html;
  }

  /* ── Les prochains DS ── */
  const montres = () => (examens || []).slice(0, tout ? undefined : DS_MONTRES);
  const coursDe = (ds) => courseFor([...cours.values()], ds.title);
  function carnetDe(ds) {
    const id = coursDe(ds)?.id;
    return matieres.get(id)?.lien && !perdu(id) ? id : null;
  }
  const actes = () => montres().forEach((ds, i) => ecrire(`[data-acte="${i}"]`, acteHTML(ds, i, carnetDe(ds))));

  function dessinerDS() {
    [...ecrit.keys()].filter((k) => k.startsWith("[data-acte")).forEach((k) => ecrit.delete(k));
    partie("#rv-ds").innerHTML = bandeau("ade", panneDS) + dsHTML(examens, { tout });
    actes();
  }

  // Les comptes à rebours avancent sur place.
  function decompter() {
    if (!zone.isConnected) { clearInterval(minuterie); return; }
    const now = new Date();
    montres().forEach((ds, i) => {
      const noeud = partie(`[data-rebours="${i}"]`);
      if (!noeud) return;
      noeud.textContent = echeance(ds, now);
      noeud.className = `rv-rebours ${urgence(ds, now)}`;
    });
  }

  /* ── Mes matières ── */
  function classer() {
    const prochains = new Map();
    (examens || []).forEach((ds) => { const id = coursDe(ds)?.id; if (id && !prochains.has(id)) prochains.set(id, ds.s); });
    const connus = [...matieres.values()].filter((m) => cours.has(m.id));
    sans = connus.filter((m) => !m.erreur && !m.acceptes).map((m) => m.id);
    return ordre(connus.filter((m) => !sans.includes(m.id)).map((m) => m.id), prochains,
      new Set(connus.filter((m) => m.lien).map((m) => m.id)));
  }

  function ligne(id) {
    const c = cours.get(id);
    if (c) ecrire(`[data-etat="${id}"]`, etatHTML(matieres.get(id), { connecte, envoi, perdu: perdu(id), nom: c.short || c.name }));
  }

  function lignes() {
    if (!posees) return;
    [...posees, ...sans].forEach(ligne);
  }

  function dessinerMatieres(panne) {
    posees = classer();
    const de = (ids) => ids.map((id) => cours.get(id));
    partie("#rv-matieres").innerHTML = bandeau("moodle", panne) + listeHTML(de(posees), de(sans), deplie);
    partie("#rv-matieres").querySelector("details")?.addEventListener("toggle", (e) => { deplie = e.target.open; });
    lignes();
  }

  // Les DS sont arrivés après les lignes : elles sont déplacées une fois, sans être redessinées.
  function reordonner() {
    if (!posees) return;
    const rang = classer();
    if (rang.join() === posees.join()) return;
    const liste = partie(".rv-liste"), actif = document.activeElement;
    rang.forEach((id) => liste.append(partie(`[data-cours="${id}"]`)));
    if (actif && actif !== document.activeElement) actif.focus?.({ preventScroll: true });
    posees = rang;
  }

  /* ── Rester à jour ── */
  const carnets = () => [...(posees || []), ...sans].filter((id) => matieres.get(id)?.lien);

  // Vérification chez Google, une matière après l'autre, au plus une fois par minute chacune. Une panne l'arrête sans bruit.
  async function passer() {
    try {
      for (const id of carnets()) {
        if (!zone.isConnected || !connecte || envoi?.etat === "en_cours") break;
        if (reste(id)) continue;
        const d = await verifier(id);
        if (d.panne && d.panne.code !== "introuvable") break;
      }
    } catch { /* Google ne répond pas : les lignes restent comme elles étaient */ }
  }
  const serie = () => (file = file.then(passer));
  const reste = (id) => attente(id, reglages.revision);

  /* Retour sur l'onglet. Les matières, vérifiées l'une après l'autre, ne finissent pas leur minute ensemble : celles dont ce
     n'est pas encore le tour sont revues une fois, quand la dernière a fini la sienne. */
  function revoir() {
    clearTimeout(reprise);
    const plusTard = carnets().map(reste).filter(Boolean);
    serie();
    if (plusTard.length) reprise = setTimeout(() => { if (!document.hidden) serie(); }, Math.max(...plusTard) + MARGE);
  }

  // Pendant un envoi (fenêtre fermée), sa matière se relit de temps en temps.
  function planifier() {
    clearTimeout(suite);
    if (envoi?.etat === "en_cours" && zone.isConnected)
      suite = setTimeout(() => { if (zone.isConnected) relire(envoi.cours).catch(rien); }, reglages.suiviAuto);
  }

  function rafraichir() {
    connexion();
    lignes();
    actes();
    planifier();
  }

  // Une vérification, une fenêtre ou un envoi a du neuf sur une matière.
  function recevoir(id) {
    const d = connu(id);
    if (!d || !zone.isConnected || !matieres.has(id)) return;
    matieres.set(id, resume(d, id));
    connecte = d.connecte;
    envoi = d.envoi;
    rafraichir();
  }

  /* ── Les clics ── */
  // Une fenêtre fermée rend le focus au bouton d'origine ; s'il a été redessiné, à celui qui l'a remplacé.
  const rendre = (selecteur, action) => () => {
    if (!document.activeElement || document.activeElement === document.body) viser(partie(selecteur), action, "rv");
  };
  const fenetre = (id, action) => ouvrirEnvoi(cours.get(id), { ouvrir, confirmer, retour: RETOUR, fermee: rendre(`[data-etat="${id}"]`, action) });

  async function reviser(id, i) {
    await relire(id);                                  // la consigne suit ce qui est vraiment dans le notebook
    await ouvrirRevisionNotebook(cours.get(id), { ds: i === undefined ? null : examens[+i], ouvrir,
      fermee: rendre(i === undefined ? `[data-etat="${id}"]` : `[data-acte="${i}"]`, "reviser") });
  }

  async function nouveau(id) {
    if (!(await recreer(id, confirmer))) return;
    matieres.set(id, { ...matieres.get(id), lien: null, occupees: 0 });
    rafraichir();
    if (connecte) fenetre(id, "voir"); else await connecter(RETOUR, id, ouvrir);
  }

  zone.addEventListener("click", (e) => {
    const b = e.target.closest("[data-rv]");
    if (!b) return;
    const { rv, ds } = b.dataset, id = +b.dataset.id;
    if (rv === "connecter" || rv === "compte") connecter(RETOUR, null, ouvrir).catch(signaler);
    else if (rv === "autres") {
      tout = true;
      dessinerDS();
      partie(`[data-acte="${DS_MONTRES}"]`)?.querySelector("button, a")?.focus();
    } else if (rv === "reviser") reviser(id, ds).catch(signaler);
    else if (rv === "nouveau") nouveau(id).catch(signaler);
    else if (rv === "voir" || connecte) fenetre(id, rv);
    else connecter(RETOUR, id, ouvrir).catch(signaler);   // « Créer » sans Google : la fenêtre s'ouvrira au retour
  });

  /* ── Au chargement ── */
  async function chargerMatieres() {
    if (!google) { partie("#rv-matieres").innerHTML = renvoiHTML; return; }
    surChangement(recevoir);
    afficher({ zone, verifier: revoir, viser: (action, id) => viser(partie(`[data-etat="${id}"]`), action, "rv"),
      attente: () => { const restes = carnets().map(reste); return restes.length ? Math.min(...restes) : 0; } });
    const liste = await resources();
    const r = await api("/api/notebook/matieres", { maxAge: 0, source: "moodle" });
    if (!zone.isConnected) return;
    cours = new Map(liste.map((c) => [c.id, c]));
    matieres = new Map(r.matieres.map((m) => [m.id, m]));
    noterConnexion(r);
    connecte = r.connecte;
    envoi = r.envoi;
    dessinerMatieres(liste.panne);
    rafraichir();
    await serie();
  }

  const today = startOfDay(new Date());                // la même demande que l'accueil : une seule réponse en cache
  planning(today, addDays(today, 60)).then((evs) => {
    if (!zone.isConnected) return;
    examens = upcomingDS(evs);
    panneDS = evs.panne;
    dessinerDS();
    reordonner();
    if (examens.length) minuterie = setInterval(decompter, 30000);
  }).catch((e) => { if (zone.isConnected) partie("#rv-ds").innerHTML = errorBox(e, "Emploi du temps"); });

  connexion();
  chargerMatieres().catch((e) => {
    if (zone.isConnected) partie("#rv-matieres").innerHTML = errorBox(e, "Moodle");
  });
}
