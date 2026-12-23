"""Relance : une ancienne instance est remplacée au lancement, jamais pendant un dépôt, et la page le dit quand le
serveur est plus vieux qu'elle.

Les lancements hors démo partent d'une copie du code dans un dossier temporaire (sans config.py ni .cache/), avec leur
propre dossier de données et un port libre : rien ne touche l'installation ni une instance déjà ouverte."""
import contextlib
import http.client
import io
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import __version__, appli, chemins  # noqa: E402
from tests.aide import attendre_serveur  # noqa: E402
from tests.test_depot import encode_multipart  # noqa: E402
from tests.test_settings import free_port, load_dashboard  # noqa: E402

ECRIRE_SECRETS = "from sources import common; [common.save_secret(n, v) for n, v in %r]"


def envoyer(port, methode, chemin, corps=None, entetes=None, delai=20):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=delai)
    try:
        c.request(methode, chemin, body=corps, headers=entetes or {})
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


def quitter(port):
    return envoyer(port, "POST", "/api/quit", b"{}", {"Origin": f"http://localhost:{port}"})


class EmpreinteTest(unittest.TestCase):
    def copie(self):
        d = tempfile.mkdtemp(prefix="amphi-code-")
        self.addCleanup(shutil.rmtree, d, True)
        shutil.copy(os.path.join(ROOT, "dashboard.py"), d)
        shutil.copytree(os.path.join(ROOT, "sources"), os.path.join(d, "sources"), ignore=shutil.ignore_patterns("__pycache__"))
        return d

    def test_meme_code_meme_empreinte_sans_le_dossier(self):
        self.assertEqual(appli.calculer_empreinte(self.copie()), appli.calculer_empreinte(self.copie()))
        self.assertRegex(appli.EMPREINTE, r"^\d+\.\d+\.\d+\+[0-9a-f]{16}$")

    def test_un_fichier_python_change_l_empreinte(self):
        for nom in ("dashboard.py", os.path.join("sources", "common.py"), os.path.join("sources", "nouveau.py")):
            with self.subTest(fichier=nom):
                d = self.copie()
                avant = appli.calculer_empreinte(d)
                with open(os.path.join(d, nom), "a", encoding="utf-8") as f:
                    f.write("\n# changement\n")
                self.assertNotEqual(appli.calculer_empreinte(d), avant)

    def test_ni_config_ni_page_ni_fins_de_ligne(self):
        d = self.copie()
        avant = appli.calculer_empreinte(d)
        with open(os.path.join(d, "config.py"), "w", encoding="utf-8") as f:
            f.write("LOGIN = 'eleve'\n")
        os.makedirs(os.path.join(d, "web"))
        with open(os.path.join(d, "web", "index.html"), "w", encoding="utf-8") as f:
            f.write("page")
        chemin = os.path.join(d, "dashboard.py")
        with open(chemin, "rb") as f:
            code = f.read()
        autre = code.replace(b"\r\n", b"\n") if b"\r\n" in code else code.replace(b"\n", b"\r\n")
        with open(chemin, "wb") as f:
            f.write(autre)
        self.assertEqual(appli.calculer_empreinte(d), avant)

    def test_exe_la_version_seule(self):
        with mock.patch.object(chemins, "gelee", return_value=True):
            self.assertEqual(appli.calculer_empreinte(), __version__)


