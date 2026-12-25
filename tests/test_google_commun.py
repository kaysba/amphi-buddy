"""La version d'essai : l'identifiant Google commun (exe ou --google-commun), le jeton lié à son identifiant, la connexion
expirée, la construction pour les amis et rien de secret dans le dépôt. Contre le faux Google : aucune vraie valeur."""
import contextlib
import errno
import http.client
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
import urllib.request
import zipfile
from unittest import mock

from sources import __version__, appli, demo_notebook, notebook_api as nb
from sources.common import SourceError
from tests import test_notebook as T          # les modules, pas leurs classes : unittest les rejouerait ici
from tests import test_notebook_api as A
from tests import test_notebook_front as F
from tests import test_revision as R
from tests.faux_google import CLIENT_ID, erreur, fichier_client
from tests.test_settings import free_port, load_dashboard

ROOT = A.ROOT
COMMUN_ID = "456-faux-commun.apps.googleusercontent.com"
CODE_COMMUN = "GOCSPX" + "-faux-commun"
COMMUN = {"client_id": COMMUN_ID, "client_secret": CODE_COMMUN}
EXPIREE = "Ta connexion à Google a expiré."
INDISPONIBLE = "Gemini Notebook n'est pas disponible pour l'instant. Préviens la personne qui t'a donné l'appli."


class Commun:
    """De quoi jouer l'exe et --google-commun, à mélanger avec une base qui a `self.tmp` et `self.faux`."""

    def setUp(self):
        super().setUp()
        self.remplacer(nb, "_essai", None)
        self.faux.clients[COMMUN_ID] = CODE_COMMUN

    def remplacer(self, cible, nom, valeur, **options):
        p = mock.patch.object(cible, nom, valeur, **options)
        p.start()
        self.addCleanup(p.stop)

    def fichier_commun(self, **options):
        return fichier_client(os.path.join(self.tmp, "client_commun_fictif.json"), **{**COMMUN, **options})

    def essai(self):
        nb.utiliser_commun(self.fichier_commun())

    def exe(self, contenu=COMMUN):
        """Comme dans l'exe : sys.frozen, et les fichiers embarqués dans sys._MEIPASS."""
        dossier = os.path.join(self.tmp, "embarque")
        os.makedirs(dossier, exist_ok=True)
        with open(os.path.join(dossier, "google_commun.json"), "w", encoding="utf-8") as f:
            f.write(contenu if isinstance(contenu, str) else json.dumps(contenu))
        self.remplacer(sys, "frozen", True, create=True)
        self.remplacer(sys, "_MEIPASS", dossier, create=True)

    def actif(self, client=None):
        url = (client or self.g).auth_url(8765)
        return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["client_id"]


# ── 2. Quel identifiant ──────────────────────────────────────
class OrdreTest(Commun, A.AvecGoogle):
    def test_sans_rien_de_commun_c_est_le_personnel(self):
        self.assertEqual((self.actif(), self.g.commun()), (CLIENT_ID, False))

    def test_l_exe_prend_le_sien_avant_le_personnel(self):
        self.exe()
        self.assertEqual((self.actif(), self.g.commun()), (COMMUN_ID, True))

    def test_l_essai_passe_devant_celui_de_l_exe(self):
        self.exe({"client_id": "789-faux-exe.apps.googleusercontent.com", "client_secret": "x"})
        self.essai()
        self.assertEqual((self.actif(), self.g.commun()), (COMMUN_ID, True))

    def test_l_essai_ne_copie_rien(self):
        self.essai()
        self.assertEqual(os.listdir(self.donnees), ["google_client.json"])

    def test_avec_les_sources_le_fichier_a_la_racine_n_est_jamais_lu(self):
        with open(os.path.join(self.tmp, "google_commun.json"), "w", encoding="utf-8") as f:
            json.dump(COMMUN, f)
        with mock.patch.object(nb.chemins, "racine", return_value=self.tmp):
            self.assertEqual((self.actif(), self.g.commun()), (CLIENT_ID, False))

    def test_un_fichier_embarque_abime_ne_compte_pas(self):
        for contenu in ("pas du json", "[]", {"client_id": COMMUN_ID}):
            with self.subTest(contenu=contenu):
                self.exe(contenu)
                self.assertEqual((self.actif(), self.g.commun()), (CLIENT_ID, False))

    def test_le_commun_suffit(self):
        os.remove(os.path.join(self.donnees, "google_client.json"))
        self.exe()
        self.assertTrue(self.g.disponible())

    def test_essai_avec_un_mauvais_fichier(self):
        web = fichier_client(os.path.join(self.tmp, "web.json"), cle="web", **COMMUN)
        for chemin, attendu in ((web, "Application de bureau"), ("", "--google-commun"),
                                (os.path.join(self.tmp, "absent.json"), "introuvable")):
            with self.subTest(attendu=attendu), self.assertRaises(SourceError) as ctx:
                nb.utiliser_commun(chemin)
            self.assertIn(attendu, str(ctx.exception))
            self.assertNotIn(CODE_COMMUN, str(ctx.exception))
            self.assertNotIn(COMMUN_ID, str(ctx.exception))
        self.assertFalse(self.g.commun())


