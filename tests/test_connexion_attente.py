"""Connexion quand la passerelle de notes traîne, et navigateur qui coupe pendant une réponse."""
import http.cookiejar
import io
import threading
import time
import unittest
from unittest import mock

from sources import notes as module_notes
from sources.common import Session, ServiceIndisponible, SourceError
from sources.notes import Notes
from tests.test_page_ds import NodeTest
from tests.test_pannes import FauxUniversite, avec_config
from tests.test_settings import MOT_DE_PASSE, load_dashboard


class NotesPlusTardTest(unittest.TestCase):
    def setUp(self):
        avec_config(self, NOTES_URL="https://notes.test")
        self.notes = Notes(Session())
        self.appels = 0

    def brancher(self, cas):
        """CAS simulé : la passerelle ne reconnaît la session qu'une fois `cas` passé."""
        self.ouverte = False

        def cas_login(session, start, *a, **k):
            self.appels += 1
            cas(session)
            self.ouverte = True
            return "https://notes.test/", b""

        reponse = {"semestres": [], "relevé": {}}
        for cible, nom, valeur in ((module_notes, "cas_login", cas_login),
                                   (self.notes, "_fetch", lambda q: reponse if self.ouverte else None)):
            p = mock.patch.object(cible, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def ensemble(self, combien=3):
        erreurs = []

        def demander():
            try:
                self.notes.donnees()
            except SourceError as e:
                erreurs.append(str(e))

        fils = [threading.Thread(target=demander) for _ in range(combien)]
        for f in fils:
            f.start()
        for f in fils:
            f.join(5)
        return erreurs

    def test_retenir_n_appelle_rien_et_la_premiere_demande_ouvre(self):
        self.brancher(lambda s: None)
        self.notes.retenir("etu", "pw")
        self.assertEqual(self.appels, 0)
        self.notes.donnees()
        self.assertEqual(self.appels, 1)

    def test_demandes_simultanees_une_seule_ouverture(self):
        self.brancher(lambda s: time.sleep(0.2))
        self.notes.retenir("etu", "pw")
        self.assertEqual(self.ensemble(), [])
        self.assertEqual(self.appels, 1)

    def test_demandes_simultanees_en_panne_une_seule_attente(self):
        def panne(s):
            time.sleep(0.2)
            raise ServiceIndisponible("La passerelle de notes", "délai dépassé")

        self.brancher(panne)
        self.notes.retenir("etu", "pw")
        erreurs = self.ensemble()
        self.assertEqual((self.appels, len(erreurs)), (1, 3))
        with self.assertRaises(ServiceIndisponible):      # une demande suivante réessaie
            self.notes.donnees()
        self.assertEqual(self.appels, 2)

    def test_deconnexion_pendant_l_attente_du_verrou(self):
        self.brancher(lambda s: None)
        erreurs = []

        def demander():
            try:
                self.notes.login("etu", "pw")
            except SourceError as e:
                erreurs.append(str(e))

        with self.notes._verrou:
            fil = threading.Thread(target=demander)
            fil.start()
            time.sleep(0.1)
            self.notes.forget()
        fil.join(5)
        self.assertFalse(self.notes.has_password())
        self.assertEqual((self.appels, erreurs), (0, [module_notes.LOGIN_REQUIRED]))

    def test_deconnexion_pendant_l_ouverture(self):
        def cas(session):
            self.notes.forget()
            session.jar.set_cookie(http.cookiejar.Cookie(0, "s", "1", None, False, "notes.test", True, False, "/", True,
                                                         False, None, False, None, None, {}))

        self.brancher(cas)
        self.notes.retenir("etu", "pw")
        with self.assertRaises(SourceError) as cm:
            self.notes.donnees()
        self.assertEqual(str(cm.exception), module_notes.LOGIN_REQUIRED)
        self.assertFalse(self.notes.has_password())
        self.assertEqual(len(list(self.notes.session.jar)), 0)


class ConnexionTest(unittest.TestCase):
    def setUp(self):
        self.u = FauxUniversite(self)
        avec_config(self, NOTES_URL=self.u.base)
        self.d = load_dashboard()
        self.addCleanup(self.d.SESSION.update, ok=False, login="", prenom="", mail="")
        self.addCleanup(self.d.notes.forget)
        m = self.d.moodle
        self.token = lambda: "jeton"
        for cible, nom, valeur in ((self.d, "DEMO", False), (self.d, "DEMO_SETUP", False),
                                   (m, "token", lambda: self.token()),
                                   (m, "site", lambda: {"userid": 3, "firstname": "Léa"}),
                                   (m, "profile_mail", lambda: "")):
            p = mock.patch.object(cible, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        self.d.notes.forget()

    def login(self):
        return self.d.api_login({"login": "le123456", "password": MOT_DE_PASSE, "remember": False})

    def test_notes_en_panne(self):
        with mock.patch.object(Session, "request", side_effect=ConnectionResetError) as requete:
            self.assertEqual(self.login(), {"ok": True})
            requete.assert_not_called()          # la connexion n'attend rien de la passerelle
            self.assertTrue(self.d.notes.has_password())
            with self.assertRaises(ServiceIndisponible):
                self.d.api_notes({}, False)

    def test_moodle_refuse_rien_retenu(self):
        def refus():
            raise SourceError("Refusé")

        self.token = refus
        with self.assertRaises(SourceError):
            self.login()
        self.assertFalse(self.d.notes.has_password())

    def test_deconnexion_pendant_la_connexion(self):
        def token():
            self.d.api_logout()
            return "jeton"

        self.token = token
        with self.assertRaises(SourceError):
            self.login()
        self.assertFalse(self.d.notes.has_password())
        self.assertFalse(self.d.SESSION["ok"])


class Coupee:
    """Une connexion dont le navigateur est parti (ou non) au moment de répondre."""

    def __init__(self, requete, erreur):
        self.requete, self.erreur, self.envois = requete, erreur, []

    def makefile(self, *a, **k):
        return io.BytesIO(self.requete)

    def sendall(self, octets):
        self.envois.append(bytes(octets))
        if self.erreur:
            raise self.erreur()


class NavigateurPartiTest(unittest.TestCase):
    GET = b"GET /api/me HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n"

    def setUp(self):
        self.d = load_dashboard()

    def servir(self, erreur, requete=GET):
        s = Coupee(requete, erreur)
        with mock.patch.object(self.d.LOG, "error") as journal:
            self.d.Handler(s, ("127.0.0.1", 1), mock.MagicMock())
        return s, journal

    def test_ni_journal_ni_deuxieme_reponse(self):
        post = b"POST /api/logout HTTP/1.0\r\nHost: 127.0.0.1\r\nContent-Length: 2\r\n\r\n{}"
        for erreur in (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            for requete in (self.GET, post, self.GET.replace(b"/api/me", b"/index.html")):
                with self.subTest(erreur=erreur.__name__, requete=requete[:20]):
                    s, journal = self.servir(erreur, requete)
                    self.assertEqual(len(s.envois), 1)
                    journal.assert_not_called()

    def test_une_coupure_d_un_service_reste_signalee(self):
        with mock.patch.object(self.d, "api_me", side_effect=ConnectionResetError("Moodle")):
            s, journal = self.servir(None)
        journal.assert_called()
        self.assertIn(b"502", s.envois[0])


class MessageDAttenteTest(NodeTest):
    def test_apres_8_secondes_puis_efface(self):
        r = self.node("""
            const minuteurs = [];
            globalThis.setTimeout = (f, ms) => minuteurs.push({ f, ms }) - 1;
            globalThis.clearTimeout = (i) => { if (minuteurs[i]) minuteurs[i].annule = true; };
            globalThis.document = { querySelector: () => null, addEventListener() {} };
            globalThis.addEventListener = () => {};
            globalThis.location = { search: "", pathname: "/", hash: "" };
            let repondre;
            globalThis.fetch = () => new Promise((ok) => { repondre = ok; });
            const { bindAccount } = await import("./views/login.js");
            const btn = {}, msg = {}, attente = { textContent: "" };
            let envoyer;
            const form = { querySelector: (s) => ({ "button[type=submit]": btn, ".msg": msg, ".attente": attente }[s]),
              addEventListener: (t, f) => { envoyer = f; }, login: { value: "a" }, password: { value: "b", focus() {} },
              remember: { checked: true } };
            bindAccount(form, "Se connecter", () => {});
            const fini = envoyer({ preventDefault() {} });
            const t = minuteurs.find((m) => m.ms === 8000), avant = attente.textContent;
            t.f();
            const pendant = attente.textContent;
            repondre({ ok: false, status: 502, headers: { get: () => "application/json" }, json: async () => ({ error: "non" }) });
            await fini;
            console.log(JSON.stringify([avant, pendant, attente.textContent, !!t.annule]));
            process.exit(0);
        """)
        self.assertEqual(r, ["", "L'université met du temps à répondre. Ne recharge pas la page.", "", True])


if __name__ == "__main__":
    unittest.main()
