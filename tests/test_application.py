"""Application de bureau : dossier de données, migration, instance unique, arrêt, chemins de l'exe, journal, raccourcis.

Aucun de ces tests n'écrit dans le vrai dossier de données : sous unittest, sources/chemins.py en impose un temporaire."""
import http.client
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import __version__, appli, chemins, journal, raccourci  # noqa: E402
from sources.common import SourceError  # noqa: E402
from tests.test_settings import load_dashboard  # noqa: E402


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class DossierDonneesTest(unittest.TestCase):
    HOME = os.path.join(os.sep, "home", "eleve")

    def test_windows(self):
        env = {"APPDATA": r"C:\Users\eleve\AppData\Roaming"}
        self.assertEqual(chemins.dossier_donnees("win32", env, self.HOME), os.path.join(env["APPDATA"], "Amphi Buddy"))

    def test_windows_sans_appdata(self):
        self.assertEqual(chemins.dossier_donnees("win32", {}, self.HOME),
                         os.path.join(self.HOME, "AppData", "Roaming", "Amphi Buddy"))

    def test_macos(self):
        self.assertEqual(chemins.dossier_donnees("darwin", {}, self.HOME),
                         os.path.join(self.HOME, "Library", "Application Support", "Amphi Buddy"))

    def test_linux_xdg(self):
        xdg = os.path.abspath(os.path.join(os.sep, "donnees", "xdg"))
        self.assertEqual(chemins.dossier_donnees("linux", {"XDG_DATA_HOME": xdg}, self.HOME), os.path.join(xdg, "amphi-buddy"))

    def test_linux_par_defaut(self):
        self.assertEqual(chemins.dossier_donnees("linux", {}, self.HOME), os.path.join(self.HOME, ".local", "share", "amphi-buddy"))

    def test_linux_xdg_relatif_ignore(self):
        self.assertEqual(chemins.dossier_donnees("linux", {"XDG_DATA_HOME": "relatif"}, self.HOME),
                         os.path.join(self.HOME, ".local", "share", "amphi-buddy"))

    def test_la_variable_d_environnement_l_emporte_sur_tous_les_systemes(self):
        voulu = os.path.abspath(os.path.join(os.sep, "tmp", "mes-donnees"))
        for plateforme in ("win32", "darwin", "linux"):
            with self.subTest(plateforme=plateforme):
                env = {chemins.VARIABLE: voulu, "APPDATA": "X", "XDG_DATA_HOME": "/y"}
                self.assertEqual(chemins.dossier_donnees(plateforme, env, self.HOME), voulu)

    def test_les_tests_n_utilisent_jamais_le_vrai_dossier(self):
        from sources import common
        vrai = chemins.dossier_donnees(env={k: v for k, v in os.environ.items() if k != chemins.VARIABLE})
        self.assertNotEqual(os.path.abspath(common.CACHE_DIR), os.path.abspath(vrai))
        self.assertIn("amphi-buddy-tests-", common.CACHE_DIR)

    def test_config_a_cote_du_code_ou_dans_le_dossier_de_donnees(self):
        self.assertEqual(chemins.dossier_config(), chemins.racine())
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "_MEIPASS", ROOT, create=True):
            self.assertEqual(chemins.dossier_config(), chemins.dossier_donnees())


class MigrationTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="amphi-mig-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.ancien = os.path.join(self.d, ".cache")
        self.nouveau = os.path.join(self.d, "donnees")
        os.makedirs(os.path.join(self.ancien, "sous"))
        for nom, texte in (("settings.json", "{}"), ("moodle_token.json", "jeton-de-test"), (os.path.join("sous", "a.txt"), "a")):
            with open(os.path.join(self.ancien, nom), "w", encoding="utf-8") as f:
                f.write(texte)

    def test_deplace_une_fois_sans_rien_laisser_derriere(self):
        deplaces, remarque = chemins.migrer(self.ancien, self.nouveau)
        self.assertEqual(sorted(deplaces), ["moodle_token.json", "settings.json", "sous"])
        self.assertEqual(remarque, "")
        self.assertFalse(os.path.exists(self.ancien), "pas de copie des jetons laissée à l'ancien endroit")
        with open(os.path.join(self.nouveau, "moodle_token.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "jeton-de-test")
        self.assertTrue(os.path.isfile(os.path.join(self.nouveau, "sous", "a.txt")))
        self.assertEqual(chemins.migrer(self.ancien, self.nouveau), ([], ""))      # deuxième lancement : rien à faire

    def test_n_ecrase_rien_si_le_nouveau_dossier_est_deja_utilise(self):
        os.makedirs(self.nouveau)
        with open(os.path.join(self.nouveau, "settings.json"), "w", encoding="utf-8") as f:
            f.write('{"neuf": true}')
        deplaces, remarque = chemins.migrer(self.ancien, self.nouveau)
        self.assertEqual(deplaces, [])
        self.assertIn("laissé tel quel", remarque)
        with open(os.path.join(self.nouveau, "settings.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"neuf": true}')
        self.assertTrue(os.path.isfile(os.path.join(self.ancien, "settings.json")), "l'ancien dossier reste intact")

    def test_un_dossier_neuf_mais_vide_est_rempli(self):
        os.makedirs(self.nouveau)
        deplaces, _ = chemins.migrer(self.ancien, self.nouveau)
        self.assertIn("settings.json", deplaces)

    def test_sans_ancien_dossier(self):
        self.assertEqual(chemins.migrer(os.path.join(self.d, "absent"), self.nouveau), ([], ""))
        self.assertEqual(chemins.migrer(None, self.nouveau), ([], ""))
        self.assertFalse(os.path.exists(self.nouveau))

    def test_un_exe_n_a_pas_d_ancien_dossier(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "_MEIPASS", self.d, create=True):
            self.assertIsNone(chemins.ancien_dossier())
        self.assertEqual(chemins.ancien_dossier(), os.path.join(chemins.racine(), ".cache"))


class RessourcesTest(unittest.TestCase):
    def test_mode_sources(self):
        self.assertFalse(chemins.gelee())
        self.assertEqual(chemins.racine(), ROOT)
        self.assertTrue(os.path.isfile(chemins.ressource("web", "index.html")))
        self.assertTrue(os.path.isdir(chemins.ressource("sources", "profils")))

    def test_mode_exe_lit_dans_meipass(self):
        faux = tempfile.mkdtemp(prefix="amphi-meipass-")
        self.addCleanup(shutil.rmtree, faux, True)
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "_MEIPASS", faux, create=True):
            self.assertTrue(chemins.gelee())
            self.assertEqual(chemins.racine(), faux)
            self.assertEqual(chemins.ressource("web", "index.html"), os.path.join(faux, "web", "index.html"))

    def test_les_modules_passent_tous_par_ressource(self):
        from sources import etablissements
        d = load_dashboard()
        self.assertEqual(os.path.abspath(d.WEB_DIR), os.path.abspath(chemins.ressource("web")))
        self.assertEqual(os.path.abspath(etablissements.DOSSIER), os.path.abspath(chemins.ressource("sources", "profils")))

    def test_le_code_n_a_pas_d_autre_chemin_en_dur(self):
        """Seul chemins.py connaît __file__ / _MEIPASS : sinon l'exe casserait en silence."""
        for nom in ("dashboard.py", *[os.path.join("sources", f) for f in os.listdir(os.path.join(ROOT, "sources")) if f.endswith(".py")]):
            if nom.endswith("chemins.py"):
                continue
            with open(os.path.join(ROOT, nom), encoding="utf-8") as f:
                texte = f.read()
            with self.subTest(fichier=nom):
                self.assertNotIn("_MEIPASS", texte)
                self.assertNotIn("__file__", texte.replace("# ", "").replace('"__file__"', ""), "chemin relatif au fichier source")


class PingTest(unittest.TestCase):
    def test_contenu_exact(self):
        self.assertEqual(appli.ping(), {"app": "Amphi Buddy", "version": __version__})
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")


class DemarrageTest(unittest.TestCase):
    def test_le_serveur_n_interroge_pas_le_dns(self):
        """HTTPServer appelle socket.getfqdn() avant d'écouter : sous macOS il peut bloquer le démarrage très longtemps."""
        d = load_dashboard()
        with mock.patch("socket.getfqdn", side_effect=AssertionError("résolution DNS au démarrage")):
            srv = d.Serveur(("127.0.0.1", 0), d.Handler)
        self.addCleanup(srv.server_close)
        self.assertEqual((srv.server_name, srv.server_port), ("127.0.0.1", srv.server_address[1]))


class ServeurTest(unittest.TestCase):
    """Vrai serveur du dashboard (démo), sur un port libre, dans ce processus."""

    def setUp(self):
        self.d = load_dashboard()
        self.srv = self.d.Serveur(("127.0.0.1", 0), self.d.Handler)
        self.port = self.srv.server_address[1]
        self.fil = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.fil.start()
        self.addCleanup(self.arreter)

    def arreter(self):
        if self.fil.is_alive():
            self.srv.shutdown()
        self.fil.join(5)
        self.srv.server_close()

    def req(self, methode, chemin, origine=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        entetes = {}
        if origine is not None:
            entetes["Origin"] = origine
        if host:
            entetes["Host"] = host
        c.request(methode, chemin, body=b"{}" if methode == "POST" else None, headers=entetes)
        r = c.getresponse()
        corps = r.read()
        c.close()
        return r.status, corps

    # /api/ping
    def test_ping_sans_connexion(self):
        st, corps = self.req("GET", "/api/ping")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(corps), {"app": "Amphi Buddy", "version": __version__})

    def test_ping_refuse_un_hote_etranger(self):
        self.assertEqual(self.req("GET", "/api/ping", host="evil.example")[0], 403)

    # /api/quit
    def test_quit_refuse_sans_origin(self):
        self.assertEqual(self.req("POST", "/api/quit")[0], 403)
        self.assertTrue(self.fil.is_alive())

    def test_quit_refuse_une_origine_etrangere(self):
        for origine in ("https://evil.example", "http://localhost.evil.example", "http://127.0.0.1.evil.example:%d" % self.port,
                        "null", "", "file://", "ftp://localhost:%d" % self.port):
            with self.subTest(origine=origine):
                self.assertEqual(self.req("POST", "/api/quit", origine)[0], 403)
        self.assertTrue(self.fil.is_alive())

    def test_quit_refuse_une_autre_page_locale(self):
        self.assertEqual(self.req("POST", "/api/quit", "http://localhost:%d" % (self.port + 1))[0], 403)
        self.assertEqual(self.req("POST", "/api/quit", "http://localhost")[0], 403)

    def test_quit_refuse_un_hote_etranger_meme_avec_une_origine_locale(self):
        self.assertEqual(self.req("POST", "/api/quit", "http://localhost:%d" % self.port, host="evil.example")[0], 403)

    def test_get_quit_n_arrete_rien(self):
        self.assertNotEqual(self.req("GET", "/api/quit", "http://localhost:%d" % self.port)[0], 200)
        self.assertTrue(self.fil.is_alive())

    def test_quit_accepte_en_local_et_arrete_proprement(self):
        for origine in ("http://localhost:%d" % self.port, "http://127.0.0.1:%d" % self.port):
            if not self.fil.is_alive():
                break
            st, corps = self.req("POST", "/api/quit", origine)
            self.assertEqual((st, json.loads(corps)), (200, {"ok": True}), "la réponse arrive entière avant l'arrêt")
            break
        self.fil.join(5)
        self.assertFalse(self.fil.is_alive(), "le serveur s'arrête après la réponse")

    def test_raccourci_meme_protection(self):
        with mock.patch.object(self.d, "api_raccourci", return_value={"ok": True}) as creer:
            self.assertEqual(self.req("POST", "/api/raccourci")[0], 403)
            self.assertEqual(self.req("POST", "/api/raccourci", "https://evil.example")[0], 403)
            creer.assert_not_called()
            self.assertEqual(self.req("POST", "/api/raccourci", "http://localhost:%d" % self.port)[0], 200)
            creer.assert_called_once()

    def test_api_me_donne_la_version(self):
        st, corps = self.req("GET", "/api/me")
        self.assertEqual(st, 200)
        app = json.loads(corps)["application"]
        self.assertEqual(app["version"], __version__)
        self.assertFalse(app["exe"])

    # instance unique
    def test_sonder_reconnait_une_instance(self):
        self.assertEqual(appli.sonder(self.port), "nous")


class SonderTest(unittest.TestCase):
    def test_port_libre(self):
        self.assertIsNone(appli.sonder(port_libre(), delai=5))

    def test_autre_programme_http(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Autre(BaseHTTPRequestHandler):
            def do_GET(self):
                corps = b"<html>serveur de quelqu'un d'autre</html>"
                self.send_response(200)
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Autre)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        self.assertEqual(appli.sonder(srv.server_address[1]), "autre")

    def test_json_d_un_autre_programme(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Autre(BaseHTTPRequestHandler):
            def do_GET(self):
                corps = b'{"app": "Autre chose"}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Autre)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        self.assertEqual(appli.sonder(srv.server_address[1]), "autre")

    def test_port_qui_ecoute_sans_repondre(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        self.addCleanup(s.close)
        self.assertEqual(appli.sonder(s.getsockname()[1], delai=0.3), "autre")


class OrigineTest(unittest.TestCase):
    def test_origine_locale(self):
        self.assertTrue(appli.origine_locale("http://localhost:8765", 8765))
        self.assertTrue(appli.origine_locale("http://127.0.0.1:8765", 8765))
        for mauvaise in (None, "", "null", "http://localhost:8766", "http://localhost", "https://localhost:8765", "http://evil.example:8765",
                         "http://localhost.evil.example:8765", "http://[::1]:8765", "pas une url", "http://localhost:abc"):
            with self.subTest(origine=mauvaise):
                self.assertFalse(appli.origine_locale(mauvaise, 8765))


class DeuxiemeInstanceTest(unittest.TestCase):
    """Un vrai deuxième lancement : il ne doit rien casser chez la première, ni la remplacer."""

    def test_deuxieme_lancement_en_demo_est_refuse_proprement(self):
        d = tempfile.mkdtemp(prefix="amphi-2e-")
        self.addCleanup(shutil.rmtree, d, True)
        env = {**os.environ, chemins.VARIABLE: os.path.join(d, "donnees"), "PYTHONIOENCODING": "utf-8"}
        port = port_libre()
        cmd = [sys.executable, os.path.join(ROOT, "dashboard.py"), "--demo", "--no-browser", "--port", str(port)]
        premier = subprocess.Popen(cmd, env=env, cwd=d, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (premier.kill(), premier.wait()) if premier.poll() is None else None)
        for _ in range(200):
            if appli.sonder(port, delai=0.3) == "nous":
                break
            threading.Event().wait(0.05)
        self.assertEqual(appli.sonder(port, delai=2), "nous")
        second = subprocess.run(cmd, env=env, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(second.returncode, 1)
        self.assertIn("tourne déjà", second.stderr)
        self.assertEqual(appli.sonder(port, delai=2), "nous", "la première instance n'est pas touchée")
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST", "/api/quit", headers={"Origin": f"http://localhost:{port}"})
        self.assertEqual(c.getresponse().status, 200)
        self.assertEqual(premier.wait(timeout=15), 0)
        self.assertFalse(os.path.exists(os.path.join(d, "donnees")), "la démo n'écrit rien")

    def test_port_pris_par_un_autre_programme(self):
        d = tempfile.mkdtemp(prefix="amphi-2e-")
        self.addCleanup(shutil.rmtree, d, True)
        occupe = socket.socket()
        occupe.bind(("127.0.0.1", 0))
        occupe.listen(1)
        self.addCleanup(occupe.close)
        port = occupe.getsockname()[1]
        env = {**os.environ, chemins.VARIABLE: os.path.join(d, "donnees"), "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "dashboard.py"), "--demo", "--no-browser", "--port", str(port)],
                           env=env, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"port {port}", r.stderr)
        self.assertIn("autre programme", r.stderr)


class JournalTest(unittest.TestCase):
    SECRETS = ("S3CRET-TOKEN-1234", "hunter2", "ADE-LIEN-SECRET", "COOKIE-SECRET")

    def test_masquer(self):
        cas = [
            "GET /api/calendar.ics?k=S3CRET-TOKEN-1234 HTTP/1.1",
            "https://moodle.exemple/webservice/pluginfile.php?token=S3CRET-TOKEN-1234&x=1",
            "https://moodle.exemple/webservice/tokenpluginfile.php/S3CRET-TOKEN-1234/12/mod/file.pdf",
            "https://ade.exemple/jsp/custom/modules/plannings/anonymous_cal.jsp?resources=1&data=ADE-LIEN-SECRET&projectId=2",
            "Authorization: Bearer S3CRET-TOKEN-1234",
            '{"login": "eleve", "password": "hunter2"}',
            "password=hunter2&login=eleve",
            "wstoken=S3CRET-TOKEN-1234&wsfunction=core",
            "https://login.exemple/oauth?code=S3CRET-TOKEN-1234&state=COOKIE-SECRET",
        ]
        for texte in cas:
            with self.subTest(texte=texte):
                masque = journal.masquer(texte)
                for secret in self.SECRETS:
                    self.assertNotIn(secret, masque)
        self.assertEqual(journal.masquer("GET /api/me HTTP/1.1"), "GET /api/me HTTP/1.1")

    def configurer(self):
        d = tempfile.mkdtemp(prefix="amphi-log-")
        avant = (list(journal.LOG.handlers), journal.LOG.propagate, journal.LOG.level)

        def remettre():
            for h in list(journal.LOG.handlers):
                h.close()
            journal.LOG.handlers[:] = avant[0]
            journal.LOG.propagate, journal.LOG.level = avant[1], avant[2]
            shutil.rmtree(d, True)

        self.addCleanup(remettre)
        journal.configurer(d, console=False, niveau=logging.DEBUG)
        return d

    def lire(self, dossier):
        for h in journal.LOG.handlers:
            h.flush()
        with open(os.path.join(dossier, journal.FICHIER), encoding="utf-8") as f:
            return f.read()

    def test_le_fichier_ne_contient_aucun_secret(self):
        d = self.configurer()
        journal.LOG.info("GET /api/calendar.ics?k=S3CRET-TOKEN-1234 HTTP/1.1")
        journal.LOG.warning("Échec https://ade.exemple/anonymous_cal.jsp?data=ADE-LIEN-SECRET")
        journal.LOG.error("Authorization: Bearer S3CRET-TOKEN-1234 — %s", '{"password": "hunter2"}')
        try:
            raise ValueError("échec https://x/?token=S3CRET-TOKEN-1234 avec password=hunter2")
        except ValueError:
            journal.LOG.exception("plantage")
        texte = self.lire(d)
        self.assertIn("plantage", texte)
        self.assertIn("Traceback", texte)
        for secret in self.SECRETS[:3]:
            self.assertNotIn(secret, texte)
        self.assertNotIn("ADE-LIEN-SECRET", texte)

    def test_une_requete_reelle_en_mode_verbose_ne_journalise_aucun_secret(self):
        d = self.configurer()
        dash = load_dashboard()
        srv = dash.Serveur(("127.0.0.1", 0), dash.Handler)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        with mock.patch.object(sys, "argv", sys.argv + ["--verbose"]):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
            c.request("GET", "/api/calendar.ics?k=S3CRET-TOKEN-1234&token=COOKIE-SECRET")
            c.getresponse().read()
            c.close()
        texte = self.lire(d)
        self.assertIn("/api/calendar.ics", texte)
        self.assertNotIn("S3CRET-TOKEN-1234", texte)
        self.assertNotIn("COOKIE-SECRET", texte)

    def test_rotation_et_droits(self):
        d = self.configurer()
        gestionnaire = [h for h in journal.LOG.handlers if hasattr(h, "maxBytes")][0]
        self.assertEqual(gestionnaire.backupCount, journal.ANCIENS)
        self.assertEqual(gestionnaire.maxBytes, journal.TAILLE_MAX)
        self.assertEqual(os.path.basename(gestionnaire.baseFilename), "amphi-buddy.log")
        self.assertEqual(os.path.dirname(gestionnaire.baseFilename), os.path.abspath(d))

    def test_la_console_affiche_les_avertissements(self):
        import contextlib
        import io
        avant = (list(journal.LOG.handlers), journal.LOG.propagate)
        self.addCleanup(lambda: (journal.LOG.handlers.__setitem__(slice(None), avant[0]), setattr(journal.LOG, "propagate", avant[1])))
        tampon = io.StringIO()
        with contextlib.redirect_stderr(tampon):
            journal.configurer(None, console=True)
            journal.LOG.warning("Réglage ignoré : k=S3CRET-TOKEN-1234")
            journal.LOG.info("détail qui ne s'affiche pas sans --verbose")
        sortie = tampon.getvalue()
        self.assertIn("Réglage ignoré", sortie)
        self.assertNotIn("S3CRET-TOKEN-1234", sortie)
        self.assertNotIn("détail", sortie)


class EffacerTest(unittest.TestCase):
    def test_efface_tout_sauf_journal_icones_et_config(self):
        d = tempfile.mkdtemp(prefix="amphi-eff-")
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, "sous"))
        for nom in ("settings.json", "moodle_token.json", os.path.join("sous", "x"), "amphi-buddy.log", "amphi-buddy.log.1",
                    "amphi-buddy.ico", "config.py"):
            with open(os.path.join(d, nom), "w", encoding="utf-8") as f:
                f.write("x")
        load_dashboard()._effacer_donnees(d)
        self.assertEqual(sorted(os.listdir(d)), ["amphi-buddy.ico", "amphi-buddy.log", "amphi-buddy.log.1", "config.py"])

    def test_supprime_le_dossier_s_il_ne_reste_rien(self):
        d = tempfile.mkdtemp(prefix="amphi-eff-")
        with open(os.path.join(d, "settings.json"), "w", encoding="utf-8") as f:
            f.write("x")
        load_dashboard()._effacer_donnees(d)
        self.assertFalse(os.path.exists(d))

    def test_dossier_absent(self):
        load_dashboard()._effacer_donnees(os.path.join(tempfile.gettempdir(), "amphi-inexistant-xyz"))


class RaccourciTest(unittest.TestCase):
    def test_commande_en_mode_exe(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", os.path.join(ROOT, "x", "amphi-buddy.exe")):
            programme, arguments, travail = raccourci.commande()
        self.assertEqual(programme, sys.executable if False else os.path.join(ROOT, "x", "amphi-buddy.exe"))
        self.assertEqual(arguments, [])

    def test_commande_en_mode_sources(self):
        programme, arguments, _ = raccourci.commande()
        self.assertTrue(arguments and arguments[0].endswith("dashboard.py"))
        self.assertTrue(os.path.isabs(arguments[0]))
        self.assertTrue(os.path.exists(programme) or programme == sys.executable)

    def test_script_windows_echappe_les_apostrophes(self):
        script = raccourci.script_windows(r"C:\Users\Jeanne d'Arc\python.exe", [r"C:\x y\dashboard.py"], r"C:\x y", r"C:\i.ico",
                                          bureau=r"C:\Bureau", menu=r"C:\Menu")
        self.assertIn(r"'C:\Users\Jeanne d''Arc\python.exe'", script)
        self.assertIn("'C:\\Bureau'", script)
        self.assertIn("IconLocation", script)
        self.assertIn("Amphi Buddy.lnk", script)

    def test_script_windows_par_defaut_utilise_les_dossiers_connus(self):
        script = raccourci.script_windows("a.exe", [], "C:\\", None)
        self.assertIn("GetFolderPath('Desktop')", script)
        self.assertIn("GetFolderPath('Programs')", script)
        self.assertNotIn("IconLocation", script)

    @unittest.skipUnless(sys.platform == "win32", "PowerShell et WScript.Shell : Windows seulement")
    def test_creation_reelle_sous_windows(self):
        d = tempfile.mkdtemp(prefix="amphi-lnk-")
        self.addCleanup(shutil.rmtree, d, True)
        bureau, menu = os.path.join(d, "Bureau"), os.path.join(d, "Menu")
        crees = raccourci.creer(bureau, menu)
        self.assertEqual(len(crees), 2)
        for chemin in crees:
            self.assertTrue(os.path.isfile(chemin), chemin)
        lecture = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "$l=(New-Object -ComObject WScript.Shell).CreateShortcut('%s'); $l.TargetPath; $l.Arguments; $l.IconLocation" % crees[0].replace("'", "''")],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout.splitlines()
        programme, arguments, _ = raccourci.commande()
        self.assertEqual(os.path.normcase(lecture[0]), os.path.normcase(programme))
        self.assertIn("dashboard.py", lecture[1])
        self.assertIn("amphi-buddy.ico", lecture[2])

    def test_desktop_linux(self):
        texte = raccourci.contenu_desktop("/opt/Amphi Buddy/amphi-buddy", ["--x"], "/home/e/icone.png")
        self.assertIn("[Desktop Entry]", texte)
        self.assertIn('Exec="/opt/Amphi Buddy/amphi-buddy" "--x"', texte)
        self.assertIn("Terminal=false", texte)
        self.assertIn("Icon=/home/e/icone.png", texte)
        self.assertIn("Name=Amphi Buddy", texte)

    def test_desktop_linux_echappe_les_caracteres_speciaux(self):
        texte = raccourci.contenu_desktop('/home/e/mon "dossier"/$x/%f', [], None)
        self.assertIn(r'Exec="/home/e/mon \"dossier\"/\$x/%%f"', texte)
        self.assertNotIn("Icon=", texte)

    def test_creation_linux_dans_des_dossiers_imposes(self):
        d = tempfile.mkdtemp(prefix="amphi-desk-")
        self.addCleanup(shutil.rmtree, d, True)
        with mock.patch.object(raccourci, "_systeme", return_value="linux"), \
                mock.patch.object(raccourci, "_icone", return_value=None), \
                mock.patch("subprocess.run"):
            crees = raccourci.creer(os.path.join(d, "Bureau"), os.path.join(d, "Menu"))
        self.assertEqual(len(crees), 2)
        for chemin in crees:
            self.assertTrue(chemin.endswith(".desktop"))
            with open(chemin, encoding="utf-8") as f:
                self.assertIn("[Desktop Entry]", f.read())

    def test_macos_en_mode_sources_est_explique(self):
        with mock.patch.object(raccourci, "_systeme", return_value="darwin"):
            self.assertFalse(raccourci.disponible())
            with self.assertRaises(SourceError) as e:
                raccourci.creer()
        self.assertIn("lancer.command", str(e.exception))


class IconesTest(unittest.TestCase):
    def test_icones_presentes_et_valides(self):
        for nom, entete in (("amphi-buddy.png", b"\x89PNG"), ("amphi-buddy.ico", b"\x00\x00\x01\x00"), ("amphi-buddy.icns", b"icns")):
            with self.subTest(icone=nom):
                with open(os.path.join(ROOT, "assets", nom), "rb") as f:
                    self.assertEqual(f.read(4), entete)


class SpecTest(unittest.TestCase):
    def test_le_spec_embarque_web_profils_et_icones(self):
        with open(os.path.join(ROOT, "amphi-buddy.spec"), encoding="utf-8") as f:
            texte = f.read()
        for attendu in ('("web", "web")', '("sources/profils", "sources/profils")', "console=False", "BUNDLE("):
            self.assertIn(attendu, texte)
        compile(texte, "amphi-buddy.spec", "exec")


if __name__ == "__main__":
    unittest.main()