class DepotEtArretTest(unittest.TestCase):
    """Vrai serveur (démo) dans ce processus : un dépôt en cours bloque l'arrêt, un arrêt accepté bloque les dépôts."""

    def setUp(self):
        self.d = load_dashboard()
        self.d.demo._STATE.clear()
        self.addCleanup(self.d.demo._STATE.clear)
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

    def deposer(self):
        corps, ctype = encode_multipart({"garder_existants": "1"}, [("fichiers", "a.pdf", b"%PDF-1")])
        return envoyer(self.port, "POST", "/api/assignments/0/draft", corps, {"Content-Type": ctype})

    def test_quit_refuse_pendant_un_depot_puis_accepte(self):
        entre, suite, resultat = threading.Event(), threading.Event(), []
        vrai = self.d.demo.save_draft

        def lent(*a):
            entre.set()
            self.assertTrue(suite.wait(10))
            return vrai(*a)

        self.addCleanup(suite.set)
        with mock.patch.object(self.d.demo, "save_draft", lent):
            depot = threading.Thread(target=lambda: resultat.append(self.deposer()))
            depot.start()
            self.assertTrue(entre.wait(10))
            st, corps = quitter(self.port)
            self.assertEqual((st, json.loads(corps)["code"]), (409, "depot_en_cours"))
            self.assertIn("dépôt de devoir est en cours", json.loads(corps)["error"])
            time.sleep(0.5)                                    # plus long que le délai avant l'arrêt
            self.assertTrue(self.fil.is_alive(), "l'instance tourne toujours")
            suite.set()
            depot.join(10)
        self.assertEqual(resultat[0][0], 200, "le dépôt va au bout")
        self.assertEqual(quitter(self.port)[0], 200)
        self.fil.join(5)
        self.assertFalse(self.fil.is_alive())

    def test_un_depot_refuse_ne_bloque_pas_l_arret(self):
        corps, ctype = encode_multipart({}, [("fichiers", "r.docx", b"x")])
        self.assertNotEqual(envoyer(self.port, "POST", "/api/assignments/2/draft", corps, {"Content-Type": ctype})[0], 200)
        self.assertEqual(quitter(self.port)[0], 200)

    def test_pas_de_depot_une_fois_l_arret_accepte(self):
        self.assertTrue(self.srv.garde.demander_arret())       # l'instant entre la réponse de /api/quit et l'arrêt
        with mock.patch.object(self.d.demo, "save_draft") as envoi:
            st, corps = self.deposer()
        self.assertEqual(st, 503)
        self.assertIn("rien n'a été envoyé", json.loads(corps)["error"])
        envoi.assert_not_called()

    def test_ctrl_c_attend_la_fin_du_depot(self):
        self.assertTrue(self.srv.garde.commencer_depot())
        sortie = io.StringIO()
        fil = threading.Thread(target=self.d._attendre_les_depots, args=(self.srv.garde,), daemon=True)
        console = contextlib.redirect_stdout(sortie)
        console.__enter__()
        self.addCleanup(console.__exit__, None, None, None)
        fil.start()
        fil.join(0.6)
        self.assertTrue(fil.is_alive(), "le dépôt n'est pas coupé")
        self.srv.garde.finir_depot()
        fil.join(5)
        self.assertFalse(fil.is_alive())
        self.assertIn("dépôt de devoir est en cours", sortie.getvalue())
        self.assertFalse(self.srv.garde.commencer_depot(), "l'arrêt est décidé : plus de nouveau dépôt")


class FausseInstance:
    """Un serveur qui note ce qu'il reçoit : une vieille instance (ping de la v0.1.1) ou un autre programme."""

    def __init__(self, test, ping, statut=200, reponse_quit=(200, {"ok": True})):
        recues = self.recues = []

        class H(BaseHTTPRequestHandler):
            def repondre(self, st, corps):
                corps = json.dumps(corps).encode()
                self.send_response(st)
                if st == 302:
                    self.send_header("Location", corps.decode().strip('"'))
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def do_GET(self):
                recues.append(("GET", self.path))
                self.repondre(statut, ping)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                recues.append(("POST", self.path))
                self.repondre(*reponse_quit)

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        test.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))

    def posts(self):
        return [r for r in self.recues if r[0] == "POST"]


