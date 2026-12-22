"""Certificats des serveurs : toujours vérifiés, y compris pour les mails (IMAP) et dans l'exe macOS.

Un vrai serveur TLS local présente un certificat que personne ne reconnaît : la connexion s'arrête avant tout envoi, et le
message parle du certificat."""
import ast
import datetime as dt
import glob
import imaplib
import os
import shutil
import socket
import ssl
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import ade, chemins, common, moodle, notes, outlook  # noqa: E402
from tests.aide import avec_config  # noqa: E402

# Certificat fabriqué pour ces tests, valable pour 127.0.0.1 seulement. Sa clé ne protège rien.
CERTIFICAT = """\
-----BEGIN CERTIFICATE-----
MIIBrTCCAVSgAwIBAgIUeK6Okm3XpuCMefdnmPQZJ/mOSMcwCgYIKoZIzj0EAwIw
GzEZMBcGA1UEAwwQVGVzdCBBbXBoaSBCdWRkeTAgFw0yNjEyMjIyMDMyMTVaGA8y
MTI2MTEyODIwMzIxNVowGzEZMBcGA1UEAwwQVGVzdCBBbXBoaSBCdWRkeTBZMBMG
ByqGSM49AgEGCCqGSM49AwEHA0IABNhDHrDGsOVVJtE5Br1o15VI4dhTrFLQ/1lt
93mPZMIRsFMVm3SXdz30OhS32K2Et/LkpmCYW3HFPVRNcybE1p2jdDByMB0GA1Ud
DgQWBBToT1pFFaW39QH4bIwORdxVU2mtaTAfBgNVHSMEGDAWgBToT1pFFaW39QH4
bIwORdxVU2mtaTAPBgNVHRMBAf8EBTADAQH/MA8GA1UdEQQIMAaHBH8AAAEwDgYD
VR0PAQH/BAQDAgKEMAoGCCqGSM49BAMCA0cAMEQCIHb0QPfwJ8Hc4NSpW0x32KyO
mg241asy1fwoqKEVvKa6AiABTvSbGVvPgIYUjBT2YNuq/lcJUkzY/n7upG6Qj2Jf
SA==
-----END CERTIFICATE-----
"""
CLE = """\
-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgQg8JLdnHFnvLa9y3
toMU0CJaeUH5HFB9JRQydZP3XZChRANCAATYQx6wxrDlVSbROQa9aNeVSOHYU6xS
0P9Zbfd5j2TCEbBTFZt0l3c99DoUt9ithLfy5KZgmFtxxT1UTXMmxNad
-----END PRIVATE KEY-----
"""
JETON = "jeton-de-test"
CLAIR = r"certificat de sécurité refusé.*rien lui envoyer"


def fichier(test, texte):
    d = tempfile.mkdtemp(prefix="amphi-cert-")
    test.addCleanup(shutil.rmtree, d, True)
    chemin = os.path.join(d, "x.pem")
    with open(chemin, "w", encoding="ascii") as f:
        f.write(texte)
    return chemin


