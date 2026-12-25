/* La fenêtre « Envoyer dans Gemini Notebook » : choisir (choix.js), suivre l'envoi, voir le résultat. Le HTML est dans vues.js. */
import { toast } from "../../core/api.js";
import { lienRessources } from "../../core/cours.js";
import { emit } from "../../core/events.js";
import { confirmModal, openModal } from "../../core/modal.js";
import { ecranChoix } from "./choix.js";
import { connecter } from "./connexion.js";
import { RYTHME, aVoir, arreter, envoyer, noterConnexion, noterEnvoi, oublier, perdu, relire, suivre, verifier, vientDEtreVerifie } from "./donnees.js";
import { ouvrirRevisionNotebook } from "./reviser.js";
import { avance, cadreHTML, chargementHTML, connexionHTML, envoiHTML, erreurHTML, finHTML, introuvableHTML, libelle, lignesEnvoi } from "./vues.js";

const EXPIREE = "Ta session a expiré. Reconnecte-toi.";
let ouverte = null;

/* Envoi terminé fenêtre fermée : son résultat vaut d'être montré s'il a mal fini, ou s'il a été lancé à la main et qu'il n'y a
   rien de neuf depuis (sinon, autant proposer tout de suite les documents). */
const aRaconter = (d, e, origine) => e.etat !== "fini" || Object.values(e.documents).some((x) => x.etat === "echec")
  || (origine === "manuel" && !d.compte.nouveaux && !d.compte.modifies);

// Depuis la fenêtre comme depuis la page : jamais d'oubli sans confirmation, le compte Google a pu changer.
export async function recreer(id, confirmer = confirmModal) {
  const oui = await confirmer({ title: "Créer un nouveau notebook ?", ok: "Créer",
    text: "Amphi Buddy oublie l'ancien et tu choisis les documents à envoyer. Rien n'est supprimé chez Google." });
  if (oui) await oublier(id);
  return oui;
}