class LancementTest(unittest.TestCase):
    """Vrais lancements, hors démo."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="amphi-relance-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.code = self.copier("code")
        self.donnees = os.path.join(self.d, "donnees")
        self.env = {**os.environ, chemins.VARIABLE: self.donnees, "PYTHONIOENCODING": "utf-8",
                    "TEMP": self.d, "TMP": self.d, "TMPDIR": self.d}
        self.port = free_port()

    def copier(self, nom, ajout=""):
        cible = os.path.join(self.d, nom)
        os.makedirs(cible)
        shutil.copy(os.path.join(ROOT, "dashboard.py"), cible)
        for dossier in ("sources", "web"):
            shutil.copytree(os.path.join(ROOT, dossier), os.path.join(cible, dossier), ignore=shutil.ignore_patterns("__pycache__"))
        if ajout:
            self.modifier(cible, ajout)
        return cible

    @staticmethod
    def modifier(code, ajout):
        with open(os.path.join(code, "sources", "common.py"), "a", encoding="utf-8") as f:
            f.write("\n" + ajout + "\n")

    def commande(self, code, port=None, *options):
        return [sys.executable, os.path.join(code, "dashboard.py"), "--no-browser", "--port", str(port or self.port), *options]

    def lancer(self, code, *options):
        proc = subprocess.Popen(self.commande(code, None, *options), env=self.env, cwd=self.d, text=True, encoding="utf-8",
                                errors="replace", stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(self.finir, proc)
        return proc

    @staticmethod
    def finir(proc):
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stderr.close()

    def essai(self, code, port=None, *options):
        return subprocess.run(self.commande(code, port, *options), env=self.env, cwd=self.d, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=40)

    def ping(self):
        return json.loads(envoyer(self.port, "GET", "/api/ping")[1])

    def attendre_empreinte(self, proc, voulue):
        fin = time.monotonic() + 20
        while time.monotonic() < fin and proc.poll() is None:
            try:
                if self.ping().get("empreinte") == voulue:
                    return
            except (OSError, ValueError, http.client.HTTPException):
                pass
            time.sleep(0.05)
        self.fail(f"la nouvelle instance n'a pas pris la place (code {proc.poll()})")

    def test_meme_empreinte_ouvre_l_existante(self):
        premier = self.lancer(self.code)
        attendre_serveur(premier, self.port)
        second = self.essai(self.code)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("tourne déjà", second.stdout)
        self.assertIsNone(premier.poll(), "la première continue")
        self.assertEqual(self.ping()["empreinte"], appli.EMPREINTE)

    def test_code_modifie_sur_place_remplace_et_garde_la_session(self):
        """Le cas du brief : le code change sur le disque (git pull) pendant que l'ancienne instance tourne."""
        secrets = [("moodle_token.json", {"token": "jeton-fictif"}), ("remember.json", {"login": "eleve", "prenom": "Alex", "mail": ""})]
        subprocess.run([sys.executable, "-c", ECRIRE_SECRETS % (secrets,)], env=self.env, cwd=self.code, check=True)
        premier = self.lancer(self.code)
        attendre_serveur(premier, self.port)
        self.assertTrue(json.loads(envoyer(self.port, "GET", "/api/me")[1])["loggedIn"])
        self.modifier(self.code, "# nouvelle version")
        self.assertEqual(self.ping()["empreinte"], appli.EMPREINTE, "l'empreinte est celle du code chargé, pas du disque")
        second = self.lancer(self.code)
        self.attendre_empreinte(second, appli.calculer_empreinte(self.code))
        self.assertEqual(premier.wait(10), 0, "l'ancienne s'est arrêtée d'elle-même")
        self.assertTrue(json.loads(envoyer(self.port, "GET", "/api/me")[1])["loggedIn"], "la session est gardée")
        for nom, _ in secrets:
            self.assertTrue(os.path.exists(os.path.join(self.donnees, nom)), nom)

    def test_sans_se_souvenir_la_session_est_oubliee_avant_de_rendre_le_port(self):
        """Sinon l'ancienne instance pourrait effacer une session que la nouvelle vient d'ouvrir."""
        d = load_dashboard()
        ordre = []
        srv = mock.Mock(server_close=lambda: ordre.append("port"))
        with mock.patch.object(d, "forget_unless_remembered", lambda: ordre.append("session")), mock.patch.object(d, "DEMO", False):
            d._fermer(srv)
        self.assertEqual(ordre, ["session", "port"])

    def test_empreinte_absente_demande_l_arret(self):
        """Une v0.1.1 : pas d'empreinte dans son ping. Elle s'arrête sur /api/quit, la nouvelle prend sa place."""
        ancien = self.copier("ancien")
        with open(os.path.join(ancien, "sources", "appli.py"), "a", encoding="utf-8") as f:
            f.write('\n\ndef ping():\n    return {"app": NOM, "version": "0.1.1"}\n')
        premier = self.lancer(ancien)
        attendre_serveur(premier, self.port)
        self.assertEqual(self.ping(), {"app": "Amphi Buddy", "version": "0.1.1"})
        second = self.lancer(self.code)
        self.attendre_empreinte(second, appli.EMPREINTE)
        self.assertEqual(premier.wait(10), 0)

    def test_autre_programme_jamais_de_demande_d_arret(self):
        for ping, statut in (({"app": "Autre chose"}, 200), ("page", 200), ({"app": "Amphi Buddy"}, 500)):
            with self.subTest(ping=ping, statut=statut):
                autre = FausseInstance(self, ping, statut)
                r = self.essai(self.code, autre.port)
                self.assertEqual(r.returncode, 1)
                self.assertIn("autre programme", r.stderr)
                self.assertEqual(autre.posts(), [])

    def test_une_redirection_vers_une_instance_reste_un_autre_programme(self):
        vraie = FausseInstance(self, {"app": "Amphi Buddy", "version": "0.1.1"})
        autre = FausseInstance(self, f"http://127.0.0.1:{vraie.port}/api/ping", 302)
        self.assertEqual(appli.sonder(autre.port), "autre")

    def test_la_demo_n_arrete_jamais_une_instance(self):
        ancienne = FausseInstance(self, {"app": "Amphi Buddy", "version": "0.1.1"})
        r = self.essai(self.code, ancienne.port, "--demo")
        self.assertEqual(r.returncode, 1)
        self.assertIn("tourne déjà", r.stderr)
        self.assertEqual(ancienne.posts(), [])

    def test_depot_en_cours_dans_l_ancienne(self):
        ancienne = FausseInstance(self, {"app": "Amphi Buddy", "version": "0.2.0", "empreinte": "autre"},
                                  reponse_quit=(409, {"error": "x", "code": "depot_en_cours"}))
        debut = time.monotonic()
        r = self.essai(self.code, ancienne.port)
        self.assertEqual(r.returncode, 1)
        self.assertIn("dépôt de devoir est en cours", r.stderr)
        self.assertLess(time.monotonic() - debut, 8, "on n'attend pas pour rien")
        self.assertEqual(ancienne.posts(), [("POST", "/api/quit")])

    def test_ancienne_qui_ne_s_arrete_pas(self):
        d = load_dashboard()
        for reponse in ((200, {"ok": True}), (403, "non")):
            with self.subTest(reponse=reponse):
                ancienne = FausseInstance(self, {"app": "Amphi Buddy", "version": "0.1.1"}, reponse_quit=reponse)
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit), \
                        mock.patch.object(d, "_fatal", side_effect=SystemExit) as fatal:
                    d._remplacer_instance(ancienne.port, delai=0.5)
                self.assertIn("Réglages", fatal.call_args[0][0])
                self.assertEqual(ancienne.posts(), [("POST", "/api/quit")], "une seule demande, jamais d'arrêt forcé")
        self.assertEqual(d.ATTENTE_ARRET, 10)

    def test_lancement_pendant_que_l_ancienne_se_ferme(self):
        """Port encore pris mais plus de réponse (la dernière demi-seconde d'une instance) : on réessaie avant de conclure."""
        mourante = socket.socket()
        mourante.bind(("127.0.0.1", self.port))
        mourante.listen(5)
        minuterie = threading.Timer(1.5, mourante.close)
        minuterie.start()
        self.addCleanup(lambda: (minuterie.join(), mourante.close()))
        self.attendre_empreinte(self.lancer(self.code), appli.EMPREINTE)

    def test_deux_relances_en_meme_temps(self):
        """Double-clic nerveux : l'autre lancement a déjà pris la place, on ouvre simplement sa page."""
        d = load_dashboard()
        nouvelle = FausseInstance(self, appli.ping())
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(d, "_ouvrir_instance_existante") as ouvrir:
            self.assertIsNone(d._remplacer_instance(nouvelle.port, delai=5))
        ouvrir.assert_called_once_with(nouvelle.port)