class JetonTest(Commun, A.AvecGoogle):
    def rien_ne_part(self):
        """Non connecté, et le jeton ne sort pas, même périmé."""
        self.faux.requetes.clear()
        self.assertEqual((self.g.connecte(), self.g.expire()), (False, False))
        with self.assertRaises(nb.NonConnecte) as ctx:
            self.g.sources("notebooks/nb-1")
        self.assertNotIsInstance(ctx.exception, nb.Expiree)
        self.assertEqual(self.faux.requetes, [])

    def test_le_jeton_retient_son_identifiant_meme_renouvele(self):
        self.connecter()
        self.assertEqual(self.jetons()["client_id"], CLIENT_ID)
        self.expirer()
        self.g.sources("notebooks/nb-1")
        self.assertEqual(self.jetons()["client_id"], CLIENT_ID)

    def test_le_jeton_d_un_autre_identifiant_n_est_jamais_envoye(self):
        self.connecter()
        avant = self.jetons()
        self.essai()
        self.rien_ne_part()
        self.expirer()
        self.rien_ne_part()
        nb._essai = None
        self.assertEqual(self.jetons()["refresh_token"], avant["refresh_token"], "le jeton est gardé pour son identifiant")
        self.assertTrue(self.g.connecte())

    def test_dans_l_autre_sens_aussi(self):
        self.essai()
        self.connecter()
        self.assertEqual(self.jetons()["client_id"], COMMUN_ID)
        nb._essai = None
        self.rien_ne_part()

    def test_un_ancien_jeton_sans_identifiant_est_au_personnel(self):
        self.connecter()
        ancien = {k: v for k, v in self.jetons().items() if k != "client_id"}
        nb.save_secret("google_token.json", ancien)
        self.assertTrue(self.g.connecte())
        self.g.sources("notebooks/nb-1")
        self.essai()
        self.rien_ne_part()

    def test_se_deconnecter_ne_revoque_pas_le_jeton_d_un_autre(self):
        self.connecter()
        self.essai()
        self.faux.requetes.clear()
        self.assertTrue(self.g.deconnecter())
        self.assertEqual(self.faux.requetes, [])
        self.assertIsNone(self.jetons())

    def test_la_connexion_finit_avec_l_identifiant_qui_l_a_commencee(self):
        adresse = self.g.auth_url(8765)
        self.essai()
        self.g.finir(self.faux.autoriser(adresse))
        self.assertEqual(self.jetons()["client_id"], CLIENT_ID)


# ── 3. Connexion expirée, textes ─────────────────────────────
class ExpirationTest(Commun, A.AvecGoogle):
    def retirer_chez_google(self):
        self.connecter()
        self.expirer()
        self.faux.renouvellements.clear()

    def test_une_connexion_expiree_laisse_une_marque_sans_jeton(self):
        self.retirer_chez_google()
        with self.assertRaises(nb.Expiree) as ctx:
            self.g.sources("notebooks/nb-1")
        self.assertIsInstance(ctx.exception, nb.NonConnecte)
        self.assertEqual(str(ctx.exception), EXPIREE)
        self.assertEqual(self.jetons(), {"client_id": CLIENT_ID, "expire": True})
        self.assertEqual((self.g.connecte(), self.g.expire()), (False, True))

    def test_la_marque_reste_apres_une_relance_sans_rien_contacter(self):
        self.retirer_chez_google()
        with self.assertRaises(nb.Expiree):
            self.g.sources("notebooks/nb-1")
        self.faux.requetes.clear()
        relance = nb.Google()
        self.assertTrue(relance.expire())
        with self.assertRaises(nb.Expiree):
            relance.sources("notebooks/nb-1")
        self.assertEqual(self.faux.requetes, [])

    def test_une_nouvelle_connexion_l_efface(self):
        self.retirer_chez_google()
        with self.assertRaises(nb.Expiree):
            self.g.sources("notebooks/nb-1")
        self.connecter()
        self.assertEqual((self.g.connecte(), self.g.expire()), (True, False))

    def test_une_deconnexion_voulue_n_est_pas_une_expiration(self):
        self.connecter()
        self.g.deconnecter()
        self.assertFalse(self.g.expire())
        with self.assertRaises(nb.NonConnecte) as ctx:
            self.g.sources("notebooks/nb-1")
        self.assertNotIsInstance(ctx.exception, nb.Expiree)

    def test_la_marque_d_un_autre_identifiant_ne_compte_pas(self):
        self.retirer_chez_google()
        with self.assertRaises(nb.Expiree):
            self.g.sources("notebooks/nb-1")
        self.essai()
        self.assertFalse(self.g.expire())

    def test_api_desactivee_sans_parler_d_api_avec_le_commun(self):
        for commun, message, aide in ((False, "Active l'API", "activer"), (True, INDISPONIBLE, "")):
            with self.subTest(commun=commun):
                if commun:
                    self.essai()
                self.connecter()
                self.faux.imposer("/v1/notebooks/nb-1/sources", 403, erreur(403, "SERVICE_DISABLED"))
                with self.assertRaises(nb.ApiDesactivee) as ctx:
                    self.g.sources("notebooks/nb-1")
                self.assertIn(message, str(ctx.exception))
                self.assertEqual(ctx.exception.aide, aide)
        for mot in ("API", "projet"):
            self.assertNotIn(mot, INDISPONIBLE)


class EnvoiTest(Commun, T.AvecNotebooks):
    def retirer_chez_google(self):
        self.expirer()
        self.faux.renouvellements.clear()

    def test_un_envoi_qui_tombe_sur_une_expiration_le_dit(self):
        self.retirer_chez_google()
        fin = self.envoyer("1")
        self.assertEqual((fin["etat"], fin["message"]), ("deconnecte", EXPIREE))
        with self.assertRaises(nb.Expiree):
            self.n.envoyer(105, ["1"])

    def test_la_matiere_et_la_page_revision_le_savent_sans_toucher_au_suivi(self):
        self.envoyer("1")
        self.assertNotIn("expire", self.n.etat_cours(105))
        self.assertNotIn("expire", self.n.matieres())
        avant = self.suivi()
        self.retirer_chez_google()
        d = self.n.etat_cours(105, verifier=True)
        self.assertEqual(d["panne"], {"code": "deconnecte", "message": EXPIREE})
        self.assertEqual((d["connecte"], d["expire"]), (False, True))
        matieres = self.n.matieres()
        self.assertEqual((matieres["connecte"], matieres["expire"]), (False, True))
        self.assertEqual(self.suivi(), avant)


