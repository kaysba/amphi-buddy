"""Gemini Notebook : identifiant du projet, connexion OAuth, requêtes à l'API, routes et page. Contre un faux Google local."""
import hashlib
import http.client
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
import urllib.parse
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import common, journal, notebook_api as nb  # noqa: E402
from sources.common import ServiceIndisponible, SourceError, load_secret  # noqa: E402
from tests import VISES, GoogleInterdit  # noqa: E402
from tests.faux_google import (CLIENT_ID, CODE_CLIENT, DROIT, TEXTE_DE_GOOGLE, FauxGoogle, erreur,  # noqa: E402
                               fichier_client)
from tests.test_page_ds import NodeTest  # noqa: E402
from tests.test_settings import load_dashboard  # noqa: E402


class GardeFouTest(unittest.TestCase):
    def test_toute_connexion_a_google_est_arretee(self):
        avant = len(VISES)
        for adresse in ("https://notebook.googleapis.com/v1/notebooks", "https://accounts.google.com/", "http://google.com/"):
            with self.subTest(adresse=adresse):
                with self.assertRaises(GoogleInterdit):
                    urllib.request.urlopen(adresse, timeout=5)
        del VISES[avant:]                    # voulu : ne doit pas faire échouer ce test

    def test_le_test_echoue_meme_si_l_erreur_est_avalee(self):
        class Discret(unittest.TestCase):
            def runTest(self):
                def viser():                 # comme un fil du serveur : rien ne remonte jusqu'au test
                    try:
                        socket.getaddrinfo("oauth2.googleapis.com", 443)
                    except BaseException:  # noqa: BLE001
                        pass
                fil = threading.Thread(target=viser)
                fil.start()
                fil.join(5)
        avant, issue = len(VISES), unittest.TestResult()
        Discret().run(issue)
        del VISES[avant:]
        self.assertEqual(len(issue.failures), 1)
        self.assertIn("oauth2.googleapis.com", issue.failures[0][1])