def serveur_tls(test, recu):
    """Faux serveur IMAP derrière le certificat de test. `recu` : tout ce qui est arrivé une fois la connexion chiffrée."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(fichier(test, CERTIFICAT + CLE))
    ecoute = socket.create_server(("127.0.0.1", 0))
    test.addCleanup(ecoute.close)

    def client(brut):
        try:
            brut.settimeout(5)
            with ctx.wrap_socket(brut, server_side=True) as s, s.makefile("rb") as lecture:
                s.sendall(b"* OK pret\r\n")
                for ligne in lecture:
                    recu.append(ligne)
                    if b"CAPABILITY" in ligne:
                        s.sendall(b"* CAPABILITY IMAP4REV1\r\n" + ligne.split()[0] + b" OK fini\r\n")
                    else:
                        s.sendall(ligne.split()[0] + b" NO refus\r\n")
        except OSError:
            pass                                   # le client a refusé le certificat : attendu
        finally:
            brut.close()

    def boucle():
        while True:
            try:
                threading.Thread(target=client, args=(ecoute.accept()[0],), daemon=True).start()
            except OSError:
                return
    threading.Thread(target=boucle, daemon=True).start()
    return ecoute.getsockname()[1]


class OutlookTest(unittest.TestCase):
    def setUp(self):
        avec_config(self)
        self.recu = []
        self.port = serveur_tls(self, self.recu)
        self.o = outlook.Outlook(lambda: "camille@example.org")

    def lire(self, hote="127.0.0.1", confiance=False):
        """Lit les mails sur le faux serveur. `confiance` : son certificat fait partie des autorités de l'ordinateur."""
        vrai = imaplib.IMAP4_SSL
        env = {"SSL_CERT_FILE": fichier(self, CERTIFICAT)} if confiance else {}
        with mock.patch.object(outlook, "IMAP_HOST", hote), mock.patch.dict(os.environ, env), \
                mock.patch.object(self.o, "_access_token", return_value=JETON), \
                mock.patch.object(outlook.imaplib, "IMAP4_SSL", lambda h, p, **k: vrai(h, self.port, **k)), \
                mock.patch.object(imaplib.IMAP4, "authenticate", autospec=True,
                                  side_effect=imaplib.IMAP4.authenticate) as self.authenticate:
            self.o.messages()

    def test_le_contexte_exige_le_certificat_et_le_nom(self):
        with mock.patch.object(self.o, "_access_token", return_value=JETON), \
                mock.patch.object(outlook.imaplib, "IMAP4_SSL", side_effect=TimeoutError("timed out")) as connexion, \
                self.assertRaises(common.ServiceIndisponible):
            self.o.messages()
        ctx = connexion.call_args[1]["ssl_context"]
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_certificat_refuse(self):
        with self.assertRaisesRegex(common.ServiceIndisponible, f"^Outlook : {CLAIR}"):
            self.lire()
        self.authenticate.assert_not_called()
        self.assertEqual(self.recu, [])

    def test_certificat_d_un_autre_serveur(self):
        """Certificat reconnu, mais au nom de quelqu'un d'autre."""
        with self.assertRaisesRegex(common.ServiceIndisponible, CLAIR):
            self.lire("localhost", confiance=True)
        self.authenticate.assert_not_called()
        self.assertEqual(self.recu, [])

    def test_certificat_reconnu(self):
        """Contrôle : sans ce cas, un faux serveur en panne ferait passer les deux tests précédents."""
        with self.assertRaisesRegex(common.SourceError, "Outlook a refusé la connexion"):
            self.lire(confiance=True)
        self.authenticate.assert_called_once()
        self.assertTrue(self.recu)


class HttpsTest(unittest.TestCase):
    """Moodle, ADE, notes et le renouvellement du jeton Outlook passent par urllib."""

    def setUp(self):
        avec_config(self)
        self.recu = []
        self.base = f"https://127.0.0.1:{serveur_tls(self, self.recu)}"

    def refuse(self, faire, nom):
        with self.assertRaisesRegex(common.ServiceIndisponible, CLAIR) as cm:
            faire()
        self.assertTrue(str(cm.exception).startswith(nom), str(cm.exception))
        self.assertNotIn(JETON, str(cm.exception))
        self.assertNotIn("127.0.0.1", str(cm.exception))
        self.assertEqual(self.recu, [])

    def test_ade(self):
        jour = dt.date(2026, 12, 21)
        self.refuse(lambda: ade.ADE().events(jour, jour, url=f"{self.base}/cal.jsp?data={JETON}"), "ADE")

    def test_moodle(self):
        with mock.patch.object(moodle.Moodle, "base", self.base, create=True), \
                mock.patch.object(moodle.Moodle, "token", return_value=JETON):
            self.refuse(lambda: moodle.Moodle().call("core_webservice_get_site_info"), "Moodle")

    def test_connexion_avec_mot_de_passe(self):
        with mock.patch.object(moodle.Moodle, "base", self.base, create=True):
            self.refuse(lambda: moodle.Moodle(login="etu", password=JETON)._token_via_sso(), "Moodle")

    def test_notes(self):
        with mock.patch.object(notes.Notes, "base", self.base, create=True):
            self.refuse(lambda: notes.Notes(common.Session())._appeler("services/data.php"), notes.SERVICE)

    def test_envoi_d_un_fichier(self):
        self.refuse(lambda: common.http_post_multipart(self.base, {"token": JETON}, [("f", "a.pdf", b"x")]), "Moodle")

    def test_jeton_outlook(self):
        with mock.patch.object(outlook.Outlook, "authority", self.base), \
                mock.patch.object(outlook, "load_secret", return_value={"access_token": "a", "refresh_token": JETON, "expires_at": 0}):
            self.refuse(outlook.Outlook(lambda: "camille@example.org").messages, "Outlook")

    def test_relecture_d_un_depot(self):
        with mock.patch.object(moodle.Moodle, "file_url", lambda s, u: u), \
                self.assertRaisesRegex(common.SourceError, r"n'a pas été modifié.*certificat de sécurité refusé"):
            moodle.Moodle()._download(self.base + "/a.pdf")

    def test_les_autres_pannes_gardent_leur_message(self):
        self.assertEqual(common.raison_reseau(ConnectionRefusedError()), "serveur injoignable")
        self.assertEqual(common.raison_reseau(TimeoutError("timed out")), "délai dépassé")
        self.assertEqual(str(common.ServiceIndisponible("ADE", "délai dépassé")),
                         "ADE est indisponible (délai dépassé). Réessaie dans quelques minutes.")