class RoutesTest(Commun, T.AvecNotebooks):
    """Le vrai serveur, hors démo, avec une session ouverte."""

    def setUp(self):
        super().setUp()
        self.d = load_dashboard()
        self.srv = self.d.Serveur(("127.0.0.1", 0), self.d.Handler)
        self.port = self.srv.server_address[1]
        fil = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()
        self.addCleanup(lambda: (self.srv.shutdown(), fil.join(5), self.srv.server_close()))
        for nom, valeur in (("DEMO", False), ("google", self.g), ("notebooks", self.n), ("PORT_ACTUEL", [self.port])):
            self.remplacer(self.d, nom, valeur)
        session = mock.patch.dict(self.d.SESSION, {"ok": True, "login": "eleve"})
        session.start()
        self.addCleanup(session.stop)

    def requete(self, chemin, methode="GET"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        entetes = {"Content-Type": "application/json", "Origin": f"http://localhost:{self.port}"}
        c.request(methode, chemin, body=b"{}" if methode == "POST" else None, headers=entetes)
        r = c.getresponse()
        texte = r.read().decode("utf-8", "replace")
        c.close()
        return r.status, texte

    def notebook(self):
        texte = self.requete("/api/me")[1]
        for secret in (CLIENT_ID, COMMUN_ID, CODE_COMMUN):
            self.assertNotIn(secret, texte)
        return json.loads(texte).get("notebook")

    def test_me_dit_commun_sans_donner_l_identifiant(self):
        self.assertEqual(self.notebook(), {"connecte": True, "commun": False})
        self.essai()
        self.assertEqual(self.notebook(), {"connecte": False, "commun": True})
        url = json.loads(self.requete("/api/notebook/connexion", "POST")[1])["url"]
        self.assertIn(urllib.parse.quote(COMMUN_ID), url)

    def test_me_dit_que_la_connexion_a_expire(self):
        self.expirer()
        self.faux.renouvellements.clear()
        with self.assertRaises(nb.Expiree):
            self.g.sources("notebooks/nb-1")
        self.assertEqual(self.notebook(), {"connecte": False, "commun": False, "expire": True})

    def test_un_appel_sur_une_connexion_expiree_a_son_code(self):
        self.expirer()
        self.faux.renouvellements.clear()
        with self.assertRaises(nb.Expiree):
            self.g.sources("notebooks/nb-1")
        statut, texte = self.requete("/api/notebook/envoyer", "POST")
        self.assertEqual((statut, json.loads(texte)), (401, {"error": EXPIREE, "code": "notebook_expired"}))

    def test_la_demo_n_en_utilise_aucun(self):
        self.essai()
        self.exe()
        with mock.patch.object(self.d, "DEMO", True):
            self.assertIsNone(self.notebook())
            self.assertEqual(self.requete("/api/notebook/connexion", "POST")[0], 404)


class CommandeTest(A.Dossier):
    def lancer(self, *arguments):
        env = {**os.environ, "AMPHI_BUDDY_DATA": self.donnees, "PYTHONIOENCODING": "utf-8"}
        return subprocess.run([sys.executable, "dashboard.py", "--no-browser", *arguments], cwd=ROOT, env=env,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60)

    def refuse(self, attendu, *arguments):
        r = self.lancer(*arguments)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn(attendu, r.stderr)
        for secret in (COMMUN_ID, CODE_COMMUN):
            self.assertNotIn(secret, r.stdout + r.stderr)

    def commun(self, **options):
        return fichier_client(os.path.join(self.tmp, "client_commun_fictif.json"), **{**COMMUN, **options})

    def test_google_commun_refuse_en_demo_et_avec_un_mauvais_fichier(self):
        self.refuse("démo", "--demo", "--google-commun", self.commun())
        self.refuse("Application de bureau", "--google-commun", self.commun(cle="web"))
        self.refuse("--google-commun", "--google-commun")

    def test_commun_ne_sert_qu_avec_la_demo_du_notebook(self):
        self.refuse("--commun", "--commun")
        self.refuse("--commun", "--demo", "--commun")

    def test_une_instance_deja_lancee_est_dite(self):
        d = load_dashboard()

        def fatal(message, details=""):
            raise SystemExit(message)

        with mock.patch.object(d, "Serveur", side_effect=OSError(errno.EADDRINUSE, "pris")), \
                mock.patch.object(appli, "identifier", return_value={"app": appli.NOM, "empreinte": appli.EMPREINTE}), \
                mock.patch.object(d, "_ouvrir_instance_existante") as ouvrir, mock.patch.object(d, "_fatal", fatal), \
                mock.patch.object(d, "DEMO", False), mock.patch.object(sys, "argv", ["dashboard.py", "--google-commun", "x"]):
            with self.assertRaises(SystemExit) as ctx:
                d._prendre_le_port(8765)
        self.assertIn("quitte", str(ctx.exception))
        ouvrir.assert_not_called()


class DemoTest(unittest.TestCase):
    def test_la_demo_ordinaire_ne_change_pas(self):
        client, _ = demo_notebook.preparer()
        self.assertEqual((client.connecte(), client.commun(), client.expire()), (True, False, False))

    def test_la_demo_commune_part_non_connectee_et_sait_expirer(self):
        client, _ = demo_notebook.preparer(commun=True)
        self.assertEqual((client.connecte(), client.commun(), client.expire()), (False, True, False))
        client.finir("")
        client.expirer()
        self.assertEqual((client.connecte(), client.expire()), (True, False))     # comme en vrai : au prochain appel
        with self.assertRaises(nb.Expiree):
            client.creer("")
        self.assertEqual((client.connecte(), client.expire()), (False, True))
        client.finir("")
        self.assertEqual((client.connecte(), client.expire()), (True, False))

    def test_le_serveur_de_demo(self):
        port = free_port()
        with tempfile.TemporaryDirectory() as donnees:
            p = subprocess.Popen([sys.executable, "dashboard.py", "--demo", "--notebook", "--commun", "--port", str(port),
                                  "--no-browser"], cwd=ROOT, env={**os.environ, "AMPHI_BUDDY_DATA": donnees},
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(150):
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/me", timeout=1) as r:
                            me = json.load(r)
                        break
                    except OSError:
                        time.sleep(0.1)
                self.assertEqual(me["notebook"], {"connecte": False, "commun": True})
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/notebook/demo/expirer", timeout=5) as r:
                    self.assertEqual(r.status, 200)
            finally:
                p.terminate()
                p.wait(10)


# ── 3. Ce que voit l'étudiant ────────────────────────────────
PHRASES = ("Prends ton compte Google personnel, pas celui de la fac.",
           "Google va afficher « Google n'a pas validé cette appli ». C'est normal : Amphi Buddy est un projet étudiant.",
           "Pour continuer : Paramètres avancés, puis « Accéder à Amphi Buddy (non sécurisée) ».",
           "Google affiche l'adresse du développeur : continue seulement si c'est bien la personne qui t'a donné l'appli.",
           "L'accès demandé par Google couvre tous tes notebooks. Amphi Buddy n'utilise que ceux qu'il crée.",
           "Si Google refuse l'accès, préviens la personne qui t'a donné l'appli.")
AUTRE = "Tu as peut-être choisi un autre compte Google."
# La version d'essai : commun, pas encore connecté. `parti` : l'adresse où le navigateur est envoyé.
ESSAI = """
    const C = await import("./features/notebook/connexion.js");
    state.me = { notebook: { connecte: false, commun: true } };
    const demandes = () => appels.filter((a) => a === "POST /api/notebook/connexion").length;
    const ouverte = () => fenetres.filter((f) => f.options.id === "notebook-avant" && f.box.isConnected);
"""


class FenetreAvantGoogleTest(R.Court):
    PREAMBULE = R.Court.PREAMBULE + ESSAI

    def test_rien_ne_part_avant_continuer(self):
        r = self.node("""
            const p = C.connecter("#/revision", 105, ouvrir);
            await pause();
            const avant = [demandes(), { ...memoire }, globalThis.parti ?? null];
            const f = ouverte()[0], html = f.box.innerHTML;
            f.clic("continuer");
            await p;
            dire({ avant, html, apres: [demandes(), memoire["amphi.notebook.retour"], memoire["amphi.notebook.matiere"].split(":")[0],
                   globalThis.parti], ouvertes: ouverte().length });
        """)
        self.assertEqual(r["avant"], [0, {}, None])
        self.assertEqual(r["apres"], [1, "#/revision", "105", "https://accounts.exemple/auth"])
        self.assertEqual(r["ouvertes"], 0)
        html = F.net(r["html"])
        self.assertIn(">Connecter Google</h2>", html)
        paragraphes = [re.sub(r"<[^>]+>", "", p).replace("&nbsp;", " ").strip() for p in re.findall(r"<p>(.*?)</p>", html, re.S)]
        self.assertEqual(paragraphes, list(PHRASES))                  # ces phrases-là, dans cet ordre, et rien d'autre
        self.assertIn(f"<strong>{PHRASES[0]}</strong>", html)
        self.assertIn('class="btn primary" type="button" data-nbk="continuer">Continuer vers Google</button>', html)
        self.assertIn('data-nbk="fermer">Annuler</button>', html)

    def test_annuler_ne_laisse_rien(self):
        r = self.node("""
            const a = C.connecter("#/revision", 105, ouvrir);
            await pause();
            ouverte()[0].clic("fermer");
            await a;
            const b = C.connecter("#/revision", 105, ouvrir);      // Échap ou clic sur le fond : la même chose
            await pause();
            ouverte()[0].close();
            await b;
            dire([demandes(), memoire, globalThis.parti ?? null, fenetres.length]);
        """)
        self.assertEqual(r, [0, {}, None, 2])

    def test_deux_clics_une_seule_fenetre(self):
        r = self.node("""
            C.connecter("#/revision", null, ouvrir);
            C.connecter("#/revision", null, ouvrir);
            await pause();
            dire(fenetres.length);
        """)
        self.assertEqual(r, 1)

    def test_avec_le_personnel_pas_de_fenetre(self):
        r = self.node("""
            state.me = { notebook: { connecte: false, commun: false } };
            await C.connecter("#/revision", 105, ouvrir);
            dire([fenetres.length, demandes(), globalThis.parti]);
        """)
        self.assertEqual(r, [0, 1, "https://accounts.exemple/auth"])

    def test_une_panne_apres_continuer_remonte_a_l_appelant(self):
        r = self.node("""
            routes["/api/notebook/connexion"] = () => ({ statut: 500, error: "boum" });
            const p = C.connecter("#/revision", 105, ouvrir).then(() => "rien", (e) => e.message);
            await pause();
            ouverte()[0].clic("continuer");
            dire(await p);
        """)
        self.assertEqual(r, "boum")

    def test_depuis_la_ligne_la_fenetre_d_envoi_et_la_page_d_un_ds(self):
        r = self.node("""
            const sansCarnet = () => vue([doc("1")], { connecte: false });
            const compter = async (geste) => { fenetres.length = 0; await geste(); await pause(); const f = ouverte()[0];
              const vu = [!!f, demandes()]; f?.clic("fermer"); await pause(); return vu; };
            const r = [];
            routes["/api/notebook/cours"] = sansCarnet;
            const z = zone(); ligneNotebook(z, COURS, { ouvrir }); await pause(40);
            r.push(await compter(() => z.clic("creer")));                                  // « Créer mon notebook »
            D.oublierTout();
            routes["/api/notebook/cours"] = () => vue([doc("1", "envoye")], { connecte: false, lien: "about:blank" });
            const z2 = zone(); ligneNotebook(z2, COURS, { ouvrir }); await pause(40);
            r.push(await compter(() => z2.clic("connecter")));                             // « Connecter »
            r.push(await compter(() => z2.clic("compte")));                                // « Changer de compte »
            D.oublierTout();
            const ds = zone(); E.boutonNotebook(ds, COURS, { ouvrir }); await pause(40);
            r.push(await compter(() => ds.clic("compte")));
            D.oublierTout();
            fenetres.length = 0;
            const f = fenetre({ ouvrir });
            await pause(40);
            f.clic("connecter"); await pause();
            r.push([ouverte().length === 1, demandes()]);
            ouverte()[0].clic("continuer"); await pause(40);
            r.push([demandes(), memoire["amphi.notebook.matiere"].split(":")[0]]);
            dire(r);
        """)
        self.assertEqual(r, [[True, 0]] * 5 + [[1, "105"]])

    def test_aucun_autre_module_ne_part_chez_google_de_son_cote(self):
        """La fenêtre ne s'oublie pas : seul connexion.js prend « connecter » dans donnees.js."""
        fautifs = []
        for parent, _, noms in os.walk(os.path.join(ROOT, "web", "js")):
            for nom in noms:
                with open(os.path.join(parent, nom), encoding="utf-8") as f:
                    importes = re.findall(r"import \{([^}]*)\} from \"[^\"]*donnees\.js\"", f.read())
                if nom != "connexion.js" and any(re.search(r"\bconnecter\b", liste) for liste in importes):
                    fautifs.append(nom)
        self.assertEqual(fautifs, [])


class FenetreDepuisRevisionTest(R.Page):
    PREAMBULE = R.Page.PREAMBULE + ESSAI

    def test_connecter_et_creer_passent_par_la_fenetre(self):
        r = self.node("""
            serveur.connecte = false;
            const p = await montrer();
            const vu = [];
            for (const [rv, plus] of [["connecter", {}], ["creer", { id: "105" }]]) {
              p.clic(rv, plus);
              await pause();
              vu.push([ouverte().length, demandes()]);
              ouverte()[0].clic("continuer");
              await pause(40);
              vu.push([demandes(), (memoire["amphi.notebook.matiere"] || "").split(":")[0]]);
            }
            dire(vu);
        """)
        self.assertEqual(r, [[1, 0], [1, ""], [1, 1], [2, "105"]])


class TextesTest(R.Court):
    def test_la_connexion_expiree_se_dit_partout(self):
        r = self.node("""
            const W = await import("./features/revision/vues.js");
            const coupee = (expire) => vue([doc("1", "envoye")], { lien: "about:blank", connecte: false, ...(expire ? { expire } : {}) });
            const tout = (expire) => ({
              ligne: V.ligneHTML(coupee(expire), 105), ds: V.dsHTML(coupee(expire), 105),
              fenetre: Object.values(V.connexionHTML(coupee(expire))).join(""),
              fin: Object.values(V.finHTML(coupee(expire), envoi({ 1: "en_attente" }, "deconnecte", { message: "Ta connexion à Google a expiré." }))).join(""),
              revision: W.connexionHTML("", expire),
              reglages: R.sectionNotebook({ connecte: false, expire }, null),
            });
            dire({ oui: tout(true), non: tout(false) });
        """)
        for endroit, html in r["oui"].items():
            html = F.net(html)
            self.assertEqual(html.count(EXPIREE), 1, f"{endroit} : {html}")
            self.assertIn(">Reconnecter</button>", html, endroit)
        self.assertIn('data-nbk="reviser"', r["oui"]["ds"], "on révise toujours avec le seul lien")
        self.assertIn("Révise avec Gemini", r["non"]["revision"])
        self.assertNotIn("Connecte Google</li>", r["oui"]["revision"])
        for endroit, html in r["non"].items():
            self.assertNotIn("Reconnecter", html, endroit)
        self.assertNotIn('data-nbk="connecter"', r["non"]["ds"], "déconnexion voulue : la page d'un DS ne change pas")

    def test_les_reglages_selon_l_identifiant(self):
        r = self.node("""
            dire([R.sectionNotebook({ connecte: false, commun: false }, null), R.sectionNotebook({ connecte: false, commun: true }, null),
                  R.sectionNotebook({ connecte: true, commun: true }, null)]);
        """)
        self.assertIn("Choisis le compte Google qui a créé le projet, les autres sont refusés.", r[0])
        for html in r[1:]:
            self.assertIn("Ton compte Google personnel, pas celui de la fac.", html)
            self.assertNotIn("créé le projet", html)
        for html in [*r[1:]]:
            for mot in ("API", "projet"):
                self.assertNotIn(mot, html)

    def test_un_mauvais_compte_se_change_la_ou_le_notebook_manque(self):
        r = self.node("""
            const W = await import("./features/revision/vues.js");
            const d = vue([doc("1", "envoye")], { lien: "about:blank" });
            dire([V.ligneHTML(d, 105, { perdu: true }), V.dsHTML(d, 105, { perdu: true }), Object.values(V.introuvableHTML()).join(""),
                  W.etatHTML({ id: 105, lien: "about:blank", acceptes: 1, occupees: 1, compte: { nouveaux: 0, modifies: 0 } },
                             { connecte: true, envoi: null, perdu: true })]);
        """)
        for html in r:
            self.assertIn(AUTRE, F.net(html))
            self.assertRegex(html, r'class="btn( ghost)?" type="button" data-(nbk|rv)="compte"[^>]*>Changer de compte')
            self.assertIn("Créer un nouveau notebook", html)

    def test_changer_de_compte_ne_fait_rien_oublier(self):
        r = self.node("""
            state.me = { notebook: { connecte: true, commun: false } };
            routes["/api/notebook/cours"] = () => vue([doc("1", "envoye")], { lien: "about:blank", panne: { code: "introuvable", message: "x" } });
            const z = zone(); ligneNotebook(z, COURS, { ouvrir }); await pause(60);
            z.clic("compte");
            await pause(40);
            dire([globalThis.parti, confirmations.length, fenetres.length, appels.filter((a) => a.includes("oublier")).length]);
        """)
        self.assertEqual(r, ["https://accounts.exemple/auth", 0, 0, 0])

    def test_ce_que_google_apprend_vaut_pour_les_reglages(self):
        r = self.node("""
            state.me = { notebook: { connecte: true, commun: true } };
            routes["/api/notebook/cours"] = () => vue([doc("1")], { connecte: false, expire: true });
            await D.relire(105);
            const expire = { ...state.me.notebook };
            routes["/api/notebook/cours"] = () => vue([doc("1")]);
            await D.relire(105);
            dire([expire, state.me.notebook]);
        """)
        self.assertEqual(r, [{"connecte": False, "commun": True, "expire": True}, {"connecte": True, "commun": True, "expire": False}])

    def test_une_reponse_gardee_en_cache_ne_fait_pas_revenir_connecte(self):
        r = self.node("""
            state.me = { notebook: { connecte: true, commun: true } };
            routes["/api/notebook/cours"] = (c) => (c.includes("id=106") ? vue([doc("1")], { connecte: false, expire: true }) : vue([doc("1")]));
            await D.lire(105);
            await D.relire(106);                    // l'expiration est découverte sur une autre matière
            await D.lire(105);                      // gardée une minute : elle date d'avant
            dire(state.me.notebook);
        """)
        self.assertEqual(r, {"connecte": False, "commun": True, "expire": True})

    def test_un_envoi_refuse_pour_expiration_propose_de_reconnecter(self):
        r = self.node("""
            state.me = { notebook: { connecte: true, commun: false } };
            routes["/api/notebook/cours"] = () => vue([doc("1")]);
            routes["/api/notebook/envoyer"] = () => ({ statut: 401, error: "Ta connexion à Google a expiré.", code: "notebook_expired" });
            const f = fenetre();
            await jusqua(() => f.pied.includes("Envoyer 1"));
            f.clic("envoyer");
            await jusqua(() => f.pied.includes("Reconnecter"));
            dire({ tout: f.corps + f.pied, me: state.me.notebook });
        """)
        self.assertEqual(F.net(r["tout"]).count(EXPIREE), 1)
        self.assertEqual((r["me"]["connecte"], r["me"]["expire"]), (False, True))


class RevisionExpireeTest(R.Page):
    def test_le_bloc_de_connexion_dit_que_c_est_expire(self):
        r = self.node("""
            state.me = { notebook: { connecte: true, commun: false } };
            const repondre = routes["/api/notebook/cours"];
            routes["/api/notebook/cours"] = (c) => ({ ...repondre(c), connecte: false, expire: true,
                                                     panne: { code: "deconnecte", message: "Ta connexion à Google a expiré." } });
            const p = await montrer();
            await pause(60);
            dire({ bloc: p.html("#rv-connexion"), ligne: p.etat(106), me: state.me.notebook, verifs: verifs() });
        """)
        self.assertIn(EXPIREE, F.net(r["bloc"]))
        self.assertIn(">Reconnecter</button>", r["bloc"])
        self.assertIn('data-rv="reviser"', r["ligne"], "le lien suffit pour réviser")
        self.assertEqual((r["me"]["expire"], r["verifs"]), (True, [106]))


# ── 4. La version pour les amis ──────────────────────────────
def charger_script():
    spec = importlib.util.spec_from_file_location("construire_amis", os.path.join(ROOT, "outils", "construire_amis.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ConstructionTest(A.Dossier):
    def setUp(self):
        super().setUp()
        self.C = charger_script()
        self.dist = os.path.join(self.tmp, "dist")
        self.fichier = fichier_client(os.path.join(self.tmp, "client_commun_fictif.json"), **COMMUN)
        self.appels, self.sorties, self.issue = [], {}, {}
        for cible, nom, valeur in ((self.C, "DIST", self.dist), (self.C, "pyinstaller_present", lambda: True),
                                   (self.C.subprocess, "run", self.faux_run)):
            p = mock.patch.object(cible, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def faux_run(self, commande, **options):
        """PyInstaller et outils/verifier_exe.py, sans rien construire."""
        self.appels.append(commande)
        etape = "construire" if "PyInstaller" in commande else "verifier"
        if etape == self.issue.get("erreur"):
            raise OSError("boum")
        if etape == "construire":
            env = options["env"]
            self.sorties.update(env=env, dist=commande[commande.index("--distpath") + 1],
                                travail=commande[commande.index("--workpath") + 1])
            with open(env["AMPHI_GOOGLE_COMMUN"], encoding="utf-8") as f:
                self.sorties["contenu"] = json.load(f)
            interne = os.path.join(self.sorties["dist"], "amphi-buddy", "_internal")
            os.makedirs(interne)
            open(os.path.join(self.sorties["dist"], "amphi-buddy", "amphi-buddy.exe"), "wb").close()
            if not self.issue.get("sans_identifiant"):
                shutil.copy(env["AMPHI_GOOGLE_COMMUN"], interne)
        return subprocess.CompletedProcess(commande, 1 if etape == self.issue.get("rate") else 0)

    def lancer(self, chemin=None, env=None, plateforme="win32"):
        env = {"AMPHI_UN_FICHIER": "1", "SystemRoot": "x"} if env is None else env
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = self.C.main(["--client", self.fichier if chemin is None else chemin], env, plateforme)
        texte = sortie.getvalue()
        for secret in (COMMUN_ID, CODE_COMMUN):
            self.assertNotIn(secret, texte)
        return code, texte

    def zips(self):
        return sorted(os.listdir(self.dist)) if os.path.isdir(self.dist) else []

    def temporaire_supprime(self):
        self.assertFalse(os.path.exists(self.sorties["env"]["AMPHI_GOOGLE_COMMUN"]))
        self.assertFalse(os.path.exists(os.path.dirname(self.sorties["dist"])))

    def refuse(self, attendu, **options):
        code, texte = self.lancer(**options)
        self.assertNotEqual(code, 0)
        self.assertIn(attendu, texte)
        self.assertEqual((self.appels, self.zips()), ([], []))

    def test_refuse_en_integration_continue(self):
        for variable in ("CI", "GITHUB_ACTIONS"):
            with self.subTest(variable=variable):
                self.refuse(variable, env={variable: ""})

    def test_refuse_hors_windows(self):
        self.refuse("Windows", plateforme="linux")

    def test_refuse_un_fichier_du_depot(self):
        for chemin in (os.path.join(ROOT, "client_commun.json"), os.path.join(ROOT, "tests", "..", "client_commun.json"),
                       os.path.join(ROOT.upper() if os.name == "nt" else ROOT, "client_commun.json")):
            with self.subTest(chemin=os.path.basename(os.path.dirname(chemin))):
                self.refuse("dans le dépôt", chemin=chemin)

    def test_refuse_un_fichier_qui_n_est_pas_de_bureau(self):
        web = fichier_client(os.path.join(self.tmp, "web.json"), cle="web", **COMMUN)
        self.refuse("Application de bureau", chemin=web)
        self.refuse("introuvable", chemin=os.path.join(self.tmp, "absent.json"))

    def test_refuse_mon_identifiant_personnel(self):
        nb.enregistrer_client(self.fichier)
        self.refuse("Personnel")

    def test_dit_comment_installer_pyinstaller(self):
        with mock.patch.object(self.C, "pyinstaller_present", lambda: False):
            self.refuse("-m pip install -r requirements-build.txt")

    def test_construit_le_zip_sans_rien_laisser(self):
        code, texte = self.lancer()
        self.assertEqual(code, 0, texte)
        self.assertEqual(self.sorties["contenu"], COMMUN, "les deux valeurs utiles, rien d'autre")
        env = self.sorties["env"]
        self.assertEqual(os.path.basename(env["AMPHI_GOOGLE_COMMUN"]), "google_commun.json")
        self.assertNotIn("AMPHI_UN_FICHIER", env)
        for chemin in (env["AMPHI_GOOGLE_COMMUN"], self.sorties["dist"], self.sorties["travail"]):
            self.assertFalse(os.path.realpath(chemin).startswith(os.path.realpath(ROOT) + os.sep))
        verification = self.appels[1]
        self.assertTrue(verification[1].endswith("verifier_exe.py"))
        self.assertTrue(verification[2].startswith(self.sorties["dist"]))
        self.assertEqual(verification[3:], ["--version", __version__])
        nom = f"Amphi-Buddy-{__version__}-essai-windows.zip"
        self.assertEqual(self.zips(), [nom])
        with zipfile.ZipFile(os.path.join(self.dist, nom)) as z:
            self.assertIn("amphi-buddy/_internal/google_commun.json", z.namelist())
        self.assertEqual(texte.strip().splitlines()[-2:],
                         [os.path.join(self.dist, nom), "Ne le publie pas sur GitHub : donne-le directement."])
        self.temporaire_supprime()

    def test_apres_une_erreur_rien_ne_reste(self):
        for issue in ({"rate": "construire"}, {"rate": "verifier"}, {"erreur": "construire"}, {"erreur": "verifier"},
                      {"sans_identifiant": True}):
            with self.subTest(**issue):
                self.issue, self.appels, self.sorties = issue, [], {}
                code, _ = self.lancer()
                self.assertNotEqual(code, 0)
                self.assertEqual(self.zips(), [])
                if self.sorties:
                    self.temporaire_supprime()


class SpecTest(unittest.TestCase):
    def datas(self, variable=None):
        """Exécute amphi-buddy.spec avec un faux PyInstaller et rend les fichiers qu'il embarquerait."""
        recu = {}

        def analyser(*_a, **options):
            recu.update(options)
            return types.SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

        def module(nom, **contenu):
            m = types.ModuleType(nom)
            m.__dict__.update(contenu)
            return m

        rien = lambda *a, **k: None  # noqa: E731
        info = ("FixedFileInfo", "StringFileInfo", "StringStruct", "StringTable", "VarFileInfo", "VarStruct", "VSVersionInfo")
        faux = {n: module(n) for n in ("PyInstaller", "PyInstaller.utils", "PyInstaller.utils.win32")}
        faux["PyInstaller.utils.hooks"] = module("PyInstaller.utils.hooks", collect_data_files=lambda _n: [])
        faux["PyInstaller.utils.win32.versioninfo"] = module("versioninfo", **{n: rien for n in info})
        with open(os.path.join(ROOT, "amphi-buddy.spec"), encoding="utf-8") as f:
            code = compile(f.read(), "amphi-buddy.spec", "exec")
        with mock.patch.dict(sys.modules, faux), mock.patch.dict(os.environ), mock.patch.object(sys, "path", list(sys.path)):
            os.environ.pop("AMPHI_GOOGLE_COMMUN", None)
            if variable:
                os.environ["AMPHI_GOOGLE_COMMUN"] = variable
            exec(code, {"SPECPATH": ROOT, "Analysis": analyser, "PYZ": rien, "EXE": rien, "COLLECT": rien, "BUNDLE": rien})
        return recu["datas"]

    def test_sans_la_variable_la_construction_ne_change_pas(self):
        self.assertEqual(self.datas(), [("web", "web"), ("sources/profils", "sources/profils"), ("assets", "assets"), ("LICENSE", "."),
                                        ("LICENCES-TIERCES.txt", ".")])

    def test_avec_elle_l_identifiant_en_plus(self):
        chemin = os.path.join(tempfile.gettempdir(), "x", "google_commun.json")
        self.assertEqual(self.datas(chemin), [*self.datas(), (chemin, ".")])

    def test_les_licences_partent_avec_l_application(self):
        datas = self.datas()
        self.assertIn(("LICENSE", "."), datas)
        self.assertIn(("LICENCES-TIERCES.txt", "."), datas)
        self.assertIn(("web", "web"), datas)                        # la police et sa licence OFL sont dedans
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "web", "fonts", "OFL.txt")))
        with open(os.path.join(ROOT, "LICENSE"), encoding="utf-8") as f:
            texte = f.read()
        self.assertTrue(texte.startswith("MIT License\n\nCopyright (c) 2026 kaysba\n"))
        self.assertNotIn("@", texte)

    def test_chaque_composant_de_l_exe_a_sa_licence(self):
        with open(os.path.join(ROOT, "LICENCES-TIERCES.txt"), encoding="utf-8") as f:
            texte = f.read()
        for attendu in ("PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2", "HACL*", "OpenSSL", "Apache License", "libffi", "zlib",
                        "expat", "libmpdec", "bzip2", "liblzma", "Zstandard", "Microsoft Distributable Code",
                        "PyInstaller", "Bootloader Exception", "certifi", "https://github.com/certifi/python-certifi",
                        "Mozilla Public License Version 2.0"):
            self.assertIn(attendu, texte)


# ── 1. Rien de secret dans le dépôt ──────────────────────────
MOTIFS = (rb"\d{6,}-[A-Za-z0-9_]{8,}\.apps\.googleusercontent\.com", rb"GOCSPX-[A-Za-z0-9_-]{10,}",
          rb"\"client_secret\"\s*:\s*\"[A-Za-z0-9_-]{16,}\"")
FACTICE = rb"faux|fictif"


def suspects(racine):
    """Les fichiers suivis par Git, ou sur le point de l'être, qui contiennent un identifiant ou un code Google.
    Seuls leurs noms sont rendus : une valeur ne doit pas finir dans le journal des tests."""
    noms = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=racine,
                          capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    trouves = []
    for nom in filter(None, noms):
        try:
            with open(os.path.join(racine, nom), "rb") as f:
                contenu = f.read()
        except OSError:
            continue
        if any(not re.search(FACTICE, m) for motif in MOTIFS for m in re.findall(motif, contenu)):
            trouves.append(nom)
    return trouves


@unittest.skipUnless(shutil.which("git"), "git absent")
class DepotTest(unittest.TestCase):
    def test_aucun_identifiant_ni_code_google_dans_le_depot(self):
        if not os.path.exists(os.path.join(ROOT, ".git")):
            self.skipTest("pas un dépôt git")
        self.assertEqual(suspects(ROOT), [])

    def test_le_controle_voit_les_vraies_formes(self):
        with tempfile.TemporaryDirectory() as depot:
            subprocess.run(["git", "init", "-q"], cwd=depot, check=True)
            valeurs = {"ident.txt": "123456789012" + "-abcdefgh12345678.apps.googleusercontent.com",
                       "code.txt": "GOCSPX" + "-abcdefghij0123456789",
                       "ancien.json": json.dumps({"client_secret": "abcdefgh" * 3}),
                       "factice.txt": COMMUN_ID + " " + CODE_COMMUN}
            for nom, contenu in valeurs.items():
                with open(os.path.join(depot, nom), "w", encoding="utf-8") as f:
                    f.write(contenu)
            self.assertEqual(sorted(suspects(depot)), ["ancien.json", "code.txt", "ident.txt"])

    def test_les_identifiants_communs_sont_ignores(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
            lignes = f.read().split()
        self.assertIn("google_commun.json", lignes)
        self.assertIn("client_commun*.json", lignes)


if __name__ == "__main__":
    unittest.main()
