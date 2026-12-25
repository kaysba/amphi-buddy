"""L'onglet Révision : le menu, /api/notebook/matieres (sans jamais contacter Google), le parcours court autour de la connexion et
de l'envoi, les refus qui demandent une action ailleurs, et la page (sous Node, sans DOM)."""
import http.client
import json
import os
import re
import threading
import unittest
from unittest import mock

from tests import test_notebook as T          # le module, pas ses classes : unittest les rejouerait ici
from tests import test_notebook_front as F
from tests.faux_google import erreur
from tests.test_settings import load_dashboard


class AvecRoutes(T.AvecNotebooks):
    def setUp(self):
        super().setUp()
        self.d = load_dashboard()
        self.srv = self.d.Serveur(("127.0.0.1", 0), self.d.Handler)
        self.port = self.srv.server_address[1]
        fil = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()
        self.addCleanup(lambda: (self.srv.shutdown(), fil.join(5), self.srv.server_close()))
        for nom, valeur in (("DEMO", False), ("google", self.g), ("notebooks", self.n), ("PORT_ACTUEL", [self.port])):
            p = mock.patch.object(self.d, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        self.session = mock.patch.dict(self.d.SESSION, {"ok": True, "login": "eleve"})
        self.session.start()
        self.addCleanup(self.session.stop)

    def requete(self, chemin="/api/notebook/matieres"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", chemin)
        r = c.getresponse()
        texte = r.read().decode("utf-8", "replace")
        c.close()
        return r.status, json.loads(texte) if texte.startswith("{") else texte


class MatieresTest(AvecRoutes):
    def matieres(self):
        statut, r = self.requete()
        self.assertEqual(statut, 200, r)
        return r, {m["id"]: m for m in r["matieres"]}

    def test_chaque_situation(self):
        refuse = T.element(9, "z", fichiers=[T.fichier("z.zip")])
        self.liste = [
            T.un_cours(T.element(1, "Poly"), T.element(2, "TD1", cat="TD"), refuse),            # notebook, puis des nouveautés
            T.un_cours(T.element(11, "CM"), ident=106, nom="R3.06 Réseaux"),                     # pas de notebook
            T.un_cours(refuse, ident=107, nom="R3.07 SQL"),                                      # rien d'utilisable
            T.un_cours(ident=108, nom="R3.09 Vide"),
            {"id": 109, "name": "R3.10 En panne", "sections": [], "error": "Moodle n'a pas répondu"},
        ]
        self.envoyer("1", "2")
        self.liste[0] = T.un_cours(T.element(1, "Poly", modifie=T.LE_23 + 60), T.element(2, "TD1", cat="TD"),
                                   T.element(3, "TP1", cat="TP"), refuse)
        self.faux.requetes.clear()
        r, m = self.matieres()
        self.assertEqual(self.faux.requetes, [], "Google n'est pas contacté")
        self.assertEqual((r["connecte"], r["envoi"]["etat"]), (True, "fini"))
        self.assertEqual(m[105], {"id": 105, "lien": "https://notebook.google.com/notebook/nb-1", "auto": False, "acceptes": 3,
                                  "occupees": 2, "compte": {"envoyes": 1, "nouveaux": 1, "modifies": 1}})
        self.assertEqual(m[106], {"id": 106, "lien": None, "auto": False, "acceptes": 1, "occupees": 0,
                                  "compte": {"envoyes": 0, "nouveaux": 1, "modifies": 0}})
        self.assertEqual((m[107]["acceptes"], m[108]["acceptes"]), (0, 0))
        self.assertEqual(m[109], {"id": 109, "erreur": True})
        self.assertEqual([x["id"] for x in r["matieres"]], [105, 106, 107, 108, 109])            # l'ordre de Moodle

    def test_memes_comptes_que_la_fenetre(self):
        self.envoyer("1")
        cours = self.n.etat_cours(105)
        _, m = self.matieres()
        for cle in ("lien", "auto", "occupees", "compte"):
            self.assertEqual(m[105][cle], cours[cle], cle)

    def test_le_suivi_n_est_lu_qu_une_fois(self):
        self.liste = [T.un_cours(T.element(i, f"D{i}"), ident=100 + i) for i in range(5)]
        lectures = []
        vrai = self.n._charger
        with mock.patch.object(self.n, "_charger", lambda: lectures.append(1) or vrai()):
            self.n.matieres()
        self.assertEqual(len(lectures), 1)

    def test_deux_comptes(self):
        self.envoyer("1", "2")
        self.compte = "compte-b"
        _, m = self.matieres()
        self.assertEqual((m[105]["lien"], m[105]["occupees"], m[105]["compte"]["nouveaux"]), (None, 0, 2))

    def test_pendant_un_envoi(self):
        libere = self.retenir_un_envoi("1", "2")
        r, _ = self.matieres()
        self.assertEqual((r["envoi"]["etat"], r["envoi"]["cours"]), ("en_cours", 105))
        libere.set()
        self.assertTrue(self.n.attendre(15))

    def test_google_deconnecte(self):
        self.g.deconnecter()
        r, m = self.matieres()
        self.assertFalse(r["connecte"])
        self.assertEqual(m[105]["acceptes"], 2)

    def test_session_exigee(self):
        with mock.patch.dict(self.d.SESSION, {"ok": False}):
            statut, r = self.requete()
        self.assertEqual((statut, r["code"]), (401, "login_required"))

    def test_sans_identifiant_google(self):
        with mock.patch.object(self.g, "disponible", lambda: False):
            statut, r = self.requete()
        self.assertEqual(statut, 404, r)


class AidesTest(T.AvecNotebooks):
    CAS = (((404, erreur(404)), "ouvrir", "Ouvre une fois Gemini Notebook, puis réessaie."),
           ((403, erreur(403, "SERVICE_DISABLED")), "activer", "Active l'API Gemini Notebook dans ton projet Google Cloud."))

    def test_les_deux_refus_disent_quoi_faire(self):
        for reponse, aide, message in self.CAS:
            with self.subTest(aide=aide):
                self.faux.imposer("/v1/notebooks", *reponse)
                etat = self.envoyer()
                self.assertEqual((etat["etat"], etat.get("aide"), etat["message"]), ("panne", aide, message))

    def test_le_refus_au_televersement_arrete_tout(self):
        self.faux.imposer("/upload/", 403, erreur(403, "SERVICE_DISABLED"))
        etat = self.envoyer()
        self.assertEqual((etat["etat"], etat["aide"]), ("panne", "activer"))
        self.assertEqual(self.envois(), 1, "pas la peine d'essayer le document suivant")

    def test_pas_d_aide_ailleurs(self):
        self.assertNotIn("aide", self.envoyer())


# ── Le menu ──────────────────────────────────────────────────
def net(html):
    return html.replace("&#39;", "'")


def web(*chemin):
    with open(os.path.join(T.ROOT, "web", *chemin), encoding="utf-8") as f:
        return f.read()


class MenuTest(unittest.TestCase):
    def test_revision_entre_ressources_et_devoirs(self):
        nav = web("index.html").split('<nav class="nav"')[1].split("</nav>")[0]
        self.assertEqual(re.findall(r'data-route="(\w+)"', nav),
                         ["home", "planning", "ressources", "revision", "devoirs", "notes", "mails"])
        self.assertIn('<a href="#/revision" data-route="revision"><span data-icon="revision" data-size="20"></span>Révision</a>', nav)
        self.assertIn('revision: ["revision", viewRevision]', web("js", "router.js"))

    def test_la_roue_des_reglages(self):
        """Sous 760 px, Réglages quitte la barre du bas pour une roue en haut à droite, hors du contenu."""
        html = web("index.html")
        roue = re.search(r'<a class="roue"[^>]*>.*?</a>', html).group(0)
        for attendu in ('href="#/reglages"', 'data-route="reglages"', 'aria-label="Réglages"', 'data-icon="gear"'):
            self.assertIn(attendu, roue)
        self.assertLess(html.index("</aside>"), html.index(roue))
        self.assertLess(html.index(roue), html.index("<main"))
        self.assertIn(".roue", web("js", "router.js"))
        css = web("css", "layout.css")
        self.assertNotIn("only-mobile", css + html)
        bureau, mobile = css.split("@media (max-width: 759px)")
        self.assertIn(".roue { display: none; }", bureau)
        self.assertRegex(mobile, r"\.roue \{ display: (grid|flex)")
        self.assertNotRegex(mobile, r"\.roue \{[^}]*position: (fixed|absolute)")          # elle ne recouvre rien
        self.assertIn(".locked .roue { display: none; }", css)
        # La roue prend sa hauteur, le contenu le reste : sinon, sur une page courte, les deux se partagent le vide.
        self.assertIn("body:not(.locked) .app { grid-template-rows: auto 1fr; }", mobile)


# ── Le parcours court ────────────────────────────────────────
COMMUN = """
    const E = await import("./features/notebook/entree.js");
    const R = await import("./features/notebook/reglages.js");
    globalThis.history = { replaceState: (a, b, u) => { globalThis.adresse = u; } };
    const retour = async (code) => { location.search = `?notebook=${code}`; await R.retourNotebook(); return state.notebookMatiere; };
    const douze = (etat) => Array.from({ length: 12 }, (_, i) => doc(String(i), etat));
    const cherche = document.querySelector;
    document.querySelector = (s) => (s === "#sources" ? {} : cherche(s));       // la pastille d'état de Moodle
    routes["/api/resources"] = () => ({ courses: [COURS] });
    routes["/api/notebook/connexion"] = () => ({ url: "https://accounts.exemple/auth" });
    const envois = () => appels.filter((a) => a === "POST /api/notebook/envoyer").length;
"""


class Court(F.Front):
    PREAMBULE = F.PREAMBULE + COMMUN


class ParcoursTest(Court):
    def test_la_matiere_est_gardee_puis_sert_une_fois(self):
        r = self.node("""
            await D.connecter("#/revision", 105);
            const gardee = memoire[D.CLE_MATIERE];
            const premier = await retour("ok"), adresse = globalThis.adresse;
            state.notebookMatiere = null;
            dire({ gardee, premier, apres: memoire[D.CLE_MATIERE] ?? null, second: await retour("ok") ?? null, adresse });
        """)
        self.assertRegex(r["gardee"], r"^105:\d+$", "l'identifiant et l'heure, rien d'autre")
        self.assertEqual((r["premier"], r["apres"], r["second"], r["adresse"]), (105, None, None, "/#/revision"))

    def test_refusee_expiree_ou_remplacee(self):
        r = self.node("""
            routes["/api/notebook/retour"] = () => ({ message: "Accès refusé." });
            await D.connecter("#/revision", 105);
            const refusee = [await retour("access_denied") ?? null, memoire[D.CLE_MATIERE] ?? null];
            memoire[D.CLE_MATIERE] = `105:${Date.now() - 16 * 60000}`;
            const vieille = await retour("ok") ?? null;
            await D.connecter("#/revision", 105);
            await D.connecter("#/reglages");                  // abandonnée, puis une connexion depuis les Réglages
            dire({ refusee, vieille, reglages: await retour("ok") ?? null });
        """)
        self.assertEqual(r, {"refusee": [None, None], "vieille": None, "reglages": None})

    def test_au_retour_la_fenetre_d_envoi_s_ouvre_et_rien_ne_part(self):
        r = self.node("""
            routes["/api/notebook/cours"] = () => vue(douze("nouveau"));
            state.notebookMatiere = 105;
            await E.ouvrirDemandee({ ouvrir });
            await jusqua(() => fenetres[0]?.pied.includes("Envoyer 12"));
            await E.ouvrirDemandee({ ouvrir });
            await pause();
            dire({ fenetres: fenetres.length, envois: envois(), garde: state.notebookMatiere });
        """)
        self.assertEqual(r, {"fenetres": 1, "envois": 0, "garde": None})

    def test_matiere_inconnue_rien_ne_s_ouvre(self):
        r = self.node("""
            state.notebookMatiere = 999;
            await E.ouvrirDemandee({ ouvrir });
            routes["/api/resources"] = () => ({ statut: 503, error: "Moodle", code: "service_indisponible" });
            const F2 = await import("./core/api.js");
            F2.dropStore("/api/resources");
            state.notebookMatiere = 105;
            await E.ouvrirDemandee({ ouvrir });
            dire([fenetres.length, toasts]);
        """)
        self.assertEqual(r, [0, []])

    def test_ressources_non_connecte(self):
        r = self.node("""
            routes["/api/notebook/cours"] = () => vue(douze("nouveau"), { connecte: false });
            const z = zone();
            ligneNotebook(z, COURS);
            await jusqua(() => z.innerHTML);
            z.clic("creer");
            await jusqua(() => globalThis.parti);
            const avec = V.ligneHTML(vue(douze("envoye"), { connecte: false, lien: "about:blank" }), 105);
            dire({ sans: z.innerHTML, avec, gardee: memoire[D.CLE_MATIERE], fenetres: fenetres.length, adresse: memoire[D.CLE_RETOUR] });
        """)
        self.assertIn("12 documents peuvent aller dans Gemini Notebook.", r["sans"])
        self.assertIn('data-nbk="creer">Créer mon notebook</button>', r["sans"])
        self.assertIn('data-nbk="connecter">Connecter</button>', r["avec"])
        self.assertNotIn('data-nbk="creer"', r["avec"])
        self.assertEqual((r["gardee"].split(":")[0], r["fenetres"], r["adresse"]), ("105", 0, "#/ressources?cours=R3.06"))

    def test_connecter_depuis_la_fenetre_garde_la_matiere(self):
        r = self.node("""
            routes["/api/notebook/cours"] = () => vue([doc("1")], { connecte: false });
            const f = fenetre({ retour: "#/revision" });
            await jusqua(() => f.pied.includes("connecter"));
            f.clic("connecter");
            await jusqua(() => globalThis.parti);
            dire([memoire[D.CLE_MATIERE].split(":")[0], memoire[D.CLE_RETOUR]]);
        """)
        self.assertEqual(r, ["105", "#/revision"])


class FinEnvoiTest(Court):
    FIN = """
        let fini = false;
        routes["/api/notebook/cours"] = () => (fini ? vue([doc("1", "envoye")], { lien: "about:blank", occupees: 1 }) : vue([doc("1")]));
        routes["/api/notebook/envoyer"] = () => { fini = true; return { envoi: envoi({ 1: "envoye" }, "fini") }; };
    """

    def test_le_bouton_principal_devient_reviser(self):
        r = self.node("""
            const d = vue([doc("1", "envoye")], { lien: "about:blank" });
            dire({ bien: V.finHTML(d, envoi({ 1: "envoye" }, "fini")),
                   echec: V.finHTML(d, envoi({ 1: "echec" }, "fini")),
                   arrete: V.finHTML(d, envoi({ 1: "envoye" }, "annule")),
                   sans: V.finHTML({ ...d, lien: null }, envoi({ 1: "envoye" }, "fini")) });
        """)
        self.assertIn('class="btn primary" type="button" data-nbk="reviser">Réviser</button>', r["bien"]["pied"])
        self.assertIn('<a class="btn" href="about:blank"', r["bien"]["corps"])            # toujours là, en secondaire
        for cas in ("echec", "arrete", "sans"):
            self.assertNotIn('data-nbk="reviser"', r[cas]["pied"], cas)

    def test_avec_un_echec_reviser_passe_devant_reessayer_des_qu_un_document_est_pret(self):
        r = self.node("""
            const d = vue([doc("1", "envoye"), doc("2")], { lien: "about:blank" });
            dire({ partiel: V.finHTML(d, envoi({ 1: "envoye", 2: "echec" }, "fini")),
                   aucun: V.finHTML(d, envoi({ 1: "traitement", 2: "echec" }, "fini")),
                   sans: V.finHTML({ ...d, lien: null }, envoi({ 1: "envoye", 2: "echec" }, "fini")),
                   panne: V.finHTML(d, envoi({ 1: "envoye", 2: "en_attente" }, "panne")) });
        """)
        pied = r["partiel"]["pied"]
        secondaire = '<button class="btn" type="button" data-nbk="reessayer">Réessayer</button>'
        principal = '<button class="btn primary" type="button" data-nbk="reviser">Réviser</button>'
        self.assertIn(secondaire, pied)
        self.assertIn(principal, pied)
        self.assertLess(pied.index(secondaire), pied.index(principal), "le principal reste à droite")
        for cas in ("aucun", "sans", "panne"):
            self.assertIn('class="btn primary" type="button" data-nbk="reessayer">Réessayer</button>', r[cas]["pied"], cas)
            self.assertNotIn('data-nbk="reviser"', r[cas]["pied"], cas)

    def test_apres_un_envoi_partiel_les_deux_boutons_marchent(self):
        for action, attendu in (("reviser", {"fenetres": 2, "envois": [["1", "2"]]}),
                                ("reessayer", {"fenetres": 1, "envois": [["1", "2"], ["2"]]})):
            with self.subTest(action=action):
                r = self.node("""
                    const partis = [];
                    routes["/api/notebook/cours"] = () => (partis.length
                        ? vue([doc("1", "envoye"), doc("2")], { lien: "about:blank", occupees: 1 }) : vue([doc("1"), doc("2")]));
                    routes["/api/notebook/envoyer"] = () => {
                        partis.push(corps.at(-1).cles);
                        return { envoi: envoi({ 1: "envoye", 2: "echec" }, "fini") };
                    };
                    const f = fenetre();
                    await jusqua(() => f.pied.includes("Envoyer 2"));
                    f.clic("envoyer");
                    await jusqua(() => f.pied.includes('data-nbk="reviser"'));
                    f.clic(%s);
                    await pause(60);
                    dire({ fenetres: fenetres.length, envois: partis });
                    fenetres.forEach((x) => x.box.isConnected && x.close());
                """ % json.dumps(action))
                self.assertEqual(r, attendu)

    def test_reviser_ferme_la_fenetre_et_ouvre_la_consigne(self):
        for ds, attendu in (("() => ({ title: 'DS2 - R3.06 Réseaux', s: new Date(2026, 11, 28, 8), e: new Date(2026, 11, 28, 10) })", True),
                            ("undefined", False)):
            with self.subTest(avec_ds=attendu):
                r = self.node(self.FIN + """
                    let rendu = 0;
                    const f = fenetre({ ds: %s, fermee: () => { rendu++; } });
                    await jusqua(() => f.pied.includes("Envoyer 1"));
                    f.clic("envoyer");
                    await jusqua(() => f.pied.includes('data-nbk="reviser"'));
                    f.clic("reviser");
                    await jusqua(() => fenetres.length === 2);
                    const suite = fenetres[1];
                    suite.close();
                    dire({ fermee: !f.box.isConnected, rendu, consigne: suite.noeuds["#nbkr-consigne"].value, titre: suite.box.innerHTML });
                """ % ds)
                self.assertTrue(r["fermee"])
                self.assertEqual(r["rendu"], 2, "le focus est rendu après chacune des deux fenêtres")
                self.assertEqual("DS2 - R3.06" in r["consigne"], attendu)
                self.assertIn("Réviser dans mon notebook", r["titre"])


    def test_parti_depuis_un_ds_la_consigne_s_en_souvient(self):
        r = self.node(self.FIN + """
            const { boutonNotebook } = E;
            const z = zone();
            boutonNotebook(z, COURS, { ds: () => ({ title: "DS2 - R3.06 Réseaux", s: new Date(2026, 11, 28, 8), e: new Date(2026, 11, 28, 10) }) });
            await pause();
            state.notebookMatiere = 105;
            await E.ouvrirDemandee({ ouvrir });
            const f = fenetres[0];
            await jusqua(() => f.pied.includes("Envoyer 1"));
            f.clic("envoyer");
            await jusqua(() => f.pied.includes('data-nbk="reviser"'));
            f.clic("reviser");
            await jusqua(() => fenetres.length === 2);
            dire(fenetres[1].noeuds["#nbkr-consigne"].value);
        """)
        self.assertIn("DS2 - R3.06", r)


class AidesFrontTest(Court):
    def test_un_bouton_pour_chaque_refus(self):
        r = self.node("""
            const d = vue([doc("1")]);
            const fin = (autres) => V.finHTML(d, envoi({ 1: "en_attente" }, "panne", { message: "Refus.", ...autres }));
            dire({ ouvrir: fin({ aide: "ouvrir" }), activer: fin({ aide: "activer" }), rien: fin({}), inconnue: fin({ aide: "x" }) });
        """)
        cas = {"ouvrir": ("Ouvrir Gemini Notebook", "https://notebook.google.com"),
               "activer": ("Activer dans Google Cloud", "https://console.cloud.google.com/apis/library/notebook.googleapis.com")}
        for cle, (texte, adresse) in cas.items():
            corps = r[cle]["corps"]
            self.assertIn(f'href="{adresse}" target="_blank" rel="noopener noreferrer"', corps)
            self.assertIn(texte, corps)
            self.assertIn('data-nbk="reessayer">Réessayer</button>', r[cle]["pied"])
        for cle in ("rien", "inconnue"):
            self.assertNotIn("<a ", r[cle]["corps"])


# ── La page ──────────────────────────────────────────────────
# Une fausse page : des nœuds retrouvés par leur sélecteur, qui comptent leurs réécritures.
PAGE = """
    const { pageRevision, ordre } = await import("./features/revision/matieres.js");
    const W = await import("./features/revision/vues.js");
    const faussePage = () => {
      const noeuds = {}, ecoutes = {};
      const noeud = (cle) => (noeuds[cle] ||= { cle, html: "", ecrits: 0, hidden: false, textContent: "", ranges: [],
        get innerHTML() { return this.html; }, set innerHTML(v) { this.html = v; this.ecrits++; },
        contains: () => false, querySelector: () => null, append(x) { this.ranges.push(x.cle); } });
      return { isConnected: true, noeuds, querySelector: noeud, addEventListener: (t, f) => { ecoutes[t] = f; },
        clic: (rv, plus = {}) => ecoutes.click({ target: { closest: () => ({ dataset: { rv, ...plus } }) } }),
        html: (s) => noeuds[s]?.html || "", etat: (id) => noeuds[`[data-etat="${id}"]`]?.html || "" };
    };
    const jours = (n) => new Date(Date.now() + n * 86400000).toISOString();
    const ds = (titre, n) => ({ title: titre, type: "Examen", room: "A1", start: jours(n), end: jours(n + 0.05) });
    const cours = (id, code, nom = "Matière") => ({ id, name: `${code} ${nom}`, short: code });
    const COURSES = [cours(105, "R3.06", "Réseaux"), cours(106, "R3.07", "SQL"), cours(107, "R3.08", "Probabilités"), cours(108, "R3.09", "Vide")];
    const ligne = (id, autres = {}) => ({ id, lien: null, auto: false, acceptes: 12, occupees: 0,
      compte: { envoyes: 0, nouveaux: 12, modifies: 0 }, ...autres });
    const carnet = (id, autres = {}) => ligne(id, { lien: "about:blank", occupees: 12, compte: { envoyes: 12, nouveaux: 0, modifies: 0 }, ...autres });
    let matieres = [ligne(105), carnet(106), ligne(107), ligne(108, { acceptes: 0, compte: { envoyes: 0, nouveaux: 0, modifies: 0 } })];
    let serveur = { connecte: true, envoi: null }, evenements = [];
    routes["/api/resources"] = () => ({ courses: COURSES });
    routes["/api/planning"] = () => ({ events: evenements });
    routes["/api/notebook/matieres"] = () => ({ ...serveur, matieres });
    routes["/api/notebook/cours"] = (chemin) => {
      const id = +/id=(\d+)/.exec(chemin)[1], m = matieres.find((x) => x.id === id);
      return vue([doc("1", "envoye")], { lien: m.lien, occupees: m.occupees, connecte: serveur.connecte, envoi: serveur.envoi });
    };
    const verifs = () => appels.filter((a) => a.includes("verifier=1")).map((a) => +/id=(\d+)/.exec(a)[1]);
    const montrer = async (options = {}) => {
      const p = faussePage();
      pageRevision(p, { ouvrir, ...options });
      await pause(40);
      return p;
    };
"""


class Page(F.Front):
    PREAMBULE = F.PREAMBULE + COMMUN + PAGE


class LignesTest(Page):
    def test_chaque_ligne_du_tableau(self):
        r = self.node("""
            const l = (m, o = {}) => W.etatHTML(m, { connecte: true, envoi: null, perdu: false, ...o });
            const nouveautes = carnet(105, { compte: { envoyes: 9, nouveaux: 2, modifies: 1 } });
            dire({
              envoi: l(ligne(105), { envoi: { ...envoi(Object.fromEntries(Array.from({ length: 12 }, (_, i) => [String(i), i < 3 ? "envoye" : "en_attente"]))) } }),
              ailleurs: l(carnet(105), { envoi: { ...envoi({ 1: "en_attente" }), cours: 999 } }),
              perdu: l(carnet(105), { perdu: true }),
              sans: l(ligne(105)), un: l(ligne(105, { acceptes: 1 })),
              vide: l(carnet(105, { occupees: 0, compte: { envoyes: 0, nouveaux: 12, modifies: 0 } })),
              ajour: l(carnet(105)), nouveautes: l(nouveautes), coupee: l(nouveautes, { connecte: false }),
              erreur: l({ id: 105, erreur: true }),
            });
        """)
        texte = {c: net(re.sub(r'<span class="sr">.*?</span>|<svg.*?</svg>|<[^>]+>', " ", h)).split() for c, h in r.items()}
        texte = {c: " ".join(m) for c, m in texte.items()}
        self.assertEqual(texte, {
            "envoi": "Envoi : 3 sur 12. Voir",
            "ailleurs": "12 documents Réviser",
            "perdu": "Ton notebook n'est plus accessible. Tu as peut-être choisi un autre compte Google. Créer un nouveau notebook Changer de compte",
            "sans": "12 documents à envoyer Créer mon notebook",
            "un": "1 document à envoyer Créer mon notebook",
            "vide": "Aucun document envoyé Choisir les documents",
            "ajour": "12 documents Réviser",
            "nouveautes": "12 documents · 2 nouveaux, 1 modifié Réviser Envoyer les nouveautés",
            "coupee": "12 documents · 2 nouveaux, 1 modifié Réviser",
            "erreur": "Ce cours n'a pas pu être lu.",
        })

    def test_ordre_des_matieres(self):
        r = self.node("""
            dire(ordre([1, 2, 3, 4, 5, 6], new Map([[5, 200], [3, 100]]), new Set([3, 6, 2])));
        """)
        self.assertEqual(r, [3, 5, 2, 6, 1, 4])

    def test_la_page(self):
        r = self.node("""
            COURSES[0].name = 'R3.06 <img src=x onerror="a">';
            evenements = [ds("DS - R3.08 Probabilités", 3)];
            const p = await montrer();
            dire({ mat: p.html("#rv-matieres"), ds: p.html("#rv-ds"), connexion: p.html("#rv-connexion"), cachee: p.noeuds["#rv-connexion"].hidden,
                   envois: envois() });
        """)
        mat = r["mat"]
        self.assertNotIn("<img", mat)
        self.assertIn("&lt;img", mat)
        self.assertIn('href="#/ressources?cours=R3.07"', mat)
        visibles, replies = mat.split("<details", 1)
        self.assertEqual(re.findall(r'data-cours="(\d+)"', visibles), ["107", "106", "105"])   # le DS, le notebook, puis Moodle
        self.assertIn("Sans document utilisable (1)", replies)
        self.assertIn('data-cours="108"', replies)
        self.assertNotIn(" open", replies.split(">")[0])
        self.assertIn('href="#/ds?cours=R3.08', r["ds"])
        self.assertEqual((r["connexion"], r["cachee"], r["envois"]), ("", True, 0))

    def test_les_ds_arrivent_apres_les_matieres(self):
        r = self.node("""
            evenements = [ds("DS - R3.08 Probabilités", 3)];
            routes["/api/planning"] = async () => { await pause(60); return { events: evenements }; };
            const p = await montrer();
            const avant = p.html("#rv-matieres");
            await pause(60);
            dire({ avant: [...avant.matchAll(/data-cours="(\d+)"/g)].map((m) => m[1]), ranges: p.noeuds[".rv-liste"].ranges,
                   intacte: p.html("#rv-matieres") === avant });
        """)
        self.assertEqual(r["avant"], ["106", "105", "107", "108"])
        self.assertEqual(r["ranges"], ['[data-cours="107"]', '[data-cours="106"]', '[data-cours="105"]'])
        self.assertTrue(r["intacte"], "les lignes sont déplacées, pas redessinées")

    def test_les_prochains_ds(self):
        r = self.node("""
            evenements = [ds("DS - R3.07 SQL", 1), ...[2, 3, 4, 5, 6, 7].map((n) => ds(`DS${n} - R3.06 Réseaux`, n))];
            const p = await montrer();
            const cinq = p.html("#rv-ds"), boutons = [0, 1].map((i) => p.html(`[data-acte="${i}"]`));
            p.clic("autres");
            dire({ cinq, boutons, tout: p.html("#rv-ds") });
        """)
        self.assertEqual(r["cinq"].count('class="rv-ds'), 5)
        self.assertIn('data-rv="autres">Voir les autres (2)</button>', r["cinq"])
        self.assertEqual(r["tout"].count('class="rv-ds'), 7)
        self.assertNotIn("Voir les autres", r["tout"])
        self.assertIn('data-rv="reviser"', r["boutons"][0])            # R3.07 a un notebook
        self.assertIn(">Préparer<", r["boutons"][1])
        self.assertIn('href="#/ds?cours=R3.06', r["boutons"][1])

    def test_voir_les_autres_garde_le_bandeau_de_panne(self):
        r = self.node("""
            const evs = [1, 2, 3, 4, 5, 6].map((n) => ds(`DS${n} - R3.06 Réseaux`, n));
            routes["/api/planning"] = () => ({ events: evs, panne: { depuis: Date.now() / 1000, message: "ADE muet" } });
            const p = await montrer();
            const avant = p.html("#rv-ds");
            p.clic("autres");
            dire([avant, p.html("#rv-ds")]);
        """)
        for html in r:
            self.assertIn('data-reessayer="ade"', html)

    def test_sans_ds_ou_sans_emploi_du_temps(self):
        for reponse, attendu in (('{ events: [] }', "Aucun DS dans les deux prochains mois."),
                                 ('{ statut: 400, error: "Lien manquant", code: "ade_not_set" }', "emploi du temps"),
                                 ('{ statut: 503, error: "ADE muet", code: "service_indisponible" }', "ADE muet")):
            with self.subTest(attendu=attendu):
                r = self.node("""
                    routes["/api/planning"] = () => (%s);
                    const p = await montrer();
                    dire([p.html("#rv-ds"), p.etat(106)]);
                """ % reponse)
                self.assertIn(attendu, r[0])
                self.assertIn("Réviser", r[1])                          # la suite n'est pas bloquée

    def test_moodle_en_panne(self):
        r = self.node("""
            evenements = [ds("DS - R3.07 SQL", 1)];
            routes["/api/resources"] = () => ({ statut: 503, error: "Moodle muet", code: "service_indisponible" });
            const p = await montrer();
            dire([p.html("#rv-matieres"), p.html("#rv-ds"), appels.filter((a) => a.includes("notebook"))]);
        """)
        self.assertIn("Moodle muet", r[0])
        self.assertIn("data-reessayer", r[0])
        self.assertIn("R3.07 SQL", r[1])
        self.assertEqual(r[2], [])

    def test_sans_identifiant_google(self):
        r = self.node("""
            state.me = {};
            evenements = [ds("DS - R3.07 SQL", 1)];
            const p = await montrer();
            dire({ mat: p.html("#rv-matieres"), bouton: p.html('[data-acte="0"]'), connexion: p.html("#rv-connexion"), appels });
        """)
        self.assertIn("Tes cours sont dans", r["mat"])
        self.assertIn('href="#/ressources"', r["mat"])
        self.assertNotIn("data-etat", r["mat"])
        self.assertIn(">Préparer<", r["bouton"])
        self.assertEqual(r["connexion"], "")
        self.assertEqual([a for a in r["appels"] if "notebook" in a or "resources" in a], [])

    def test_google_non_connecte(self):
        r = self.node("""
            serveur = { connecte: false, envoi: null };
            state.notebook = { message: "<b>Accès refusé.</b>" };
            const p = await montrer();
            const haut = p.html("#rv-connexion");
            p.clic("connecter");
            await jusqua(() => globalThis.parti);
            const sans = memoire[D.CLE_MATIERE] ?? null;
            p.clic("creer", { id: "105" });
            await pause();
            dire({ haut, sans, gardee: memoire[D.CLE_MATIERE].split(":")[0], retour: memoire[D.CLE_RETOUR], reviser: p.etat(106),
                   fenetres: fenetres.length, verifs: verifs() });
        """)
        for attendu in ("Révise avec Gemini, à partir de tes cours.", "Connecte Google", "Envoie tes cours", "Révise",
                        "Prends ton compte Google personnel, pas celui de la fac.", "Connecter Google", "&lt;b&gt;Accès refusé."):
            self.assertIn(attendu, r["haut"])
        self.assertLess(r["haut"].index("pas celui de la fac"), r["haut"].index("Connecter Google"))
        self.assertIn('data-rv="reviser"', r["reviser"])                     # le lien suffit
        self.assertEqual((r["sans"], r["gardee"], r["retour"], r["fenetres"], r["verifs"]), (None, "105", "#/revision", 0, []))


class VerificationTest(Page):
    TROIS = """
        matieres = [carnet(105, { auto: true, compte: { envoyes: 1, nouveaux: 3, modifies: 0 } }), carnet(106), carnet(107), ligne(108)];
    """

    def test_une_par_une_puis_plus_rien_avant_une_minute(self):
        r = self.node(self.TROIS + """
            let en_cours = 0, ensemble = 0;
            const repondre = routes["/api/notebook/cours"];
            routes["/api/notebook/cours"] = async (c) => { ensemble = Math.max(ensemble, ++en_cours); await pause(5); en_cours--; return repondre(c); };
            await montrer();
            await pause(60);
            const premiere = verifs();
            const p = await montrer();                  // la page redessinée
            document.hidden = false;
            ecoutes.visibilitychange();
            await pause(40);
            dire({ premiere, apres: verifs(), ensemble, envois: envois(), poses: poses.visibilitychange });
        """)
        self.assertEqual(r, {"premiere": [105, 106, 107], "apres": [105, 106, 107], "ensemble": 1, "envois": 0, "poses": 1})

    def test_au_retour_sur_l_onglet_une_fois_la_minute_passee(self):
        r = self.node(self.TROIS + """
            D.reglages.revision = 80;
            await montrer();
            await pause(150);
            ecoutes.visibilitychange();
            await pause(60);
            dire([verifs(), envois()]);
        """)
        self.assertEqual(r, [[105, 106, 107, 105, 106, 107], 0])

    def test_un_retour_trop_tot_finit_par_revoir_toutes_les_matieres(self):
        """Les matières ont été vérifiées l'une après l'autre : au retour, leurs minutes ne finissent pas ensemble."""
        r = self.node(self.TROIS + """
            D.reglages.revision = 300;
            let n = 0;                                  // lentes la première fois, immédiates ensuite
            const repondre = routes["/api/notebook/cours"];
            routes["/api/notebook/cours"] = async (c) => { if (++n <= 3) await pause(60); return repondre(c); };
            await montrer();
            await pause(180);
            const premiere = verifs().length;
            ecoutes.visibilitychange();                 // aucune minute n'est finie
            await pause(900);
            dire([premiere, verifs()]);
        """)
        self.assertEqual(r, [3, [105, 106, 107, 105, 106, 107]])

    def test_un_minuteur_qui_sonne_1_ms_trop_tot_revoit_quand_meme_la_derniere(self):
        """setTimeout peut sonner environ 1 ms avant l'heure que donne Date.now() : la dernière matière ne doit pas être sautée."""
        r = self.node(self.TROIS + """
            let maintenant = Date.now(), n = 0;                // l'heure est à nous : elle n'avance que quand on le dit
            Date.now = () => maintenant;
            const longs = [], vrai = globalThis.setTimeout;    // les longs délais attendent qu'on les fasse sonner
            globalThis.setTimeout = (f, ms, ...a) => (ms > 10000 ? longs.push({ f, ms }) : vrai(f, ms, ...a));
            const sonner = async (avance) => { const m = longs.at(-1); maintenant += m.ms - avance; m.f(); await pause(40); };
            D.reglages.revision = 600000;
            const repondre = routes["/api/notebook/cours"];
            routes["/api/notebook/cours"] = (c) => { const r = repondre(c); if (++n <= 3) maintenant += 20000; return r; };
            await montrer();
            ecoutes.visibilitychange();                        // aucune minute n'est finie : on attend la première
            await sonner(0);                                   // à l'heure : la première est revue, les autres plus tard
            await sonner(1);                                   // 1 ms trop tôt pour la dernière
            dire(verifs());
        """)
        self.assertEqual(r, [105, 106, 107, 105, 106, 107])

    def test_une_par_une_meme_si_la_page_est_redessinee(self):
        r = self.node(self.TROIS + """
            let en_cours = 0, ensemble = 0;
            const repondre = routes["/api/notebook/cours"];
            routes["/api/notebook/cours"] = async (c) => { ensemble = Math.max(ensemble, ++en_cours); await pause(30); en_cours--; return repondre(c); };
            const premiere = await montrer();           // revient pendant la première vérification
            premiere.isConnected = false;
            await montrer();
            await pause(200);
            dire([ensemble, verifs()]);
        """)
        self.assertEqual(r, [1, [105, 106, 107]])

    def test_seule_la_ligne_qui_change_est_redessinee(self):
        r = self.node(self.TROIS + """
            const repondre = routes["/api/notebook/cours"];
            routes["/api/notebook/cours"] = (c) => (c.includes("id=106") ? { ...repondre(c), panne: { code: "introuvable", message: "disparu" } }
              : c.includes("id=105") ? vue([doc("1", "envoye"), doc("2"), doc("3"), doc("4")], { lien: "about:blank", auto: true, occupees: 12 })
              : vue(Array.from({ length: 12 }, (_, i) => doc(String(i), "envoye")), { lien: "about:blank", occupees: 12 }));
            const p = await montrer();
            await pause(60);
            dire({ ecrits: [105, 106, 107].map((id) => p.noeuds[`[data-etat="${id}"]`].ecrits), perdu: p.etat(106), verifs: verifs(),
                   liste: p.noeuds["#rv-matieres"].ecrits });
        """)
        self.assertEqual(r["ecrits"], [1, 2, 1])
        self.assertIn("plus accessible", net(r["perdu"]))
        self.assertEqual(r["verifs"], [105, 106, 107], "un notebook disparu n'arrête pas les autres")

    def test_ce_qui_arrete_la_serie(self):
        cas = {
            "page quittée": "await pause(5); p.isConnected = false;",
            "envoi": 'await pause(5); serveur = { connecte: true, envoi: { ...envoi({ 1: "en_cours" }), cours: 999 } };',
            "panne": 'routes["/api/notebook/cours"] = () => vue([], { lien: "about:blank", panne: { code: "panne", message: "Google muet" } });',
            "erreur": 'routes["/api/notebook/cours"] = () => ({ statut: 500, error: "boum" });',
        }
        pendant = ("page quittée", "envoi")              # survenus pendant la première vérification
        for nom, avant in cas.items():
            with self.subTest(nom=nom):
                r = self.node(self.TROIS + """
                    const repondre = routes["/api/notebook/cours"];
                    routes["/api/notebook/cours"] = async (c) => { await pause(20); return repondre(c); };
                    const p = faussePage();
                    %s
                    pageRevision(p, { ouvrir });
                    %s
                    await pause(150);
                    dire([verifs(), toasts]);
                """ % (("", avant) if nom in pendant else (avant, "")))
                self.assertEqual(r, [[105], []])

    def test_pendant_un_envoi_la_ligne_se_relit(self):
        r = self.node("""
            D.reglages.suiviAuto = 10;
            matieres = [carnet(105), carnet(106)];
            serveur = { connecte: true, envoi: envoi({ 1: "envoye", 2: "en_cours" }) };
            const p = await montrer();
            const pendant = p.etat(105);
            serveur = { connecte: true, envoi: envoi({ 1: "envoye", 2: "envoye" }, "fini") };
            await pause(60);
            const relu = appels.filter((a) => a === "GET /api/notebook/cours?id=105").length;
            await pause(60);
            dire({ pendant, apres: p.etat(105), relu, puis: appels.filter((a) => a === "GET /api/notebook/cours?id=105").length, verifs: verifs() });
        """)
        self.assertIn("Envoi : 1 sur 2.", r["pendant"])
        self.assertIn("Réviser", r["apres"])
        self.assertEqual((r["relu"] > 0, r["puis"] == r["relu"], r["verifs"]), (True, True, []))


class BoutonsTest(Page):
    def test_reviser_avec_ou_sans_ds(self):
        for plus, attendu in (('{ id: "106", ds: "0" }', True), ('{ id: "106" }', False)):
            with self.subTest(avec_ds=attendu):
                r = self.node("""
                    evenements = [ds("DS2 - R3.07 SQL", 1)];
                    const p = await montrer();
                    p.clic("reviser", %s);
                    await jusqua(() => fenetres.length);
                    await pause();
                    dire(fenetres[0].noeuds["#nbkr-consigne"].value);
                """ % plus)
                self.assertEqual("DS2 - R3.07" in r, attendu)
                self.assertIn("R3.07 SQL", r)

    def test_les_fenetres_d_envoi(self):
        for action in ("voir", "creer", "choisir", "envoyer"):
            with self.subTest(action=action):
                r = self.node("""
                    const p = await montrer();
                    p.clic("%s", { id: "105" });
                    await jusqua(() => fenetres[0]?.pied);
                    dire([fenetres.length, fenetres[0].box.innerHTML.includes("Envoyer dans Gemini Notebook"), envois(), globalThis.parti ?? null]);
                """ % action)
                self.assertEqual(r, [1, True, 0, None])

    def test_creer_un_nouveau_notebook(self):
        r = self.node("""
            routes["/api/notebook/oublier"] = () => ({});
            const p = await montrer({ confirmer: async () => true });
            matieres[1] = ligne(106);
            p.clic("nouveau", { id: "106" });
            await jusqua(() => fenetres[0]?.pied);
            await pause();
            dire([p.etat(106), appels.includes("POST /api/notebook/oublier"), envois()]);
        """)
        self.assertIn("Créer mon notebook", r[0])
        self.assertEqual(r[1:], [True, 0])


if __name__ == "__main__":
    unittest.main()