# ── 1. Identifiants du projet ────────────────────────────────
class Dossier(unittest.TestCase):
    """Dossier de données temporaire."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="amphi-nb-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.donnees = os.path.join(self.tmp, "donnees")
        p = mock.patch.object(common, "CACHE_DIR", self.donnees)
        p.start()
        self.addCleanup(p.stop)

    def telecharge(self, **options):
        return fichier_client(os.path.join(self.tmp, "client_secret_fictif.json"), **options)


class ClientTest(Dossier):
    def test_enregistre_seulement_les_deux_valeurs(self):
        nb.enregistrer_client(self.telecharge())
        self.assertEqual(load_secret("google_client.json"), {"client_id": CLIENT_ID, "client_secret": CODE_CLIENT})

    def test_refus_clairs_sans_rien_enregistrer_ni_afficher_de_valeur(self):
        illisible = os.path.join(self.tmp, "pas_du_json.json")
        with open(illisible, "w", encoding="utf-8") as f:
            f.write(CODE_CLIENT)
        cas = {
            "Application de bureau": [lambda: self.telecharge(cle="web"), lambda: self.telecharge(cle="autre"),
                                      lambda: self.telecharge(client_id="123.exemple.fr"),
                                      lambda: self.telecharge(client_secret="")],
            "JSON": [lambda: illisible],
            "introuvable": [lambda: os.path.join(self.tmp, "absent.json")],
            "--client-google": [lambda: ""],
        }
        for attendu, fabriques in cas.items():
            for fabrique in fabriques:
                with self.subTest(attendu=attendu):
                    with self.assertRaises(SourceError) as ctx:
                        nb.enregistrer_client(fabrique())
                    self.assertIn(attendu, str(ctx.exception))
                    self.assertNotIn(CODE_CLIENT, str(ctx.exception))
                    self.assertNotIn(CLIENT_ID, str(ctx.exception))
                    self.assertIsNone(load_secret("google_client.json"))


class CommandeTest(Dossier):
    def lancer(self, *arguments):
        env = {**os.environ, "AMPHI_BUDDY_DATA": self.donnees, "PYTHONIOENCODING": "utf-8"}
        return subprocess.run([sys.executable, "dashboard.py", "--no-browser", *arguments], cwd=ROOT, env=env,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60)

    def journal(self):
        with open(os.path.join(self.donnees, journal.FICHIER), encoding="utf-8") as f:
            return f.read()

    def test_bon_fichier(self):
        r = self.lancer("--client-google", self.telecharge())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("supprimer", r.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.donnees, "google_client.json")))
        for texte in (r.stdout, r.stderr, self.journal()):
            self.assertNotIn(CODE_CLIENT, texte)
            self.assertNotIn(CLIENT_ID, texte)

    def test_cle_web_et_fichier_invalide(self):
        for fabrique in (lambda: self.telecharge(cle="web"), lambda: os.path.join(self.tmp, "absent.json")):
            r = self.lancer("--client-google", fabrique())
            self.assertEqual(r.returncode, 1)
            self.assertNotIn("Traceback", r.stderr)
            self.assertIn("client_secret", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(self.donnees, "google_client.json")))

    def test_refuse_en_demo(self):
        r = self.lancer("--demo", "--client-google", self.telecharge())
        self.assertEqual(r.returncode, 1)
        self.assertIn("démo", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.donnees, "google_client.json")))


class GitignoreTest(unittest.TestCase):
    def test_les_identifiants_n_entrent_pas_dans_le_depot(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
            lignes = f.read().split()
        self.assertIn("client_secret*.json", lignes)
        self.assertIn("google_client.json", lignes)


# ── 2. Connexion ─────────────────────────────────────────────
class AvecGoogle(Dossier):
    def setUp(self):
        super().setUp()
        self.faux = FauxGoogle()
        self.addCleanup(self.faux.fermer)
        for nom, valeur in (("API", self.faux.url), ("AUTORISATION", self.faux.url + "/auth"),
                            ("JETON", self.faux.url + "/token"), ("REVOCATION", self.faux.url + "/revoke")):
            p = mock.patch.object(nb, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        nb.enregistrer_client(self.telecharge())
        self.g = nb.Google()
        self.addCleanup(self._jamais_la_liste_des_notebooks)

    def _jamais_la_liste_des_notebooks(self):
        self.assertEqual([r for r in self.faux.requetes if r["methode"] == "GET" and r["chemin"] == "/v1/notebooks"], [])

    def connecter(self):
        self.g.finir(self.faux.autoriser(self.g.auth_url(8765)))
        self.faux.requetes.clear()

    def jetons(self):
        return load_secret("google_token.json")

    def expirer(self):
        common.save_secret("google_token.json", {**self.jetons(), "expires_at": 0})


class ConnexionTest(AvecGoogle):
    def test_disponible_et_connecte(self):
        self.assertTrue(self.g.disponible())
        self.assertFalse(self.g.connecte())
        self.connecter()
        self.assertTrue(self.g.connecte())
        common.delete_secret("google_client.json")
        self.assertFalse(self.g.disponible())

    def test_adresse_de_connexion(self):
        url = self.g.auth_url(8765)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.assertTrue(url.startswith(self.faux.url + "/auth?"))
        self.assertEqual(q["client_id"], CLIENT_ID)
        self.assertEqual(q["redirect_uri"], "http://localhost:8765/")
        self.assertEqual((q["response_type"], q["scope"], q["prompt"], q["code_challenge_method"]),
                         ("code", DROIT, "select_account consent", "S256"))
        self.assertTrue(q["state"].startswith("nb."))
        self.assertGreater(len(q["state"]), 20)
        self.assertNotIn("client_secret", q)

    def test_le_code_est_echange_avec_sa_preuve(self):
        self.g.finir(self.faux.autoriser(self.g.auth_url(8765)))       # le faux serveur vérifie le PKCE
        t = self.jetons()
        self.assertTrue(t["access_token"] in self.faux.acces and t["refresh_token"] in self.faux.renouvellements)
        self.assertAlmostEqual(t["expires_at"], time.time() + 3600 - 120, delta=30)

    def refuse(self, adresse, refus):
        with self.assertRaises(nb.RefusGoogle) as ctx:
            self.g.finir(adresse)
        self.assertEqual(ctx.exception.refus, refus)
        self.assertEqual(str(ctx.exception), nb.REFUS[refus])

    def test_state_faux(self):
        adresse = self.faux.autoriser(self.g.auth_url(8765), state="nb.invente")
        self.refuse(adresse, "expire")
        self.assertEqual(self.faux.requetes, [])
        self.assertIsNone(self.jetons())

    def test_state_reutilise(self):
        url = self.g.auth_url(8765)
        adresse = self.faux.autoriser(url)
        self.g.finir(adresse)
        self.refuse(adresse, "expire")
        self.assertEqual(len(self.faux.vers("/token")), 1)

    def test_cinq_demandes_au_plus(self):
        urls = [self.g.auth_url(8765) for _ in range(6)]
        self.refuse(self.faux.autoriser(urls[0]), "expire")
        self.g.finir(self.faux.autoriser(urls[1]))
        self.assertTrue(self.g.connecte())

    def test_refus_de_la_personne(self):
        adresse = self.faux.autoriser(self.g.auth_url(8765), code=None, error="access_denied")
        self.refuse(adresse, "annule")
        self.assertEqual(self.faux.requetes, [])
        self.assertIsNone(self.jetons())

    def test_droit_manquant(self):
        self.faux.scope = "https://www.googleapis.com/auth/userinfo.email"
        self.refuse(self.faux.autoriser(self.g.auth_url(8765)), "droit")
        self.assertIsNone(self.jetons())

    def test_echange_refuse_sans_toucher_au_jeton_existant(self):
        self.connecter()
        avant = self.jetons()
        self.faux.imposer("/token", 400, {"error": "invalid_grant"})
        self.refuse(self.faux.autoriser(self.g.auth_url(8765)), "echec")
        self.assertEqual(self.jetons(), avant)

    def test_google_en_panne_pendant_l_echange(self):
        adresse = self.faux.autoriser(self.g.auth_url(8765))
        self.faux.imposer("/token", 503)
        with self.assertRaises(ServiceIndisponible):
            self.g.finir(adresse)
        self.assertIsNone(self.jetons())

    def test_sans_identifiants_rien_n_est_contacte(self):
        common.delete_secret("google_client.json")
        with self.assertRaises(SourceError):
            self.g.auth_url(8765)
        with self.assertRaises(nb.NonConnecte):
            self.g.sources("notebooks/nb-1")
        self.assertEqual(self.faux.requetes, [])


class JetonsTest(AvecGoogle):
    def test_renouvelle_deux_minutes_avant_la_fin(self):
        self.faux.expires_in = 119
        self.connecter()
        ancien = self.jetons()
        self.faux.expires_in = 3600
        self.g.sources("notebooks/nb-1")
        demande = dict(urllib.parse.parse_qsl(self.faux.vers("/token")[0]["corps"].decode()))
        self.assertEqual((demande["grant_type"], demande["refresh_token"]), ("refresh_token", ancien["refresh_token"]))
        nouveau = self.jetons()
        self.assertNotEqual(nouveau["access_token"], ancien["access_token"])
        self.assertEqual(nouveau["refresh_token"], ancien["refresh_token"], "Google ne le renvoie pas : on le garde")
        self.faux.requetes.clear()
        self.g.sources("notebooks/nb-1")
        self.assertEqual(self.faux.vers("/token"), [])

    def test_invalid_grant_efface_les_jetons(self):
        self.connecter()
        self.expirer()
        self.faux.renouvellements.clear()
        with self.assertRaises(nb.NonConnecte):
            self.g.sources("notebooks/nb-1")
        self.assertEqual(self.jetons(), {"client_id": CLIENT_ID, "expire": True})     # plus aucun jeton, juste pourquoi

    def test_une_panne_garde_le_jeton(self):
        self.connecter()
        self.expirer()
        avant = self.jetons()
        for statut in (503, "coupure"):
            with self.subTest(statut=statut):
                self.faux.imposer("/token", statut)
                with self.assertRaises(ServiceIndisponible):
                    self.g.sources("notebooks/nb-1")
                self.assertEqual(self.jetons(), avant)

    def pendant_un_renouvellement(self, action):
        self.connecter()
        self.expirer()
        arrivee, libere = self.faux.retenir("/token")
        issue = []

        def appeler():
            try:
                issue.append(self.g.sources("notebooks/nb-1"))
            except SourceError as e:
                issue.append(e)
        fil = threading.Thread(target=appeler)
        fil.start()
        self.assertTrue(arrivee.wait(5))
        action()
        libere.set()
        fil.join(10)
        self.assertIsInstance(issue[0], nb.NonConnecte)
        self.assertIsNone(self.jetons())

    def test_deconnexion_pendant_un_renouvellement(self):
        self.pendant_un_renouvellement(self.g.deconnecter)

    def test_fermeture_de_session_pendant_un_renouvellement(self):
        def fermer():
            self.g.oublier_demandes()
            common.delete_secret("google_token.json")
        self.pendant_un_renouvellement(fermer)

    def test_deconnexion_pendant_l_echange_du_code(self):
        adresse = self.faux.autoriser(self.g.auth_url(8765))
        arrivee, libere = self.faux.retenir("/token")
        issue = []

        def finir():
            try:
                self.g.finir(adresse)
            except SourceError as e:
                issue.append(e)
        fil = threading.Thread(target=finir)
        fil.start()
        self.assertTrue(arrivee.wait(5))
        self.g.deconnecter()
        libere.set()
        fil.join(10)
        self.assertEqual([getattr(e, "refus", None) for e in issue], ["expire"])
        self.assertIsNone(self.jetons())

    def test_deconnecter_revoque_le_jeton_long_puis_efface(self):
        self.connecter()
        long_ = self.jetons()["refresh_token"]
        self.assertTrue(self.g.deconnecter())
        self.assertEqual(dict(urllib.parse.parse_qsl(self.faux.vers("/revoke")[0]["corps"].decode())), {"token": long_})
        self.assertEqual(len(self.faux.vers("/revoke")), 1)
        self.assertIsNone(self.jetons())

    def test_revocation_ratee(self):
        for statut in (400, "coupure"):
            with self.subTest(statut=statut):
                self.connecter()
                self.faux.imposer("/revoke", statut)
                self.faux.imposer("/revoke", statut)
                self.assertFalse(self.g.deconnecter())
                self.assertEqual(len(self.faux.vers("/revoke")), 2, "le jeton court est essayé aussi")
                self.assertIsNone(self.jetons())

    def test_deconnecter_sans_jeton(self):
        self.assertTrue(self.g.deconnecter())
        self.assertEqual(self.faux.requetes, [])


# ── 3. Requêtes ──────────────────────────────────────────────
def document(taille=1000):
    return io.BytesIO(bytes(range(256)) * (taille // 256) + b"x" * (taille % 256))


class RequetesTest(AvecGoogle):
    def setUp(self):
        super().setUp()
        self.connecter()

    def envoyer(self, fichier, taille=None, titre="Chapitre 1 – Été.pdf"):
        taille = len(fichier.getvalue()) if taille is None else taille
        return self.g.envoyer("notebooks/nb-1", titre, "application/pdf", fichier, taille)

    def parties(self, requete):
        limite = requete["entetes"]["Content-Type"].split("boundary=")[1].encode()
        _, meta, contenu, fin = requete["corps"].split(b"--" + limite)
        self.assertEqual(fin.strip(), b"--")
        return json.loads(meta.split(b"\r\n\r\n", 1)[1]), contenu.split(b"\r\n\r\n", 1)

    def test_creer(self):
        self.assertEqual(self.g.creer("R3.08 Probabilités"), "notebooks/nb-1")
        r = self.faux.vers("/v1/notebooks", "POST")[0]
        self.assertEqual(json.loads(r["corps"]), {"displayName": "R3.08 Probabilités"})

    def test_creer_sans_identifiant_en_reponse(self):
        self.faux.imposer("/v1/notebooks", 200, {"displayName": "x"})
        with self.assertRaises(ServiceIndisponible):
            self.g.creer("x")

    def test_envoyer(self):
        octets = document(3000).getvalue()
        source = self.envoyer(io.BytesIO(octets))
        self.assertEqual((source["name"], source["state"]), ("notebooks/nb-1/sources/s1", "PROCESSING"))
        self.assertEqual(self.faux.noms(), ["Chapitre 1 – Été.pdf"])
        r = self.faux.requetes[0]
        self.assertEqual((r["methode"], r["chemin"], r["params"]),
                         ("POST", "/upload/v1/notebooks/nb-1/sources:upload", {"uploadType": "multipart"}))
        self.assertTrue(r["entetes"]["Content-Type"].startswith("multipart/related; boundary="))
        self.assertEqual(int(r["entetes"]["Content-Length"]), r["taille"])
        meta, (entetes, contenu) = self.parties(r)
        self.assertEqual(meta, {"source": {"displayName": "Chapitre 1 – Été.pdf"}})
        self.assertIn(b"Content-Type: application/pdf", entetes)
        self.assertEqual(contenu, octets + b"\r\n")

    def test_sources_suit_les_pages(self):
        self.faux.carnets["nb-1"] = [{"name": f"notebooks/nb-1/sources/s{i}"} for i in range(250)]
        self.assertEqual(self.g.sources("notebooks/nb-1"), self.faux.carnets["nb-1"])
        self.assertEqual([r["params"].get("pageSize") for r in self.faux.requetes], ["100"] * 3)

    def test_identifiant_de_notebook_invalide_refuse_sans_rien_envoyer(self):
        for mauvais in ("notebooks", "notebooks/", "notebooks/a/../..", "notebooks/a?x=1", "", None):
            with self.subTest(notebook=mauvais):
                with self.assertRaises(SourceError):
                    self.g.sources(mauvais)
                with self.assertRaises(SourceError):
                    self.g.envoyer(mauvais, "a.pdf", "application/pdf", document(), 1000)
        self.assertEqual(self.faux.requetes, [])

    def test_401_un_renouvellement_puis_le_fichier_repart_en_entier(self):
        octets = document(5000).getvalue()
        self.faux.acces.clear()
        self.envoyer(io.BytesIO(octets))
        envois = self.faux.vers("/upload/")
        self.assertEqual(len(envois), 2)
        self.assertEqual(len(self.faux.vers("/token")), 1)
        for r in envois:
            self.assertEqual(self.parties(r)[1][1], octets + b"\r\n")

    def test_401_deux_fois(self):
        self.faux.imposer("/upload/", 401)
        self.faux.imposer("/upload/", 401)
        with self.assertRaises(nb.NonConnecte):
            self.envoyer(document())
        self.assertEqual((len(self.faux.vers("/upload/")), len(self.faux.vers("/token"))), (2, 1))

    def test_aucune_redirection_suivie(self):
        for statut in (301, 302, 307):
            with self.subTest(statut=statut):
                self.faux.requetes.clear()
                self.faux.imposer("/v1/", statut, {}, {"Location": self.faux.url + "/piege"})
                with self.assertRaises(SourceError):
                    self.g.sources("notebooks/nb-1")
                self.assertEqual(self.faux.vers("/piege"), [])
                self.faux.imposer("/token", statut, {}, {"Location": self.faux.url + "/piege"})
                self.expirer()
                with self.assertRaises(SourceError):
                    self.g.sources("notebooks/nb-1")
                self.assertEqual(self.faux.vers("/piege"), [])
                common.save_secret("google_token.json", {**self.jetons(), "expires_at": time.time() + 3000})

    def leve(self, statut, corps=None, appel=None):
        self.faux.imposer("/", statut, corps)
        with self.assertRaises(SourceError) as ctx:
            (appel or (lambda: self.g.sources("notebooks/nb-1")))()
        self.assertNotIn(TEXTE_DE_GOOGLE, str(ctx.exception))
        return ctx.exception

    def test_403_selon_la_raison(self):
        cas = {"SERVICE_DISABLED": "Active l'API Gemini Notebook dans ton projet Google Cloud",
               "WORKSPACE_ACCOUNT_NOT_SUPPORTED": "Il faut un compte Google personnel"}
        for raison, attendu in cas.items():
            with self.subTest(raison=raison):
                e = self.leve(403, erreur(403, raison))
                self.assertIn(attendu, str(e))
                self.assertNotIsInstance(e, (nb.Introuvable, nb.NonConnecte))
        self.assertIsInstance(self.leve(403, erreur(403, "ACCESS_TOKEN_SCOPE_INSUFFICIENT")), nb.NonConnecte)
        self.assertIsInstance(self.leve(403, erreur(403)), nb.Introuvable)
        self.assertIsInstance(self.leve(404), nb.Introuvable)

    def test_a_la_creation_rien_n_est_introuvable(self):
        e = self.leve(404, appel=lambda: self.g.creer("x"))
        self.assertNotIsInstance(e, nb.Introuvable)
        self.assertEqual(str(e), "Ouvre une fois Gemini Notebook, puis réessaie.")
        e = self.leve(403, erreur(403), appel=lambda: self.g.creer("x"))
        self.assertNotIsInstance(e, nb.Introuvable)
        self.assertIn("403", str(e))

    def test_429(self):
        e = self.leve(429, erreur(429, retry="1.5s"))
        self.assertIsInstance(e, nb.LimiteAtteinte)
        self.assertEqual(e.delai, 1.5)
        self.assertIsNone(self.leve(429, erreur(429)).delai)
        self.assertIsNone(self.leve(429, b"trop").delai)

    def test_pannes(self):
        for statut in (500, 502, 503, "coupure"):
            with self.subTest(statut=statut):
                self.assertIsInstance(self.leve(statut), ServiceIndisponible)
        self.assertIsInstance(self.leve(200, b"<html>"), ServiceIndisponible)
        with mock.patch.object(nb, "DELAI", 0.2):
            self.assertIsInstance(self.leve("attente", 1), ServiceIndisponible)
        self.assertEqual(len(self.faux.vers("/v1/")), 6, "aucun nouvel essai après une panne")

    def test_autre_refus_le_statut_seul(self):
        e = self.leve(400)
        self.assertEqual(str(e), "Gemini Notebook a refusé la demande (erreur 400).")

    def test_gros_fichier_sans_le_charger_en_memoire(self):
        taille = 30 * 1024 * 1024

        class Gros:
            def __init__(self):
                self.lu, self.plus_grand = 0, 0

            def tell(self):
                return self.lu

            def seek(self, position):
                self.lu = position

            def read(self, n=-1):
                assert 0 < n <= 65536, f"lecture de {n} octets"
                n = min(n, taille - self.lu)
                self.lu += n
                self.plus_grand = max(self.plus_grand, n)
                return b"a" * n

        fichier = Gros()
        tracemalloc.start()
        try:
            self.envoyer(fichier, taille)
            pic = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(pic, 8 * 1024 * 1024)
        r = self.faux.requetes[0]
        self.assertGreater(r["taille"], taille)
        self.assertEqual(r["taille"], int(r["entetes"]["Content-Length"]))

    def test_fichier_plus_court_qu_annonce(self):
        with self.assertRaisesRegex(SourceError, "changé"):
            self.envoyer(document(100), 5000)

    def test_fichier_plus_long_qu_annonce(self):
        octets = document(1000).getvalue()
        self.envoyer(io.BytesIO(octets), 600)
        self.assertEqual(self.parties(self.faux.requetes[0])[1][1], octets[:600] + b"\r\n")


# ── 4. Journal ───────────────────────────────────────────────
class JournalTest(unittest.TestCase):
    def test_masquer_les_secrets_de_google(self):
        acces, long_, code = "ya29" + ".a0Secret-jeton_1", "1//" + "0gSecretRenouvellement-abc_123", "GOCSPX" + "-SecretCode_9"
        for texte in (f"code_verifier=SecretPreuve123&x=1", f"jeton {acces} reçu", f"refresh {long_}", f"secret {code}.",
                      f"client_secret={code}"):
            with self.subTest(texte=texte[:14]):
                self.assertNotIn("Secret", journal.masquer(texte))
        for innocent in ("https://exemple.fr//cours//1//page", "version 1//2", "GET /api/notebook/retour HTTP/1.1"):
            self.assertEqual(journal.masquer(innocent), innocent)


# ── 5. Serveur ───────────────────────────────────────────────
class ServeurTest(AvecGoogle):
    """Le vrai serveur, hors démo, avec une session ouverte et le faux Google."""

    def setUp(self):
        super().setUp()
        self.d = load_dashboard()
        self.srv = self.d.Serveur(("127.0.0.1", 0), self.d.Handler)
        self.port = self.srv.server_address[1]
        fil = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()
        self.addCleanup(lambda: (self.srv.shutdown(), fil.join(5), self.srv.server_close()))
        for cible, nom, valeur in ((self.d, "DEMO", False), (self.d, "google", self.g), (self.d, "PORT_ACTUEL", [self.port])):
            p = mock.patch.object(cible, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(self.d.SESSION, {"ok": True, "login": "eleve"})
        p.start()
        self.addCleanup(p.stop)

    def requete(self, methode, chemin, origine=True):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        entetes = {"Content-Type": "application/json"}
        if origine and methode == "POST":
            entetes["Origin"] = f"http://localhost:{self.port}"
        c.request(methode, chemin, body=b"{}" if methode == "POST" else None, headers=entetes)
        r = c.getresponse()
        texte = r.read().decode("utf-8", "replace")
        c.close()
        return r.status, (json.loads(texte) if texte.startswith("{") else texte), r.headers.get("Location")

    def me(self):
        return self.requete("GET", "/api/me")[1]

    def connexion(self):
        statut, corps, _ = self.requete("POST", "/api/notebook/connexion")
        self.assertEqual(statut, 200, corps)
        return corps["url"]

    def test_parcours(self):
        self.assertEqual(self.me()["notebook"], {"connecte": False, "commun": False})
        retour = self.faux.autoriser(self.connexion())
        statut, _, ou = self.requete("GET", retour)
        self.assertEqual((statut, ou), (303, "/?notebook=ok#/reglages"))
        self.assertEqual(self.me()["notebook"], {"connecte": True, "commun": False})
        self.assertEqual(self.requete("POST", "/api/notebook/deconnexion")[:2], (200, {"ok": True, "revoque": True}))
        self.assertEqual(self.me()["notebook"], {"connecte": False, "commun": False})

    def test_revocation_ratee_dite_a_la_page(self):
        self.connecter()
        self.faux.imposer("/revoke", 503)
        self.faux.imposer("/revoke", 503)
        self.assertEqual(self.requete("POST", "/api/notebook/deconnexion")[1], {"ok": True, "revoque": False})

    def test_refus_et_textes_fixes(self):
        retour = self.faux.autoriser(self.connexion(), code=None, error="access_denied")
        self.assertEqual(self.requete("GET", retour)[2], "/?notebook=annule#/reglages")
        self.assertEqual(self.requete("GET", "/api/notebook/retour?code=annule")[1], {"message": nb.REFUS["annule"]})
        self.assertEqual(self.requete("GET", "/api/notebook/retour?code=<script>")[1], {"message": nb.REFUS["echec"]})
        self.assertEqual(self.requete("GET", "/?state=nb.faux&code=x")[2], "/?notebook=expire#/reglages")

    def test_session_expiree(self):
        retour = self.faux.autoriser(self.connexion())
        self.d.SESSION["ok"] = False
        self.assertEqual(self.requete("GET", retour)[2], "/?notebook=session#/reglages")
        self.assertEqual(self.faux.requetes, [])
        self.assertNotIn("notebook", self.me())
        self.assertEqual(self.requete("POST", "/api/notebook/connexion")[0], 401)

    def test_panne_au_retour(self):
        retour = self.faux.autoriser(self.connexion())
        self.faux.imposer("/token", 503)
        self.assertEqual(self.requete("GET", retour)[2], "/?notebook=echec#/reglages")

    def test_retour_outlook_inchange(self):
        with mock.patch.object(self.d.outlook, "finish_auth") as fin, mock.patch.object(self.d.cache, "clear"):
            self.assertEqual(self.requete("GET", "/?state=abcDEF-_1&code=x")[2], "/?outlook=ok#/mails")
        fin.assert_called_once_with("/?state=abcDEF-_1&code=x")
        self.assertEqual(self.faux.requetes, [])

    def test_post_reserves_a_la_page(self):
        for chemin in ("/api/notebook/connexion", "/api/notebook/deconnexion"):
            self.assertEqual(self.requete("POST", chemin, origine=False)[0], 403)

    def test_rien_sans_identifiants(self):
        common.delete_secret("google_client.json")
        self.assertNotIn("notebook", self.me())
        for chemin in ("/api/notebook/connexion", "/api/notebook/deconnexion"):
            self.assertEqual(self.requete("POST", chemin)[0], 404)
        self.assertEqual(self.requete("GET", "/?state=nb.faux&code=x")[2], "/?notebook=echec#/reglages")
        self.assertEqual(self.faux.requetes, [])

    def test_rien_en_demo_meme_avec_identifiants(self):
        self.connecter()
        with mock.patch.object(self.d, "DEMO", True):
            self.assertNotIn("notebook", self.me())
            for chemin in ("/api/notebook/connexion", "/api/notebook/deconnexion"):
                self.assertEqual(self.requete("POST", chemin)[0], 404)
            self.assertEqual(self.requete("GET", "/?state=nb.faux&code=x")[2], "/?notebook=echec#/reglages")
        self.assertEqual(self.faux.requetes, [])

    def test_non_connecte(self):
        def route(_q, _force):
            raise nb.NonConnecte()
        with mock.patch.dict(self.d.ROUTES, {"/api/essai": route}):
            statut, corps, _ = self.requete("GET", "/api/essai")
        self.assertEqual((statut, corps["code"]), (401, "notebook_not_connected"))

    def test_la_deconnexion_d_amphi_buddy_oublie_tout_ce_qui_est_en_cours(self):
        self.connecter()
        retour = self.faux.autoriser(self.connexion())
        with mock.patch.object(self.g, "oublier_demandes", wraps=self.g.oublier_demandes) as oublier:
            self.d.api_logout()
        oublier.assert_called_once_with()
        self.assertIsNone(self.jetons())
        with self.assertRaises(nb.RefusGoogle):
            self.g.finir(retour)

    def test_tout_effacer_garde_l_identifiant_du_projet(self):
        self.connecter()
        self.d._effacer_donnees(self.donnees)
        self.assertIsNone(self.jetons())
        self.assertIsNotNone(load_secret("google_client.json"))

    def test_sans_se_souvenir_de_moi_le_jeton_part(self):
        self.connecter()
        self.d.forget_unless_remembered()
        self.assertIsNone(self.jetons())
        self.assertIsNotNone(load_secret("google_client.json"))


# ── 6. Page ──────────────────────────────────────────────────
class PageTest(NodeTest):
    PREAMBULE = """
        const memoire = {}, toasts = [];
        globalThis.sessionStorage = { getItem: (k) => memoire[k] ?? null, setItem: (k, v) => { memoire[k] = v; },
                                      removeItem: (k) => { delete memoire[k]; } };
        globalThis.history = { replaceState: (a, b, u) => { globalThis.adresse = u; } };
        const boite = { textContent: "", classList: { add() {}, remove() {} } };
        globalThis.document = { querySelector: () => boite };
        const N = await import("./features/notebook/reglages.js");
        const { state } = await import("./core/state.js");
        const dire = (x) => console.log(JSON.stringify(x));
    """

    def test_section(self):
        r = self.node("""
            dire([N.sectionNotebook({ connecte: false }, null), N.sectionNotebook({ connecte: true }, null),
                  N.sectionNotebook({ connecte: false }, { message: "<b>raté</b>", lien: true })]);
        """)
        for html in r:
            self.assertIn("Gemini Notebook", html)
            self.assertIn("Choisis le compte Google qui a créé le projet, les autres sont refusés.", html)
        self.assertIn('id="nb-connecter"', r[0])
        self.assertNotIn('id="nb-deconnecter"', r[0])
        self.assertIn('id="nb-deconnecter"', r[1])
        self.assertIn("&lt;b&gt;raté", r[2])
        self.assertIn("https://myaccount.google.com/permissions", r[2])
        self.assertNotIn("myaccount", r[0])

    def test_retour_reussi_revient_ou_l_on_etait(self):
        r = self.node("""
            memoire[N.CLE_RETOUR] = "#/ressources";
            globalThis.location = { search: "?notebook=ok", pathname: "/", hash: "#/reglages" };
            globalThis.fetch = () => { throw new Error("aucun appel attendu"); };
            await N.retourNotebook();
            dire({ adresse: globalThis.adresse, toast: boite.textContent, reste: memoire, message: state.notebook });
            process.exit(0);
        """)
        self.assertEqual(r, {"adresse": "/#/ressources", "toast": "Gemini Notebook connecté", "reste": {}, "message": None})

    def test_retour_refuse_garde_le_message(self):
        r = self.node("""
            globalThis.location = { search: "?notebook=annule", pathname: "/", hash: "#/reglages" };
            let demande = "";
            globalThis.fetch = async (u) => { demande = u; return { status: 200, headers: { get: () => "application/json" },
                                                                     json: async () => ({ message: "Annulée." }) }; };
            await N.retourNotebook();
            dire({ adresse: globalThis.adresse, demande, message: state.notebook });
        """)
        self.assertEqual(r, {"adresse": "/#/reglages", "demande": "/api/notebook/retour?code=annule",
                             "message": {"message": "Annulée."}})

    def test_adresse_ordinaire_rien(self):
        r = self.node("""
            globalThis.location = { search: "", pathname: "/", hash: "#/mails" };
            await N.retourNotebook();
            dire({ adresse: globalThis.adresse ?? null, message: state.notebook });
        """)
        self.assertEqual(r, {"adresse": None, "message": None})


if __name__ == "__main__":
    unittest.main()
