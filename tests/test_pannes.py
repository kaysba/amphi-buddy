"""Pannes des services. Une panne (5xx, délai dépassé, page inattendue) n'est ni une session expirée ni un refus :
elle ne redemande pas le mot de passe, n'appelle pas le CAS, n'efface aucune session, et la page garde les dernières
données chargées.

Tout passe par de faux serveurs locaux : rien n'est envoyé ailleurs."""
import datetime as dt
import http.client
import imaplib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import ade as ade_mod  # noqa: E402
from sources import common  # noqa: E402
from sources import moodle as moodle_mod  # noqa: E402
from sources import outlook as outlook_mod  # noqa: E402
from sources import pannes  # noqa: E402
from sources.common import Session, SourceError  # noqa: E402
from sources.notes import LOGIN_REQUIRED, Notes  # noqa: E402
from tests.aide import avec_config  # noqa: E402
from tests.test_settings import load_dashboard  # noqa: E402

PANNE_HTML = b"<!doctype html><html><body><h1>503 Service Unavailable</h1></body></html>"
ATTENTE = 0.6          # réponse « lente » du faux serveur
DELAI_COURT = 0.15     # délai d'attente imposé aux connecteurs pendant ces tests


def Panne():
    """La classe est lue au moment du test : le fichier reste lisible même si elle n'existe pas encore."""
    return common.ServiceIndisponible