@unittest.skipUnless(shutil.which("node"), "Node absent : la logique du front n'est pas exécutée")
class PageTest(unittest.TestCase):
    PREAMBULE = """
        globalThis.document = { querySelector: () => ({ innerHTML: "", textContent: "", classList: { add() {} } }), addEventListener() {} };
        let reponse;
        globalThis.fetch = async () => reponse;
        const html = () => new Response("<html>404</html>", { status: 404, headers: { "Content-Type": "text/html;charset=utf-8" } });
        const json = () => new Response('{"error": "Dossier introuvable."}', { status: 404, headers: { "Content-Type": "application/json; charset=utf-8" } });
        const { on } = await import("./core/events.js");
        let avis = 0;
        on("mise-a-jour", () => { avis++; });
        const api = await import("./core/api.js");
        const echec = (p) => p.then(() => "aucune erreur", (e) => e.message);
    """
    MESSAGE = "Amphi Buddy a été mis à jour : quitte-le et relance-le."

    def node(self, script):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(os.path.join(ROOT, "web", "js"), d, dirs_exist_ok=True)
            for nom, texte in (("package.json", '{"type": "module"}'), ("t.mjs", self.PREAMBULE + script)):
                with open(os.path.join(d, nom), "w", encoding="utf-8") as f:
                    f.write(texte)
            res = subprocess.run(["node", "t.mjs"], cwd=d, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout)

    def test_404_d_un_vieux_serveur(self):
        r = self.node("""
            const dits = [];
            for (const appel of [() => api.api("/api/x"), () => api.postJSON("/api/x", {}), () => api.appel("/api/x"), () => api.refreshMe()]) {
              reponse = html(); dits.push(await echec(appel()));
            }
            console.log(JSON.stringify([dits, avis]));
        """)
        self.assertEqual(r, [[self.MESSAGE] * 4, 4])

    def test_404_voulu_garde_son_message(self):
        r = self.node("""
            reponse = json();
            console.log(JSON.stringify([await echec(api.postJSON("/api/reviser/ouvrir", {})), avis]));
        """)
        self.assertEqual(r, ["Dossier introuvable.", 0])

    def test_depot_404(self):
        r = self.node("""
            globalThis.XMLHttpRequest = class {
              upload = {}; open() {} setRequestHeader() {}
              getResponseHeader() { return "text/html;charset=utf-8"; }
              send() { this.status = 404; this.responseText = "<html>404</html>"; this.onload(); }
            };
            const { sendXhr } = await import("./features/depot/panel.js");
            console.log(JSON.stringify([await echec(sendXhr("/api/assignments/1/submit", "{}")), avis]));
        """)
        self.assertEqual(r, [self.MESSAGE, 1])

    def test_aucun_appel_ne_contourne_la_verification(self):
        directs = []
        for dossier, _, noms in os.walk(os.path.join(ROOT, "web", "js")):
            for nom in noms:
                with open(os.path.join(dossier, nom), encoding="utf-8") as f:
                    code = f.read()
                directs += [nom for _ in re.findall(r"\bfetch\(", code)]
                if re.search(r"\bappel\([`\"]", code) and nom != "api.js":
                    self.assertRegex(code, r"import \{[^}]*\bappel\b[^}]*\} from \"[./]*core/api\.js\"", nom)
        self.assertEqual(directs, ["api.js"], "tous les appels passent par appel() de core/api.js")

    def test_le_bandeau_a_un_bouton_quitter_et_n_apparait_qu_une_fois(self):
        r = self.node("""
            let pose = null, clic = null; const poses = [];
            document.querySelector = (s) => s === ".perime" ? pose : null;
            document.body = { insertAdjacentHTML: (_, h) => { poses.push(h); pose = { querySelector: () => ({ addEventListener: (_, f) => { clic = f; } }) }; } };
            const b = await import("./features/appli/bureau.js");
            b.avertirMiseAJour(); b.avertirMiseAJour();
            console.log(JSON.stringify([poses, clic === b.quitter]));
        """)
        self.assertEqual(len(r[0]), 1)
        self.assertIn(self.MESSAGE, r[0][0])
        self.assertRegex(r[0][0], r"<button[^>]*>Quitter</button>")
        self.assertTrue(r[1])


if __name__ == "__main__":
    unittest.main()