// `ds()` : le créneau d'où l'on vient, pour la consigne ; `retour` : où revenir après une connexion à Google.
export function ouvrirEnvoi(cours, { ouvrir = openModal, confirmer = confirmModal, delai = RYTHME, fermee, ds, retour = lienRessources(cours, "") } = {}) {
  if (ouverte?.isConnected) return;
  const st = { d: null, envoi: null, lignes: [], stop: null, palier: 0, occupe: false };
  const { box, close } = ouvrir({ id: "notebook", className: "nbk", labelledBy: "nbk-titre", html: cadreHTML(), onClose: () => {
    st.stop?.();                                        // le sondage s'arrête, pas l'envoi
    if (st.envoi?.etat === "en_cours") toast("L'envoi continue : « Voir » pour le suivre.", 5000);
    fermee?.();
  } });
  ouverte = box;
  const zone = (selecteur) => box.querySelector(selecteur);
  const annoncer = (texte) => { zone("#nbk-annonce").textContent = texte; };   // une seule zone annoncée, pour toute la fenêtre

  function montrer({ corps, pied }, titre = true) {
    zone("#nbk-corps").innerHTML = corps;
    zone("#nbk-pied").innerHTML = pied;
    zone("#nbk-erreur").hidden = true;
    zone("#nbk-sous").textContent = st.d?.titre || cours.name;
    if (titre) zone("#nbk-titre").focus();
  }

  function echec(e, ecran) {
    if (e.code === "login_required") { close(); emit("auth-required", EXPIREE); return; }
    if (e.code === "notebook_not_connected" || e.code === "notebook_expired") {
      const expire = e.code === "notebook_expired";
      noterConnexion({ connecte: false, expire });
      montrer(connexionHTML({ panne: e, expire }));
      return;
    }
    if (ecran) { montrer(ecran); return; }
    const erreur = zone("#nbk-erreur");
    erreur.textContent = e.message;
    erreur.hidden = false;
  }

  const choix = ecranChoix({ box, zone, cours, annoncer, echec });

  // Une vérification de moins de 10 secondes suffit : seul le suivi est relu. « Réessayer » redemande toujours à Google.
  async function charger(forcer) {
    montrer(chargementHTML(), false);
    zone('[data-nbk="fermer"]').focus();
    try {
      st.d = await (!forcer && vientDEtreVerifie(cours.id) ? relire : verifier)(cours.id);
    } catch (e) { if (box.isConnected) echec(e, erreurHTML(e.message)); return; }
    if (box.isConnected) aiguiller();
  }

  function aiguiller() {
    const d = st.d, e = d.envoi, ici = e?.cours === cours.id;
    if (!d.connecte || d.panne?.code === "deconnecte") montrer(connexionHTML(d));
    else if (ici && e.etat === "en_cours") enCours(e);
    else if (perdu(cours.id) && d.lien) montrer(introuvableHTML());
    else {
      const origine = aVoir.get(cours.id);
      aVoir.delete(cours.id);
      if (ici && origine && aRaconter(d, e, origine)) resultat(e); else choisir();
    }
  }

  function resultat(envoi) {
    st.envoi = envoi;
    montrer(envoi.etat === "introuvable" ? introuvableHTML() : finHTML(st.d, envoi));
    annoncer(envoi.message);
  }

  function choisir() {
    st.envoi = null;
    choix.montrer(st.d, st.d.envoi?.etat === "en_cours" && st.d.envoi.cours !== cours.id, montrer);
  }

  // Seuls la barre et les états changent : reconstruire la liste ferait perdre le défilement et le focus.
  function maj(envoi) {
    zone("#nbk-avance").textContent = avance(envoi);
    zone("#nbk-barre").value = envoi.faits;
    st.lignes.forEach(([cle], i) => { if (envoi.documents[cle]) zone(`#nbk-e${i}`).textContent = libelle(envoi.documents[cle]); });
    const palier = Math.floor((envoi.faits * 4) / envoi.total);
    if (palier !== st.palier) annoncer(avance(envoi));  // à chaque quart, pas à chaque seconde
    st.palier = palier;
  }

  function enCours(envoi) {
    aVoir.set(cours.id, "manuel");
    st.envoi = envoi;
    st.lignes = lignesEnvoi(st.d, envoi);
    st.palier = Math.floor((envoi.faits * 4) / envoi.total);
    montrer(envoiHTML(st.d, envoi));
    annoncer(`Envoi en cours : ${envoi.faits} sur ${envoi.total}.`);
    maj(envoi);
    st.stop?.();
    st.stop = suivre(recevoir, { delai, erreur: (e) => { if (box.isConnected) echec(e); } });
  }

  function recevoir(envoi) {
    if (!box.isConnected) return;
    if (!envoi || envoi.cours !== cours.id) { st.stop?.(); st.envoi = null; charger(); return; }
    noterEnvoi(cours.id, envoi);
    st.envoi = envoi;
    if (envoi.etat === "en_cours") maj(envoi); else finir(envoi);
  }

  async function finir(envoi) {
    st.stop?.();
    st.envoi = envoi;
    try { st.d = await relire(cours.id); } catch { /* le résultat reste affiché, sans le lien à jour */ }
    if (!box.isConnected) return;                       // fermée entre-temps : à montrer à la prochaine ouverture
    aVoir.delete(cours.id);
    resultat(envoi);
  }

  async function lancer(cles) {
    if (!cles.length || st.occupe) return;
    st.occupe = true;
    zone("#nbk-erreur").hidden = true;
    try {
      const envoi = await envoyer(cours.id, cles);
      if (box.isConnected) { if (envoi.etat === "en_cours") enCours(envoi); else await finir(envoi); }
    } catch (e) {
      if (box.isConnected) echec(e);
    } finally {
      st.occupe = false;
    }
  }

  // Connecter, reconnecter après une expiration ou changer de compte : la même page de Google, puis retour ici.
  const versGoogle = () => connecter(retour, cours.id, ouvrir).catch((e) => echec(e));

  const ACTIONS = {
    fermer: () => close(),
    recharger: () => charger(true),
    retour: () => charger(),
    tout: () => choix.tout(),
    rien: () => choix.rien(),
    envoyer: () => lancer(choix.aEnvoyer()),
    reessayer: () => lancer(Object.entries(st.envoi.documents).filter(([, x]) => x.etat === "echec" || x.etat === "en_attente").map(([cle]) => cle)),
    arreter: async () => {
      zone('[data-nbk="fermer"]').focus();              // le bouton grisé perdrait le focus
      zone("#nbk-arreter").disabled = true;
      zone("#nbk-arret").textContent = "Le document en cours se termine.";
      annoncer("Le document en cours se termine.");
      try { await arreter(); } catch (e) {
        zone("#nbk-arreter").disabled = false;
        zone("#nbk-arret").textContent = "";
        echec(e);
      }
    },
    connecter: versGoogle,
    compte: versGoogle,
    reviser: () => { close(); ouvrirRevisionNotebook(cours, { ds: ds?.(), ouvrir, fermee }).catch((e) => toast(e.message, 8000)); },
    reconnecter: () => { close(); emit("auth-required", "Ta session Moodle a expiré. Reconnecte-toi."); },
    nouveau: async () => {
      try { if (!(await recreer(cours.id, confirmer)) || !box.isConnected) return; } catch (e) { echec(e); return; }
      charger();
    },
  };
  box.addEventListener("click", (e) => ACTIONS[e.target.closest("[data-nbk]")?.dataset.nbk]?.());
  box.addEventListener("change", (e) => choix.changer(e.target));

  charger();
}
