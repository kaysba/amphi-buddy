/* La fenêtre « Envoyer dans Gemini Notebook » : choisir, suivre l'envoi, voir le résultat. Le HTML est dans vues.js. */
import { toast } from "../../core/api.js";
import { lienRessources } from "../../core/cours.js";
import { emit } from "../../core/events.js";
import { confirmModal, openModal } from "../../core/modal.js";
import { RYTHME, arreter, connecter, envoyer, noterEnvoi, oublier, perdu, relire, suivre, verifier } from "./donnees.js";
import { aEnvoyer, avance, cadreHTML, chargementHTML, choixHTML, compte, connexionHTML, envoiHTML, erreurHTML, finHTML, introuvableHTML,
  libelle, lignesEnvoi } from "./vues.js";

const EXPIREE = "Ta session a expiré. Reconnecte-toi.";
let ouverte = null;
const aVoir = new Set();                                // cours dont le résultat d'un envoi n'a pas encore été montré

// Envoi réussi, et le prof a déposé autre chose depuis : autant proposer tout de suite les nouveautés.
const depasse = (d, e) => e.etat === "fini" && (d.compte.nouveaux || d.compte.modifies) && !Object.values(e.documents).some((x) => x.etat === "echec");

export function ouvrirEnvoi(cours, { ouvrir = openModal, confirmer = confirmModal, delai = RYTHME, fermee } = {}) {
  if (ouverte?.isConnected) return;
  const st = { d: null, choix: new Set(), envoi: null, lignes: [], stop: null, palier: 0, occupe: false };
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
    if (e.code === "notebook_not_connected") { montrer(connexionHTML({ panne: e })); return; }
    if (ecran) { montrer(ecran); return; }
    const erreur = zone("#nbk-erreur");
    erreur.textContent = e.message;
    erreur.hidden = false;
  }

  async function charger() {
    montrer(chargementHTML(), false);
    zone('[data-nbk="fermer"]').focus();
    try { st.d = await verifier(cours.id); } catch (e) { if (box.isConnected) echec(e, erreurHTML(e.message)); return; }
    if (box.isConnected) aiguiller();
  }

  function aiguiller() {
    const d = st.d, e = d.envoi, ici = e?.cours === cours.id;
    if (!d.connecte || d.panne?.code === "deconnecte") montrer(connexionHTML(d));
    else if (ici && e.etat === "en_cours") enCours(e);
    else if (perdu(cours.id) && d.lien) montrer(introuvableHTML());
    else if (ici && aVoir.delete(cours.id) && !depasse(d, e)) resultat(e);   // terminé pendant que la fenêtre était fermée
    else choisir();
  }

  function resultat(envoi) {
    st.envoi = envoi;
    montrer(envoi.etat === "introuvable" ? introuvableHTML() : finHTML(st.d, envoi));
    annoncer(envoi.message);
  }

  function choisir() {
    st.envoi = null;
    st.choix = new Set(st.d.documents.filter((x) => x.coche).map((x) => x.cle));
    st.autre = st.d.envoi?.etat === "en_cours" && st.d.envoi.cours !== cours.id;
    montrer(choixHTML(st.d, st.choix, { autre: st.autre }));
    annoncer(compte(st.d, st.choix).phrase);
  }

  function majCompte() {
    const c = compte(st.d, st.choix);
    zone("#nbk-compte").textContent = c.phrase;
    zone("#nbk-trop").textContent = c.alerte;
    zone("#nbk-envoyer").textContent = c.bouton;
    zone("#nbk-envoyer").disabled = !c.n || st.autre;
    annoncer(`${c.phrase} ${c.alerte}`.trim());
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
    aVoir.add(cours.id);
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
      aVoir.add(cours.id);
      if (box.isConnected) { if (envoi.etat === "en_cours") enCours(envoi); else await finir(envoi); }
    } catch (e) {
      if (box.isConnected) echec(e);
    } finally {
      st.occupe = false;
    }
  }

  const ACTIONS = {
    fermer: () => close(),
    recharger: charger,
    retour: charger,
    envoyer: () => lancer(aEnvoyer(st.d, st.choix)),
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
    connecter: () => connecter(lienRessources(cours, "")).catch((e) => echec(e)),
    reconnecter: () => { close(); emit("auth-required", "Ta session Moodle a expiré. Reconnecte-toi."); },
    nouveau: async () => {
      const oui = await confirmer({ title: "Créer un nouveau notebook ?", ok: "Créer",
        text: "Amphi Buddy oublie l'ancien et tu choisis les documents à envoyer. Rien n'est supprimé chez Google." });
      if (!oui || !box.isConnected) return;
      try { await oublier(cours.id); } catch (e) { echec(e); return; }
      charger();
    },
  };
  box.addEventListener("click", (e) => ACTIONS[e.target.closest("[data-nbk]")?.dataset.nbk]?.());
  box.addEventListener("change", ({ target: t }) => {
    if (t.dataset.cle === undefined) return;
    if (t.checked) st.choix.add(t.dataset.cle); else st.choix.delete(t.dataset.cle);
    majCompte();
  });

  charger();
}