def servir(test, repondre):
    """Serveur HTTP local. repondre(methode, url, corps, en_tetes) -> (statut, corps, [(en-tête, valeur)])."""
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _faire(self):
            corps = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            statut, rendu, entetes = repondre(self.command, urllib.parse.urlsplit(self.path), corps, self.headers)
            self.send_response(statut)
            for k, v in entetes:
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(rendu)))
            self.end_headers()
            self.wfile.write(rendu)

        do_GET = do_POST = _faire

    class S(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, *a):
            pass                        # le client a raccroché (délai dépassé) : attendu

    srv = S(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    test.addCleanup(srv.server_close)
    test.addCleanup(srv.shutdown)
    return f"http://127.0.0.1:{srv.server_port}"


def delai_court(test):
    for module in (common, ade_mod):
        p = mock.patch.object(module, "DELAI", DELAI_COURT, create=False)
        p.start()
        test.addCleanup(p.stop)


def en_json(data, statut=200):
    return statut, json.dumps(data).encode(), [("Content-Type", "application/json")]


def en_panne(mode):
    """Réponse d'un service en panne, selon le mode."""
    if mode == "lent":
        time.sleep(ATTENTE)
        return 200, b"{}", []
    if mode == "inattendue":
        return 200, b"<html>Maintenance en cours</html>", [("Content-Type", "text/html")]
    return int(mode), PANNE_HTML, [("Content-Type", "text/html")]


# ── Notes : CAS et passerelle ────────────────────────────────
class FauxUniversite:
    """La passerelle répond sur 127.0.0.1, le CAS sur localhost : deux hôtes différents, comme en vrai."""
    FORM = ('<form method="post" action="/cas/login?service={s}"><input name="username" type="text">'
            '<input name="password" type="password"><input name="execution" type="hidden" value="e1"></form>')
    PREMIERE = {"semestres": [{"formsemestre_id": 7, "semestre_id": 1, "annee_scolaire": "2025/2026"}],
                "relevé": {"publie": False}, "config": {}}

    def __init__(self, test):
        self.mode = self.cas_mode = "ok"
        self.expiration = "json"          # ou « 302 » : redirection HTTP vers le CAS
        self.ouverte = False
        self.cas_get = self.cas_post = 0
        self.mot_de_passe = "pw"
        self.pdf = b"%PDF-1.4 faux"
        self.base = servir(test, self.repondre)
        self.cas = self.base.replace("127.0.0.1", "localhost")

    def repondre(self, methode, u, corps, entetes):
        q = urllib.parse.parse_qs(u.query)
        cookies = dict(c.strip().split("=", 1) for c in (entetes.get("Cookie") or "").split(";") if "=" in c)
        if u.path == "/cas/login":
            service = q["service"][0]
            retour = service + ("&" if "?" in service else "?") + "ticket=ST-1"
            if methode == "POST":
                self.cas_post += 1
            else:
                self.cas_get += 1
            if self.cas_mode == "etape" and methode == "POST":
                return 200, b"<html>Ton mot de passe doit etre change.</html>", []
            if self.cas_mode not in ("ok", "etape"):
                return en_panne(self.cas_mode)
            if methode == "GET" and cookies.get("TGC"):
                return 302, b"", [("Location", retour)]
            if methode == "POST" and urllib.parse.parse_qs(corps.decode())["password"] == [self.mot_de_passe]:
                return 302, b"", [("Location", retour), ("Set-Cookie", "TGC=1; Path=/")]
            return 200, self.FORM.format(s=urllib.parse.quote(service, safe="")).encode(), []
        if u.path == "/":
            return 200, b"<html>accueil</html>", []
        if self.mode not in ("ok", "scodoc"):
            return en_panne(self.mode)
        if u.path == "/services/doAuth.php":
            href = q["href"][0]
            if "ticket" in q:
                self.ouverte = True
                return 302, b"", [("Location", href), ("Set-Cookie", "notes_sess=1; Path=/")]
            if self.ouverte and cookies.get("notes_sess"):
                return 302, b"", [("Location", href)]
            return 302, b"", [("Location", self.vers_cas(href))]
        if not (self.ouverte and cookies.get("notes_sess")):
            if self.expiration == "302":
                return 302, b"", [("Location", self.vers_cas(self.base + "/"))]
            return en_json({"redirect": "/services/doAuth.php"})
        if u.path == "/services/bulletin_PDF.php":
            return 200, self.pdf, []
        nom = q["q"][0]
        if nom == "donnéesAuthentification":
            return en_json({"statut": 10})
        if self.mode != "scodoc":
            return en_json(self.PREMIERE)
        if nom == "relevéEtudiant":       # ScoDoc muet : la passerelle rend un relevé vide, en 200
            return en_json({"relevé": {"etudiant": {"dept_acronym": None}, "ressources": [], "saes": []}})
        return en_json({"erreur": "Problème de compte, vous n'êtes pas dans Scodoc ou votre numéro est erroné."})

    def vers_cas(self, href):
        service = f"{self.base}/services/doAuth.php?href={urllib.parse.quote(href)}"
        return f"{self.cas}/cas/login?service={urllib.parse.quote(service, safe='')}"


class NotesEnPanneTest(unittest.TestCase):
    def setUp(self):
        vraie = socket.getaddrinfo          # « localhost » : IPv4 seulement, sinon 2 s perdues par connexion sous Windows
        p = mock.patch.object(socket, "getaddrinfo",
                              lambda h, *a, **k: vraie("127.0.0.1" if h == "localhost" else h, *a, **k))
        p.start()
        self.addCleanup(p.stop)
        self.u = FauxUniversite(self)
        avec_config(self, NOTES_URL=self.u.base)
        self.notes = Notes(Session())

    def connecte(self):
        self.notes.login("etu", "pw")
        self.notes.donnees()
        self.u.cas_get = self.u.cas_post = 0

    def rien_n_a_bouge(self, cookies):
        self.assertEqual((self.u.cas_get, self.u.cas_post), (0, 0), "le CAS a été appelé pendant une panne")
        self.assertTrue(self.notes.has_password())
        self.assertEqual(len(list(self.notes.session.jar)), cookies, "des cookies de session ont été effacés")

    def test_panne_sans_appel_au_cas(self):
        self.connecte()
        cookies = len(list(self.notes.session.jar))
        delai_court(self)
        for mode in ("503", "lent", "inattendue", "429"):
            for appel in (self.notes.donnees, lambda: self.notes.pdf(7)):
                with self.subTest(mode=mode, appel=getattr(appel, "__name__", "pdf")):
                    self.u.mode = mode
                    with self.assertRaises(Panne()) as cm:
                        appel()
                    self.assertIn("indisponible", str(cm.exception))
                    self.rien_n_a_bouge(cookies)
        self.u.mode = "ok"                                   # le service revient : rien à retaper
        self.notes.donnees()
        self.assertEqual((self.u.cas_get, self.u.cas_post), (0, 0))

    def test_panne_sans_mot_de_passe_en_memoire_ne_le_redemande_pas(self):
        self.connecte()
        self.notes._password = ""                            # après une relance, le cookie encore valable
        self.u.mode = "503"
        with self.assertRaises(Panne()):
            self.notes.donnees()

    def test_premiere_connexion_en_panne_sans_envoyer_le_mot_de_passe(self):
        self.u.mode = "503"
        with self.assertRaises(Panne()):
            self.notes.login("etu", "pw")
        self.assertEqual(self.u.cas_post, 0)

    def test_scodoc_muet_derriere_la_passerelle(self):
        """La passerelle répond 200 quand ScoDoc ne répond pas (source publique SebL68/Scodoc_Notes)."""
        self.connecte()
        self.notes.donnees(7)
        self.u.mode = "scodoc"
        for semestre in (None, 7):
            with self.subTest(semestre=semestre), self.assertRaises(Panne()):
                self.notes.donnees(semestre)
        self.assertEqual((self.u.cas_get, self.u.cas_post), (0, 0))

    def test_probleme_de_compte_dit_tel_quel_la_premiere_fois(self):
        self.u.mode = "scodoc"
        self.notes.login("etu", "pw")
        with self.assertRaises(SourceError) as cm:
            self.notes.donnees()
        self.assertNotIsInstance(cm.exception, Panne())
        self.assertIn("Problème de compte", str(cm.exception))

    def test_session_expiree_json(self):
        self.connecte()
        self.u.ouverte = False
        self.assertEqual(self.notes.donnees()["semestres"][0]["id"], 7)
        self.assertGreater(self.u.cas_get, 0)

    def test_session_expiree_redirection_cas(self):
        self.connecte()
        self.u.ouverte, self.u.expiration = False, "302"
        self.assertEqual(self.notes.donnees()["semestres"][0]["id"], 7)
        self.assertGreater(self.u.cas_get, 0)

    def test_session_expiree_et_cas_en_panne(self):
        self.connecte()
        self.notes.session.jar.clear()                       # plus de cookie du CAS : il faudrait le mot de passe
        self.u.ouverte, self.u.cas_mode = False, "503"
        self.notes.session.jar.set_cookie(_cookie("notes_sess", "1"))
        with self.assertRaises(Panne()) as cm:
            self.notes.donnees()
        self.assertEqual(self.u.cas_post, 0)
        self.assertTrue(self.notes.has_password())
        self.assertIn("université", str(cm.exception))

    def test_pdf_session_expiree(self):
        self.connecte()
        self.u.ouverte = False
        self.assertTrue(self.notes.pdf(7).startswith(b"%PDF"))

    def test_pdf_page_inattendue_avec_session_valide(self):
        self.connecte()
        self.u.pdf = b"<html><body>Erreur interne</body></html>"
        with self.assertRaises(Panne()):
            self.notes.pdf(7)
        self.assertEqual((self.u.cas_get, self.u.cas_post), (0, 0))

    def test_etape_demandee_apres_l_envoi_le_mot_de_passe_n_est_pas_renvoye(self):
        self.connecte()
        self.notes.session.jar.clear()
        self.notes.session.jar.set_cookie(_cookie("notes_sess", "1"))
        self.u.ouverte, self.u.cas_mode = False, "etape"
        with self.assertRaises(SourceError) as cm:
            self.notes.donnees()
        self.assertNotIsInstance(cm.exception, Panne())      # sinon réessayé, donc renvoyé, chaque minute
        self.assertIn("navigateur", str(cm.exception))
        with self.assertRaises(SourceError) as cm:
            self.notes.donnees()
        self.assertEqual(str(cm.exception), LOGIN_REQUIRED)
        self.assertEqual(self.u.cas_post, 1)

    def test_page_inattendue_du_cas_avant_tout_envoi(self):
        self.connecte()
        self.u.ouverte, self.u.cas_mode = False, "inattendue"
        with self.assertRaises(Panne()) as cm:
            self.notes.donnees()
        self.assertIn("université", str(cm.exception))
        self.assertEqual(self.u.cas_post, 0)
        self.assertTrue(self.notes.has_password())

    def test_mot_de_passe_refuse_n_est_pas_renvoye(self):
        self.connecte()
        self.notes.session.jar.clear()
        self.notes.session.jar.set_cookie(_cookie("notes_sess", "1"))
        self.u.ouverte, self.u.mot_de_passe = False, "nouveau"       # changé côté université
        with self.assertRaises(SourceError) as cm:
            self.notes.donnees()
        self.assertNotIsInstance(cm.exception, Panne())
        self.assertIn("refusée", str(cm.exception))
        with self.assertRaises(SourceError) as cm:
            self.notes.donnees()
        self.assertEqual(str(cm.exception), LOGIN_REQUIRED)
        self.assertEqual(self.u.cas_post, 1)


def _cookie(nom, valeur):
    return __import__("http.cookiejar").cookiejar.Cookie(
        0, nom, valeur, None, False, "127.0.0.1", False, False, "/", True, False, None, False, None, None, {})


# ── Moodle ───────────────────────────────────────────────────
class MoodleEnPanneTest(unittest.TestCase):
    def setUp(self):
        self.pannes, self.effaces, self.posts, self.lancement = {}, [], [], "ok"
        self.base = servir(self, self.repondre)
        avec_config(self, MOODLE_URL=self.base, MOODLE_TOKEN="", COURS_MASQUES=[])
        for nom, faux in (("load_secret", lambda *a: None), ("save_secret", lambda *a: None),
                          ("delete_secret", self.effaces.append)):
            p = mock.patch.object(moodle_mod, nom, side_effect=faux)
            p.start()
            self.addCleanup(p.stop)
        self.m = moodle_mod.Moodle()
        self.m._token = "jeton-secret"

    def repondre(self, methode, u, corps, entetes):
        if methode == "POST":
            self.posts.append(u.path)
        if u.path == "/login/index.php":
            if self.pannes.get("login"):
                return en_panne(self.pannes["login"])
            return 302, b"", [("Location", self.base + "/my/")]
        if u.path == "/my/":
            return 200, b"<html>ok</html>", []
        if u.path == "/admin/tool/mobile/launch.php":
            return en_panne(self.lancement) if self.lancement != "ok" else (200, b"", [])
        if u.path == "/webservice/upload.php":
            return en_panne(self.pannes["upload"])
        form = urllib.parse.parse_qs(corps.decode())
        fn = form["wsfunction"][0]
        mode = self.pannes.get(fn)
        if mode == "503json":
            return en_json({"exception": "moodle_exception", "errorcode": "x", "message": "bientôt"}, 503)
        if mode == "maintenance":
            return en_json({"exception": "moodle_exception", "errorcode": "sitemaintenance", "message": "m"})
        if mode == "invalidtoken":
            return en_json({"exception": "x", "errorcode": "invalidtoken", "message": "m"})
        if mode:
            return en_panne(mode)
        now = int(time.time())
        return en_json({
            "core_webservice_get_site_info": {"userid": 1},
            "core_enrol_get_users_courses": [{"id": 7, "fullname": "R3.01", "shortname": "R301"}],
            "core_course_get_contents": [],
            "core_calendar_get_action_events_by_timesort": {"events": [{"id": 1, "modulename": "assign", "instance": 2,
                                                                       "action": {"actionable": True}}]},
            "mod_assign_get_assignments": {"courses": [{"id": 7, "assignments": [
                {"id": 2, "cmid": 102, "name": "D2", "duedate": now + 86400}]}]},
            "mod_assign_get_submission_status": {"lastattempt": {"submission": {"status": "new"}}},
        }[fn])

    def test_panne_garde_le_jeton(self):
        delai_court(self)
        for mode in ("503", "503json", "lent", "inattendue", "maintenance"):
            with self.subTest(mode=mode):
                self.pannes = {"core_webservice_get_site_info": mode}
                with self.assertRaises(Panne()) as cm:
                    self.m.call("core_webservice_get_site_info")
                self.assertNotIn("jeton-secret", str(cm.exception))
                self.assertNotIn("http", str(cm.exception))
        self.assertEqual(self.effaces, [])
        self.assertEqual(self.m._token, "jeton-secret")

    def test_session_vraiment_expiree(self):
        self.pannes = {"core_webservice_get_site_info": "invalidtoken"}
        with self.assertRaises(SourceError) as cm:
            self.m.call("core_webservice_get_site_info")
        self.assertEqual(str(cm.exception), "SESSION_EXPIRED")

    def test_panne_partielle_des_ressources_ne_rend_pas_des_cours_vides(self):
        self.pannes = {"core_course_get_contents": "503"}
        with self.assertRaises(Panne()):
            self.m.resources()

    def test_panne_partielle_des_devoirs(self):
        for fn in ("mod_assign_get_submission_status", "core_calendar_get_action_events_by_timesort"):
            with self.subTest(fn=fn):
                self.pannes = {fn: "503"}
                with self.assertRaises(Panne()):
                    self.m.assignments()
        self.assertIsNot(self.m._calendar_ok, False, "une panne ne doit pas désactiver le calendrier")
        self.pannes = {}
        self.assertEqual([a["status"] for a in self.m.assignments()], ["a_rendre"])

    def test_connexion_en_panne_sans_envoyer_de_mot_de_passe(self):
        m = moodle_mod.Moodle(login="etu", password="pw")
        self.pannes = {"login": "503"}
        with self.assertRaises(Panne()):
            m.token()
        self.assertEqual(self.posts, [])

    def test_lancement_mobile_en_panne(self):
        self.lancement = "503"
        with self.assertRaises(Panne()) as cm:
            moodle_mod.Moodle(login="etu", password="pw").token()
        self.assertNotIn("service mobile", str(cm.exception))

    def test_envoi_en_panne(self):
        self.pannes = {"upload": "503"}
        with self.assertRaises(Panne()):
            self.m.upload_draft([("a.pdf", b"x")])
        with mock.patch.object(common.urllib.request, "urlopen", side_effect=TimeoutError("timed out")):
            with self.assertRaises(Panne()) as cm:
                self.m.upload_draft([("a.pdf", b"x")])
        self.assertIn("délai dépassé", str(cm.exception))


# ── ADE ──────────────────────────────────────────────────────
ICS = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20261221T080000\r\nDTEND:20261221T100000\r\n"
       "SUMMARY:R3.06 CM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


class AdeEnPanneTest(unittest.TestCase):
    JOUR = dt.date(2026, 12, 21)

    def setUp(self):
        self.mode = "ok"
        self.url = servir(self, self.repondre) + "/anonymous_cal.jsp?data=jeton-secret"
        self.ade = ade_mod.ADE()

    def repondre(self, methode, u, corps, entetes):
        return (200, ICS.encode(), []) if self.mode == "ok" else en_panne(self.mode)

    def lire(self):
        return self.ade.events(self.JOUR, self.JOUR, url=self.url)

    def test_panne(self):
        delai_court(self)
        for mode in ("503", "lent", "inattendue"):
            with self.subTest(mode=mode):
                self.mode = mode
                with self.assertRaises(Panne()) as cm:
                    self.lire()
                self.assertNotIn("jeton-secret", str(cm.exception))
                self.assertNotIn("Change-le", str(cm.exception))
        self.mode = "ok"
        self.assertEqual(len(self.lire()), 1)

    def test_lien_refuse(self):
        self.mode = "404"
        with self.assertRaises(SourceError) as cm:
            self.lire()
        self.assertNotIsInstance(cm.exception, Panne())

    def test_verification_d_un_lien_colle(self):
        self.mode = "503"
        with self.assertRaises(Panne()):
            self.ade.tester(self.url, today=self.JOUR)
        for mode in ("404", "inattendue"):
            with self.subTest(mode=mode):
                self.mode = mode
                with self.assertRaises(SourceError) as cm:
                    self.ade.tester(self.url, today=self.JOUR)
                self.assertEqual(str(cm.exception), ade_mod.MSG_PAS_EDT)


# ── Outlook ──────────────────────────────────────────────────
class OutlookEnPanneTest(unittest.TestCase):
    def setUp(self):
        self.mode, self.effaces = "ok", []
        self.jeton = {"access_token": "a", "refresh_token": "r", "expires_at": 0}
        base = servir(self, self.repondre)
        for p in (mock.patch.object(outlook_mod, "load_secret", lambda *a: dict(self.jeton)),
                  mock.patch.object(outlook_mod, "save_secret", lambda *a: None),
                  mock.patch.object(outlook_mod, "delete_secret", self.effaces.append),
                  mock.patch.object(outlook_mod.Outlook, "authority", new_callable=mock.PropertyMock, return_value=base)):
            p.start()
            self.addCleanup(p.stop)
        self.o = outlook_mod.Outlook(lambda: "camille@example.org")

    def repondre(self, methode, u, corps, entetes):
        if self.mode in ("invalid_grant", "invalid_client"):
            return en_json({"error": self.mode, "error_description": "AADSTS70008: expiré"}, 400)
        if self.mode in ("503json", "429"):
            return en_json({"error": "temporarily_unavailable"}, int(self.mode[:3]))
        return en_panne(self.mode)

    def test_panne_au_renouvellement_garde_la_session(self):
        delai_court(self)
        for mode in ("503", "503json", "429", "lent", "inattendue"):
            with self.subTest(mode=mode):
                self.mode = mode
                with self.assertRaises(Panne()):
                    self.o.messages()
        self.assertEqual(self.effaces, [])

    def test_session_vraiment_expiree(self):
        self.mode = "invalid_grant"
        with self.assertRaises(SourceError) as cm:
            self.o.messages()
        self.assertEqual(str(cm.exception), "NOT_CONNECTED")
        self.assertEqual(self.effaces, [outlook_mod.TOKEN_FILE])

    def test_refus_de_l_application_garde_la_session(self):
        self.mode = "invalid_client"
        with self.assertRaises(SourceError) as cm:
            self.o.messages()
        self.assertNotIsInstance(cm.exception, Panne())
        self.assertNotEqual(str(cm.exception), "NOT_CONNECTED")
        self.assertEqual(self.effaces, [])

    def imap(self, **effets):
        self.jeton["expires_at"] = time.time() + 3600
        boite = mock.MagicMock()
        for nom, effet in effets.items():
            getattr(boite, nom).side_effect = effet
        boite.uid.return_value = ("OK", [b""])
        if "uid" in effets:
            boite.uid.side_effect = effets["uid"]
        return mock.patch.object(outlook_mod.imaplib, "IMAP4_SSL", return_value=boite,
                                 side_effect=effets.get("connexion"))

    def test_imap_en_panne(self):
        cas = {"connexion": TimeoutError("timed out"), "authenticate": imaplib.IMAP4.abort("socket error"),
               "select": imaplib.IMAP4.abort("BYE"), "uid": imaplib.IMAP4.error("command illegal")}
        for nom, effet in cas.items():
            with self.subTest(etape=nom), self.imap(**{nom: effet}):
                with self.assertRaises(Panne()):
                    self.o.messages()
        with self.imap(authenticate=imaplib.IMAP4.error("[UNAVAILABLE] LOGIN failed")):
            with self.assertRaises(Panne()):
                self.o.messages()
        self.assertEqual(self.effaces, [])

    def test_imap_refuse(self):
        with self.imap(authenticate=imaplib.IMAP4.error("AUTHENTICATE failed.")):
            with self.assertRaises(SourceError) as cm:
                self.o.messages()
        self.assertNotIsInstance(cm.exception, Panne())
        self.assertIn("refusé", str(cm.exception))


# ── Dernières données chargées ───────────────────────────────
class CacheTest(unittest.TestCase):
    def test_le_dernier_chargement_survit_a_un_echec_et_n_est_plus_frais(self):
        c, appels = common.TTLCache(), []

        def produire():
            appels.append(1)
            if len(appels) == 2:
                raise ValueError("panne")
            return len(appels)
        self.assertEqual(c.get("k", 60, produire), 1)
        with self.assertRaises(ValueError):
            c.get("k", 60, produire, force=True)
        self.assertEqual(c.dernier("k")[1], 1)
        self.assertEqual(c.get("k", 60, produire), 3)        # redemandé, pas resservi comme s'il était à jour

    def test_expirer_garde_la_valeur(self):
        c = common.TTLCache()
        c.get("assign", 60, lambda: "vieux")
        c.expirer()
        self.assertEqual(c.dernier("assign")[1], "vieux")
        self.assertEqual(c.get("assign", 60, lambda: "neuf"), "neuf")

    def test_deconnexion_pendant_un_chargement(self):
        c = common.TTLCache()

        def produire():
            c.clear()                                        # « Se déconnecter » pendant que la requête tourne
            return "notes"
        c.get("notes:None", 60, produire)
        self.assertIsNone(c.dernier("notes:None"))


class ServiceMuetTest(unittest.TestCase):
    """Un service qui ne répond pas met jusqu'à 30 s à le dire : la page ne doit pas rester vide pendant ce temps."""

    def setUp(self):
        self.cache, self.appels, self.mode = common.TTLCache(), [], "ok"
        self.addCleanup(pannes.oublier)
        pannes.oublier()

    def produire(self):
        self.appels.append(1)
        if self.mode == "muet":
            time.sleep(ATTENTE)
            raise common.ServiceIndisponible("ADE", "délai dépassé")
        return [len(self.appels)]

    def charger(self, force=False):
        debut = time.time()
        r = pannes.charger(self.cache, "ade", "ade:a:b", 60, self.produire, force, "events")
        return r, time.time() - debut

    def attendre(self, condition):
        fin = time.time() + 5
        while not condition() and time.time() < fin:
            time.sleep(0.02)
        self.assertTrue(condition())

    def test_les_anciennes_donnees_viennent_tout_de_suite(self):
        self.charger()
        self.mode = "muet"
        r, duree = self.charger(force=True)                  # première détection : on attend la réponse
        self.assertGreater(duree, ATTENTE / 2)
        for _ in range(3):                                   # ensuite : tout de suite, un seul nouvel essai à la fois
            r, duree = self.charger()
            self.assertLess(duree, ATTENTE / 2)
            self.assertEqual(r["events"], [1])
            self.assertIn("indisponible", r["panne"]["message"])
        self.attendre(lambda: len(self.appels) == 3)
        time.sleep(ATTENTE + 0.2)
        self.assertEqual(len(self.appels), 3)
        self.assertIn("ade", pannes.PANNES)

    def test_le_retour_du_service_est_pris_en_compte(self):
        self.charger()
        self.mode = "muet"
        self.charger(force=True)
        self.mode = "ok"
        self.assertIn("panne", self.charger()[0])
        self.attendre(lambda: "ade" not in pannes.PANNES)
        r, _ = self.charger()
        self.assertEqual(r, {"events": [3]})

    def test_une_panne_sur_une_autre_demande_ne_reste_pas_affichee(self):
        """Une période jamais chargée échoue : les données encore fraîches ne restent pas « indisponibles » ensuite."""
        self.charger()
        self.mode = "muet"
        with self.assertRaises(common.ServiceIndisponible):
            pannes.charger(self.cache, "ade", "ade:c:d", 60, self.produire, False, "events")
        self.mode = "ok"
        self.assertIn("panne", self.charger()[0])
        self.attendre(lambda: "ade" not in pannes.PANNES)
        self.assertNotIn("panne", self.charger()[0])

    def test_reessayer_attend_la_vraie_reponse(self):
        self.charger()
        self.mode = "muet"
        self.charger(force=True)
        self.assertGreater(self.charger(force=True)[1], ATTENTE / 2)


class PageEnPanneTest(unittest.TestCase):
    """Vrai serveur du dashboard en démo, avec une panne simulée (--panne)."""
    LUNDI = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    ROUTES = {"notes": ["/api/notes"], "ade": [f"/api/planning?start={LUNDI}&end={LUNDI + dt.timedelta(days=6)}"],
              "moodle": ["/api/assignments", "/api/resources"], "mail": ["/api/mails"]}

    def setUp(self):
        self.d = load_dashboard()
        self.srv = self.d.Serveur(("127.0.0.1", 0), self.d.Handler)
        fil = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()
        mail = self.d.DEMO_STATE["mail"]
        self.d.DEMO_STATE["mail"] = True
        p = mock.patch.dict(self.d.PANNES_DEMO, clear=True)
        p.start()
        self.vider()

        def arreter():
            self.srv.shutdown()
            fil.join(5)
            self.srv.server_close()
            p.stop()
            self.vider()
            self.d.DEMO_STATE["mail"] = mail
        self.addCleanup(arreter)

    def vider(self):
        self.d.cache.clear()
        pannes.oublier()             # y compris pour un nouvel essai encore en cours

    def get(self, chemin):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        c.request("GET", chemin)
        r = c.getresponse()
        corps = json.loads(r.read().decode("utf-8"))
        c.close()
        return r.status, corps

    def tomber(self, service):
        self.d.PANNES_DEMO[service] = (0, None)

    @staticmethod
    def force(chemin):
        return chemin + ("&" if "?" in chemin else "?") + "refresh=1"

    def test_panne_avec_des_donnees_deja_chargees(self):
        for service, routes in self.ROUTES.items():
            for route in routes:
                with self.subTest(route=route):
                    self.vider()
                    self.d.PANNES_DEMO.clear()
                    avant = time.time()
                    st, bon = self.get(route)
                    self.assertEqual(st, 200)
                    self.assertNotIn("panne", bon)
                    self.tomber(service)
                    for chemin in (self.force(route), route):    # la requête suivante ne redevient pas « à jour »
                        st, vieux = self.get(chemin)
                        self.assertEqual(st, 200)
                        panne = vieux.pop("panne")
                        self.assertEqual(vieux, bon)
                        self.assertIn("indisponible", panne["message"])
                        self.assertTrue(avant - 2 <= panne["depuis"] <= time.time())
                    self.d.PANNES_DEMO.clear()                   # le service revient
                    st, neuf = self.get(self.force(route))
                    self.assertNotIn("panne", neuf)

    def test_panne_sans_rien_de_charge(self):
        for service, routes in self.ROUTES.items():
            for route in routes:
                with self.subTest(route=route):
                    self.vider()
                    self.d.PANNES_DEMO.clear()
                    self.tomber(service)
                    st, r = self.get(route)
                    self.assertEqual((st, r["code"]), (503, "service_indisponible"))

    def test_les_autres_services_continuent(self):
        self.tomber("notes")
        self.assertEqual(self.get("/api/notes")[0], 503)
        for route in self.ROUTES["ade"] + self.ROUTES["moodle"] + self.ROUTES["mail"]:
            st, r = self.get(route)
            self.assertEqual(st, 200)
            self.assertNotIn("panne", r)

    def test_la_deconnexion_efface_les_donnees_gardees(self):
        self.get("/api/notes")
        self.d.api_logout()
        self.d.DEMO_STATE["mail"] = True
        self.tomber("notes")
        self.assertEqual(self.get("/api/notes")[0], 503)

    def test_une_reponse_en_cache_reste_marquee_tant_que_le_service_est_en_panne(self):
        self.get("/api/resources")
        self.get("/api/assignments")
        self.tomber("moodle")
        self.get("/api/assignments?refresh=1")
        self.assertIn("panne", self.get("/api/resources")[1])

    def test_emploi_du_temps_une_periode_deja_couverte(self):
        debut, fin = self.LUNDI, self.LUNDI + dt.timedelta(days=30)
        self.get(f"/api/planning?start={debut}&end={fin}")
        self.tomber("ade")
        semaine = self.LUNDI + dt.timedelta(days=7)
        st, r = self.get(f"/api/planning?start={semaine}&end={semaine + dt.timedelta(days=6)}")
        self.assertEqual(st, 200)
        self.assertIn("panne", r)
        jours = {e["start"][:10] for e in r["events"]}
        self.assertTrue(jours)
        self.assertTrue(all(str(semaine) <= j <= str(semaine + dt.timedelta(days=6)) for j in jours))
        autre = self.LUNDI + dt.timedelta(days=90)
        self.assertEqual(self.get(f"/api/planning?start={autre}&end={autre}")[0], 503)

    def test_option_panne(self):
        lire = self.d.lire_pannes
        self.assertEqual(lire(["x", "--panne", "notes"]), {"notes": (0, None)})
        self.assertEqual(lire(["x", "--panne=notes:20,ade:5-40"]), {"notes": (20, None), "ade": (5, 40)})
        self.assertEqual(lire(["x"]), {})
        for faux in ("--panne=meteo", "--panne=notes:abc"):
            with self.assertRaises(ValueError):
                lire(["x", faux])


# ── Page (sous Node) ─────────────────────────────────────────
@unittest.skipUnless(shutil.which("node"), "Node absent : la logique du front n'est pas exécutée")
class PageTest(unittest.TestCase):
    PREAMBULE = """
        const boites = { "#sources": { innerHTML: "" } };
        globalThis.document = { querySelector: (s) => boites[s] || { textContent: "", classList: { add() {} } } };
        let maintenant = new Date(2026, 11, 21, 15, 0).getTime();
        Date.now = () => maintenant;
        const appels = [];
        let reponse = () => [200, { assignments: [] }];
        globalThis.fetch = async (url) => {
          appels.push(url);
          const [statut, corps] = reponse(url);
          return { ok: statut < 400, status: statut, json: async () => corps };
        };
        const api = await import("./core/api.js");
        const pastille = (nom) => boites["#sources"].innerHTML.split("<li").find((l) => l.includes(nom)) || "";
    """

    def node(self, script):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(os.path.join(ROOT, "web", "js"), d, dirs_exist_ok=True)
            with open(os.path.join(d, "package.json"), "w", encoding="utf-8") as f:
                f.write('{"type": "module"}')
            with open(os.path.join(d, "t.mjs"), "w", encoding="utf-8") as f:
                f.write(self.PREAMBULE + script)
            res = subprocess.run(["node", "t.mjs"], cwd=d, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout)

    def test_reponse_perimee_pastille_et_nouvel_essai(self):
        r = self.node("""
            reponse = () => [200, { assignments: [], panne: { depuis: 1, message: "Moodle est indisponible." } }];
            await api.assignments();
            const down = pastille("Moodle");
            maintenant += 30_000; await api.assignments(); const a30s = appels.length;
            reponse = () => [200, { assignments: [] }];
            maintenant += 40_000; const liste = await api.assignments(); const a70s = appels.length;
            console.log(JSON.stringify([down, a30s, a70s, pastille("Moodle"), liste.panne || null]));
        """)
        self.assertIn("indisponible</span>", r[0])
        self.assertEqual(r[1:3], [1, 2])          # gardée 30 s, redemandée après une minute malgré les 5 min de cache
        self.assertIn("connecté</span>", r[3])
        self.assertIsNone(r[4])

    def test_les_listes_portent_la_marque_du_perime(self):
        r = self.node("""
            const panne = { depuis: 1, message: "m" };
            reponse = (u) => u.includes("planning") ? [200, { events: [], panne }]
              : u.includes("resources") ? [200, { courses: [], panne }] : [200, { assignments: [], panne }];
            console.log(JSON.stringify([(await api.assignments()).panne, (await api.resources()).panne,
              (await api.planning(new Date(), new Date())).panne]));
        """)
        self.assertEqual([p["depuis"] for p in r], [1, 1, 1])

    def test_panne_sans_donnees(self):
        r = self.node("""
            reponse = () => [503, { error: "La passerelle de notes est indisponible (erreur 503).", code: "service_indisponible" }];
            const essai = () => api.api("/api/notes", { source: "notes", maxAge: 600000 }).catch((e) => e);
            const e = await essai();
            maintenant += 30_000; await essai(); const a30s = appels.length;
            maintenant += 40_000; await essai(); const a70s = appels.length;
            console.log(JSON.stringify([api.errorBox(e, "Notes"), pastille("Notes"), a30s, a70s]));
        """)
        self.assertIn('data-reessayer="notes"', r[0])
        self.assertIn("Service indisponible", r[0].replace("Notes : s", "S"))
        self.assertIn("indisponible</span>", r[1])
        self.assertEqual(r[2:], [1, 2])

    def test_reessayer_ne_force_que_son_service(self):
        r = self.node("""
            reponse = (u) => [200, u.includes("notes") ? {} : { assignments: [] }];
            await api.assignments(); await api.api("/api/notes", { source: "notes" });
            appels.length = 0;
            const notes = () => api.api("/api/notes", { source: "notes" });
            api.reessayer("notes", () => { notes(); api.assignments(); notes(); });      // la page puis la pastille
            await api.api("/api/notes", { source: "notes" });
            console.log(JSON.stringify(appels));
        """)
        self.assertEqual(r, ["/api/notes?refresh=1"])

    def test_la_pastille_ne_reprend_pas_la_classe_d_un_bloc(self):
        """« .err » est aussi l'encadré d'erreur : sa marge intérieure transformait le point en gros carré."""
        html = self.node("""
            const vus = ["ok", "down", "err", "wait"].map((s) => { api.setStatus("notes", s, "m"); return boites["#sources"].innerHTML; });
            console.log(JSON.stringify(vus.join("")));
        """)
        css = ""
        for dossier, _, fichiers in os.walk(os.path.join(ROOT, "web", "css")):
            for nom in fichiers:
                with open(os.path.join(dossier, nom), encoding="utf-8") as f:
                    css += f.read() + "\n"
        for classe in set(re.findall(r'class="dot (\w+)"', html)):
            with self.subTest(classe=classe):
                self.assertNotRegex(css, rf"(?m)(^|,)\s*\.{classe}(?![\w-])[^,{{.]*[,{{]")

    def test_bandeau_certificat_refuse(self):
        message = str(common.ServiceIndisponible("Moodle", common.CERTIFICAT))
        r = self.node(f"""
            const {{ bandeau }} = await import("./components/panne.js");
            console.log(JSON.stringify(bandeau("moodle", {{ depuis: 1, message: {json.dumps(message)} }})));
        """)
        self.assertIn("<span>Certificat de sécurité refusé, données", r)

    def test_bandeau(self):
        r = self.node("""
            const { bandeau } = await import("./components/panne.js");
            const a = (j, h, m) => new Date(2026, 11, j, h, m).getTime() / 1000;
            console.log(JSON.stringify([bandeau("notes", { depuis: a(21, 14, 32), message: "m" }),
              bandeau("ade", { depuis: a(20, 9, 5), message: "m" }), bandeau("ade", undefined)]));
        """)
        self.assertIn("Service indisponible, données de 14h32", r[0])
        self.assertIn('data-reessayer="notes"', r[0])
        self.assertIn("Service indisponible, données du 20 décembre à 9h05", r[1])
        self.assertEqual(r[2], "")


if __name__ == "__main__":
    unittest.main()