class CertificatsEmbarquesTest(unittest.TestCase):
    """Un Mac sans Python n'a aucune liste d'autorités lisible par Python : l'exe apporte celle de certifi."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="amphi-certifi-")
        self.addCleanup(shutil.rmtree, self.d, True)
        os.mkdir(os.path.join(self.d, "certifi"))
        self.pem = os.path.join(self.d, "certifi", "cacert.pem")
        shutil.copy(fichier(self, CERTIFICAT), self.pem)

    def exe(self, plateforme="darwin", cafile=None, capath=None, gelee=True):
        """Valeur de SSL_CERT_FILE après le démarrage, et nombre d'autorités connues ensuite."""
        chemins_ssl = mock.Mock(cafile=cafile, capath=capath)
        with mock.patch.dict(os.environ), mock.patch.object(sys, "frozen", gelee, create=True), \
                mock.patch.object(sys, "_MEIPASS", self.d, create=True), \
                mock.patch.object(chemins.ssl, "get_default_verify_paths", return_value=chemins_ssl):
            os.environ.pop("SSL_CERT_FILE", None)
            chemins.certificats_embarques(plateforme)
            choisi = os.environ.get("SSL_CERT_FILE")
            sujets = [str(c["subject"]) for c in ssl.create_default_context().get_ca_certs()] if choisi else []
            return choisi, any("Test Amphi Buddy" in s for s in sujets)

    def test_mac_sans_certificats(self):
        self.assertEqual(self.exe(), (self.pem, True))

    def test_le_dossier_vide_d_un_mac_ne_compte_pas(self):
        self.assertEqual(self.exe(capath="/etc/openssl/certs")[0], self.pem)

    def test_sans_effet_quand_le_systeme_a_ses_certificats(self):
        for cas in (dict(plateforme="win32"), dict(gelee=False), dict(cafile="/etc/cert.pem"),
                    dict(plateforme="linux", capath="/etc/ssl/certs")):
            with self.subTest(**cas):
                self.assertIsNone(self.exe(**cas)[0])

    def test_sans_fichier_embarque(self):
        os.remove(self.pem)
        self.assertIsNone(self.exe()[0])


class CodeTest(unittest.TestCase):
    """Personne ne doit rouvrir la porte : IMAP4_SSL sans contexte ne vérifie rien, sans prévenir."""
    INTERDITS = {"_create_unverified_context", "_create_stdlib_context", "CERT_NONE", "CERT_OPTIONAL"}

    def problemes(self, source):
        out = []
        for n in ast.walk(ast.parse(source)):
            nom = getattr(n, "attr", None) or getattr(n, "id", None) or getattr(n, "name", None)
            if nom in self.INTERDITS:
                out.append((n.lineno, nom))
            if isinstance(n, ast.Assign) and any(getattr(c, "attr", "") == "check_hostname" for c in n.targets):
                out.append((n.lineno, "check_hostname modifié"))
            if isinstance(n, ast.Call) and "IMAP4_SSL" in (getattr(n.func, "attr", ""), getattr(n.func, "id", "")):
                ctx = next((k.value for k in n.keywords if k.arg == "ssl_context"), None)
                if ctx is None or isinstance(ctx, ast.Constant):
                    out.append((n.lineno, "IMAP4_SSL sans ssl_context"))
        return out

    def test_aucune_connexion_sans_verification(self):
        fichiers = [os.path.join(ROOT, "dashboard.py"), *glob.glob(os.path.join(ROOT, "sources", "**", "*.py"), recursive=True),
                    *glob.glob(os.path.join(ROOT, "outils", "*.py"))]
        self.assertGreater(len(fichiers), 15)
        for f in fichiers:
            with self.subTest(fichier=os.path.relpath(f, ROOT)), open(f, encoding="utf-8") as src:
                self.assertEqual(self.problemes(src.read()), [])

    def test_le_controle_voit_les_oublis(self):
        for source in ("imaplib.IMAP4_SSL(h, 993, timeout=3)", "IMAP4_SSL(h)", "imaplib.IMAP4_SSL(h, ssl_context=None)",
                       "c.check_hostname = False", "c.verify_mode = ssl.CERT_NONE", "ssl._create_unverified_context()"):
            with self.subTest(source=source):
                self.assertTrue(self.problemes(source))
        self.assertEqual(self.problemes("imaplib.IMAP4_SSL(h, 993, ssl_context=ssl.create_default_context())"), [])


if __name__ == "__main__":
    unittest.main()
