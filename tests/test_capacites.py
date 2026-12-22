"""Ce que Moodle autorise : Moodle.capacites(), l'option --check-moodle et ce que la page montre.

Moodle est toujours faux (serveur local). Le diagnostic ne doit rien envoyer, rien écrire et rien dire de personnel."""
import base64
import contextlib
import getpass
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import common, demo, diagnostic  # noqa: E402
from sources.common import ServiceIndisponible  # noqa: E402
from sources.moodle import Moodle  # noqa: E402
from tests.aide import avec_config  # noqa: E402
from tests.test_depot import DepotBase, load_dashboard  # noqa: E402
from tests.test_pannes import servir  # noqa: E402
from tests.test_settings import free_port  # noqa: E402

AVEC_NODE = unittest.skipUnless(shutil.which("node"), "node absent")
SITE_INFO = "core_webservice_get_site_info"
SAUVER, RENDRE = "mod_assign_save_submission", "mod_assign_submit_for_grading"
OUI, NON, INCONNU = "autorise", "interdit", "inconnu"


def site(envoi=1, brouillon=True, remise=True):
    """Ce que core_webservice_get_site_info ajoute sur le service : uploadfiles et la liste des fonctions."""
    noms = [SITE_INFO, "mod_assign_get_assignments"] + [SAUVER] * brouillon + [RENDRE] * remise
    return {"uploadfiles": envoi, "functions": [{"name": n, "version": "2024100700"} for n in noms]}


def capacites(envoi=OUI, brouillon=OUI, remise=OUI):
    return {"envoi": envoi, "brouillon": brouillon, "remise": remise}


# ── 1. Moodle.capacites() ────────────────────────────────────
class CapacitesTest(DepotBase):
    def lues(self, infos):
        self.S["site"] = infos
        self.m._site = None
        return self.m.capacites()

    def test_tout_autorise(self):
        self.assertEqual(self.lues(site()), capacites())

    def test_envoi_interdit(self):
        self.assertEqual(self.lues(site(envoi=0)), capacites(envoi=NON))

    def test_brouillon_interdit(self):
        self.assertEqual(self.lues(site(brouillon=False)), capacites(brouillon=NON))

    def test_remise_interdite(self):
        self.assertEqual(self.lues(site(remise=False)), capacites(remise=NON))

    def test_informations_absentes(self):
        """Une information absente ou illisible vaut « inconnu », jamais « interdit »."""
        rien = capacites(INCONNU, INCONNU, INCONNU)
        for infos in ({}, {"uploadfiles": None, "functions": None}, {"uploadfiles": "", "functions": []},
                      {"uploadfiles": "?", "functions": "toutes"}, {"functions": [None, {}, {"version": "1"}]}):
            with self.subTest(infos):
                self.assertEqual(self.lues(infos), rien)
        self.assertEqual(self.lues({"uploadfiles": 0}), capacites(NON, INCONNU, INCONNU))        # chacune à part
        self.assertEqual(self.lues({"functions": site(remise=False)["functions"]}), capacites(INCONNU, OUI, NON))

    def test_nombre_ou_texte(self):
        for valeur, attendu in ((1, OUI), ("1", OUI), (True, OUI), (0, NON), ("0", NON), (False, NON)):
            self.assertEqual(self.lues(site(envoi=valeur))["envoi"], attendu, repr(valeur))

    def test_jointes_a_chaque_devoir_sans_requete_de_plus(self):
        self.S["site"] = site(remise=False)
        with mock.patch.object(self.m, "_actionable_assignments", return_value={5}):
            liste = self.m.assignments()
        self.assertEqual([a["depot"]["capacites"] for a in liste], [capacites(remise=NON)])
        self.assertEqual(self.m.depot_state(5)["depot"]["capacites"], capacites(remise=NON))
        self.assertEqual(self.call_names().count(SITE_INFO), 1)

    def test_une_panne_reste_une_panne(self):
        avec_config(self, MOODLE_URL=servir(self, lambda *a: (503, b"", [])), MOODLE_TOKEN="tok", COURS_MASQUES=[])
        with self.assertRaises(ServiceIndisponible):
            Moodle().capacites()


# ── 2. --check-moodle ────────────────────────────────────────
LOGIN, MDP, JETON, MORT = "zz123456", "Secret-du-CAS-42", "jetonvalide0123456789", "jetonmort9876543210"
PERSO = {"username": LOGIN, "firstname": "Prénomtest", "lastname": "Nomtest", "fullname": "Prénomtest Nomtest", "userid": 918273,
         "userpictureurl": "https://photo.exemple.fr/918273.jpg", "sitename": "Moodle de test"}
SECRETS = [LOGIN, MDP, JETON, MORT, "Prénomtest", "Nomtest", "918273", "motdepassefaux"]


class FauxSite:
    """Un Moodle et sa page de connexion, qui notent tout ce qu'on leur demande."""

    def __init__(self, test, infos=None, statut=200, erreur=None, mobile=True):
        self.infos, self.statut, self.erreur, self.mobile = infos if infos is not None else site(), statut, erreur, mobile
        self.demandes, self.fonctions, self.mots_de_passe = [], [], []
        self.base = servir(test, self.repondre)

    def repondre(self, methode, url, corps, entetes):
        self.demandes.append((methode, url.path))
        champs = {k: v[0] for k, v in urllib.parse.parse_qs(corps.decode("utf-8", "replace")).items()}
        if self.statut != 200:
            return self.statut, b"", []
        if url.path == "/webservice/rest/server.php":
            self.fonctions.append(champs.get("wsfunction"))
            return 200, json.dumps(self.api(champs)).encode(), []
        if url.path == "/admin/tool/mobile/launch.php" and self.mobile:
            jeton = base64.b64encode(f"site:::{JETON}:::prive".encode()).decode()
            return 302, b"", [("Location", f"moodlemobile://token={jeton}")]
        if url.path == "/login/cas" and methode == "POST":
            self.mots_de_passe.append(champs.get("password"))
            if (champs.get("username"), champs.get("password")) == (LOGIN, MDP):
                return 302, b"", [("Location", "/my/")]
        if url.path.startswith("/login/"):
            return 200, (b'<form method="post" action="/login/cas"><input type="text" name="username">'
                         b'<input type="password" name="password"></form>'), []
        return 200, b"<p>Accueil</p>", []

    def api(self, champs):
        if champs.get("wstoken") != JETON:
            return {"exception": "moodle_exception", "errorcode": "invalidtoken", "message": f"Jeton refusé pour {LOGIN}"}
        if self.erreur:
            return {"exception": "webservice_access_exception", "errorcode": self.erreur, "message": f"Refusé à Nomtest ({LOGIN})"}
        return {**PERSO, **self.infos}


class DiagnosticTest(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dossier, True)
        p = mock.patch.object(common, "CACHE_DIR", self.dossier)
        p.start()
        self.addCleanup(p.stop)
        self.questions = []

    def site(self, *a, jeton_manuel="", **k):
        self.faux = FauxSite(self, *a, **k)
        avec_config(self, MOODLE_URL=self.faux.base, MOODLE_TOKEN=jeton_manuel, COURS_MASQUES=[])

    def session(self, jeton=JETON, base=None, souvenir=True):
        fichiers = {"moodle_token.json": {"base": base or self.faux.base, "token": jeton, "date": 1},
                    "outlook_token.json": {"refresh_token": "jeton-outlook"}, "assign_status.json": {}}
        if souvenir:
            fichiers["remember.json"] = {"login": LOGIN, "prenom": "Prénomtest", "mail": f"{LOGIN}@exemple.fr"}
        for nom, contenu in fichiers.items():
            with open(os.path.join(self.dossier, nom), "w", encoding="utf-8") as f:
                json.dump(contenu, f)

    def disque(self):
        out = {}
        for nom in sorted(os.listdir(self.dossier)):
            chemin = os.path.join(self.dossier, nom)
            with open(chemin, "rb") as f:
                out[nom] = (f.read(), os.stat(chemin).st_mtime_ns)
        return out

    def lancer(self, *reponses):
        """Lance le diagnostic ; `reponses` : ce qu'on tape. Vérifie à chaque fois : lecture seule, disque intact, rien de
        personnel dans la sortie."""
        restantes, avant = list(reponses), self.disque()

        def demander(question):
            self.questions.append(question)
            reponse = restantes.pop(0)
            if isinstance(reponse, BaseException):
                raise reponse
            return reponse
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = diagnostic.lancer(demander=demander)
        self.assertEqual(restantes, [], "question jamais posée")
        self.assertEqual(self.disque(), avant)
        self.assertLessEqual(set(self.faux.fonctions), {SITE_INFO})
        self.assertNotIn("/webservice/upload.php", [chemin for _, chemin in self.faux.demandes])
        texte = out.getvalue() + err.getvalue() + "".join(self.questions)
        for secret in SECRETS:
            self.assertNotIn(secret.lower(), texte.lower())
        self.assertNotIn("Traceback", texte)
        self.assertEqual(err.getvalue(), "")
        return code, out.getvalue()

    # Session enregistrée
    def test_session_enregistree_tout_autorise(self):
        self.site()
        self.session()
        code, texte = self.lancer()
        self.assertEqual(code, 0)
        self.assertRegex(texte, r"Envoyer des fichiers +oui +uploadfiles\n")
        self.assertRegex(texte, rf"Enregistrer un brouillon +oui +{SAUVER}\n")
        self.assertRegex(texte, rf"Rendre définitivement +oui +{RENDRE}\n")
        self.assertIn("du brouillon à la remise définitive", texte)
        self.assertIn("127.0.0.1", texte)
        self.assertEqual((self.questions, self.faux.fonctions, self.faux.mots_de_passe), ([], [SITE_INFO], []))

    def test_chaque_refus_et_l_inconnu(self):
        cas = [(site(envoi=0), r"fichiers +non", "se fait sur Moodle"), (site(brouillon=False), r"brouillon +non", "se fait sur Moodle"),
               (site(remise=False), r"définitivement +non", "puis le rendre définitivement sur Moodle"),
               ({}, r"fichiers +inconnu.*\n.*brouillon +inconnu.*\n.*définitivement +inconnu", "Moodle ne dit pas tout")]
        for infos, ligne, conclusion in cas:
            with self.subTest(conclusion):
                self.site(infos)
                self.session()
                code, texte = self.lancer()
                self.assertEqual(code, 0)
                self.assertRegex(texte, ligne)
                self.assertIn(conclusion, texte)

    def test_jeton_manuel(self):
        self.site(jeton_manuel=JETON)
        self.assertEqual(self.lancer()[0], 0)
        self.site(jeton_manuel=MORT)
        code, texte = self.lancer()                  # un mot de passe n'y changerait rien : pas de question
        self.assertEqual(code, 1)
        self.assertIn("MOODLE_TOKEN", texte)

    def test_jeton_refuse_juste_apres_la_connexion(self):
        self.site()
        with mock.patch.object(Moodle, "_token_via_sso", return_value=MORT):
            code, texte = self.lancer(LOGIN, MDP)
        self.assertEqual(code, 1)
        self.assertIn("invalidtoken", texte)
        self.assertNotIn("MOODLE_TOKEN", texte)      # il n'y en a pas : le message parlerait dans le vide

    # Mot de passe
    def test_sans_session_demande_l_identifiant_et_le_mot_de_passe(self):
        self.site()
        code, texte = self.lancer(LOGIN, MDP)
        self.assertEqual((code, len(self.questions), self.faux.mots_de_passe), (0, 2, [MDP]))
        self.assertRegex(texte, r"fichiers +oui")
        self.assertEqual(os.listdir(self.dossier), [])

    def test_jeton_mort_ne_demande_que_le_mot_de_passe(self):
        """Le jeton refusé reste sur le disque : sans lui, le prochain lancement effacerait aussi la session Outlook."""
        self.site()
        self.session(jeton=MORT)
        self.assertEqual(self.lancer(MDP)[0], 0)
        self.assertEqual(len(self.questions), 1)

    def test_jeton_d_un_autre_moodle_pas_envoye(self):
        self.site()
        self.session(base="https://autre.exemple.fr", souvenir=False)
        self.assertEqual(self.lancer(LOGIN, MDP)[0], 0)
        self.assertEqual(self.faux.fonctions, [SITE_INFO])

    def test_mot_de_passe_refuse_un_seul_essai(self):
        self.site()
        code, texte = self.lancer(LOGIN, "motdepassefaux")
        self.assertEqual((code, self.faux.mots_de_passe, self.faux.fonctions), (1, ["motdepassefaux"], []))
        self.assertIn("vérifie ton identifiant et ton mot de passe", texte)

    def test_rien_tape_ou_ctrl_c(self):
        for reponses in ([""], [LOGIN, ""], [KeyboardInterrupt()], [LOGIN, EOFError()]):
            with self.subTest(reponses):
                self.site()
                code, texte = self.lancer(*reponses)
                self.assertEqual((code, self.faux.demandes), (1, []))
                self.assertIn("annulé", texte)

    # Moodle ne répond pas comme prévu
    def test_panne_ne_demande_rien(self):
        self.site(statut=503)
        self.session()
        code, texte = self.lancer()
        self.assertEqual((code, self.questions), (1, []))
        self.assertIn("indisponible (erreur 503)", texte)

    def test_refus_de_moodle_sans_recopier_son_message(self):
        self.site(erreur="accessexception")
        self.session()
        code, texte = self.lancer()
        self.assertEqual(code, 1)
        self.assertIn("accessexception", texte)
        self.site(erreur=f"erreur de {LOGIN}")       # un code inattendu n'est pas recopié
        self.session()
        self.assertEqual(self.lancer()[0], 1)

    def test_service_mobile_desactive(self):
        self.site(mobile=False)
        code, texte = self.lancer(LOGIN, MDP)
        self.assertEqual(code, 1)
        self.assertIn("service mobile", texte)

    def test_erreur_inattendue(self):
        self.site()
        self.session()
        with mock.patch.object(Moodle, "capacites", side_effect=KeyError(LOGIN)):
            code, texte = self.lancer()
        self.assertEqual(code, 1)
        self.assertIn("KeyError", texte)


class SaisieTest(unittest.TestCase):
    """La saisie ne s'affiche jamais : si le terminal ne sait pas la cacher, on ne demande rien."""

    def demander(self, tty, **patch):
        with mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: tty)), mock.patch.object(getpass, "getpass", **patch):
            return diagnostic.saisir("Mot de passe : ")

    def test_saisie_masquee(self):
        self.assertEqual(self.demander(True, return_value="x"), "x")

    def test_sans_terminal(self):
        with self.assertRaisesRegex(diagnostic.SaisieImpossible, "PowerShell"):
            self.demander(False, side_effect=AssertionError)
        with mock.patch.object(sys, "stdin", None), self.assertRaises(diagnostic.SaisieImpossible):
            diagnostic.saisir("Mot de passe : ")

    def test_terminal_qui_afficherait_la_saisie(self):
        import warnings

        def bavard(_question):
            warnings.warn("Can not control echo on the terminal.", getpass.GetPassWarning)
            raise AssertionError("la saisie se serait affichée")
        with self.assertRaises(diagnostic.SaisieImpossible):
            self.demander(True, side_effect=bavard)


class LancementTest(unittest.TestCase):
    """Le vrai programme, dans une copie du projet : jamais le config.py ni le dossier de données de l'utilisateur."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        shutil.copytree(os.path.join(ROOT, "sources"), os.path.join(self.d, "sources"), ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(os.path.join(ROOT, "dashboard.py"), self.d)
        self.donnees = os.path.join(self.d, "Nomtest", "donnees")       # comme C:\Users\<nom>\… : ne doit pas apparaître

    def lancer(self, *args):
        env = {**os.environ, "AMPHI_BUDDY_DATA": self.donnees, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
        commande = [sys.executable, "dashboard.py", "--check-moodle", "--no-browser", "--port", str(free_port()), *args]
        r = subprocess.run(commande, cwd=self.d, env=env, input="", capture_output=True, encoding="utf-8", timeout=30)
        for secret in (*SECRETS, self.d):
            self.assertNotIn(secret, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout

    def test_diagnostic_puis_arret(self):
        faux = FauxSite(self, site(remise=False))
        with open(os.path.join(self.d, "config.py"), "w", encoding="utf-8") as f:
            f.write(f"MOODLE_URL = {faux.base!r}\n")
        os.makedirs(self.donnees)
        os.makedirs(os.path.join(self.d, ".cache"))                     # ancienne installation : laissée telle quelle
        for chemin, contenu in ((os.path.join(self.donnees, "moodle_token.json"), {"base": faux.base, "token": JETON}),
                                (os.path.join(self.d, ".cache", "remember.json"), {"login": LOGIN})):
            with open(chemin, "w", encoding="utf-8") as f:
                json.dump(contenu, f)
        code, texte = self.lancer("--verbose")
        self.assertEqual(code, 0, texte)
        self.assertRegex(texte, r"définitivement +non")
        self.assertEqual((faux.demandes, faux.fonctions), ([("POST", "/webservice/rest/server.php")], [SITE_INFO]))
        self.assertEqual(os.listdir(self.donnees), ["moodle_token.json"])           # ni journal, ni réglages, ni migration
        self.assertEqual(os.listdir(os.path.join(self.d, ".cache")), ["remember.json"])

    def test_sans_session_ni_terminal(self):
        code, texte = self.lancer()
        self.assertEqual(code, 1)
        self.assertIn("terminal", texte)
        self.assertFalse(os.path.exists(self.donnees))

    def test_erreur_de_demarrage_dite_dans_le_terminal(self):
        with open(os.path.join(self.d, "config.py"), "w", encoding="utf-8") as f:
            f.write("MOODLE_URL = \n")
        code, texte = self.lancer()
        self.assertEqual(code, 1)
        self.assertIn("config.py", texte)
        code, texte = self.lancer("--demo", "--interdit", "tout")
        self.assertEqual(code, 1)
        self.assertIn("envoi, brouillon ou remise", texte)

    def test_en_demo(self):
        code, texte = self.lancer("--demo", "--interdit", "remise")
        self.assertEqual(code, 0)
        self.assertIn("démo", texte)
        self.assertRegex(texte, r"brouillon +oui")
        self.assertRegex(texte, r"définitivement +non")


# ── 3. Démo ──────────────────────────────────────────────────
class DemoTest(unittest.TestCase):
    def test_ce_que_la_demo_interdit(self):
        self.assertEqual(demo.lire_interdits(["--demo"]), {})
        self.assertEqual(demo.lire_interdits(["--interdit", "envoi"]), {"envoi": NON})
        self.assertEqual(demo.lire_interdits(["--interdit=brouillon,remise"]), {"brouillon": NON, "remise": NON})
        for faux in (["--interdit"], ["--interdit", "tout"]):
            with self.assertRaises(ValueError):
                demo.lire_interdits(faux)

    def test_jointes_aux_devoirs(self):
        self.addCleanup(demo.INTERDITS.clear)
        self.assertEqual({json.dumps(a["depot"]["capacites"]) for a in demo.assignments()}, {json.dumps(capacites())})
        demo.INTERDITS.update(remise=NON)
        self.assertEqual(demo.depot_state(1)["depot"]["capacites"], capacites(remise=NON))

    def test_options_de_dashboard(self):
        d = load_dashboard()
        self.assertIn("--check-moodle", d.__doc__)


# ── 4. Page ──────────────────────────────────────────────────
@AVEC_NODE
class PageTest(unittest.TestCase):
    PREAMBULE = """
        globalThis.document = { querySelector: () => null, addEventListener() {} };
        const { actionDevoir, depotInterdit, remiseInterdite } = await import("./core/devoirs.js");
        const { dueRow, disableDepot } = await import("./components/due.js");
        const { actionsDepot, apresBrouillon } = await import("./features/depot/actions.js");
        const cap = (envoi, brouillon, remise) => ({ envoi, brouillon, remise });
        const O = "autorise", N = "interdit", I = "inconnu";
        const devoir = (capacites, depot = {}, autre = {}) => ({ id: 1, name: "TP", course: "R3.01", courseShort: "R3.01",
          due: Date.now() / 1000 + 86400, url: "https://m.test/voir", submitUrl: "https://m.test/deposer", status: "a_rendre", ...autre,
          depot: { fichiers: true, ouvert: true, raison_fermeture: "", remise_requise: true, statut: "nouveau", fichiers_actuels: [], capacites, ...depot } });
        const TOUT = cap(O, O, O), CAS = [TOUT, cap(N, O, O), cap(O, N, O), cap(O, O, N), cap(I, I, I), undefined];
    """

    def node(self, script):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(os.path.join(ROOT, "web", "js"), d, dirs_exist_ok=True)
            for nom, texte in (("package.json", '{"type": "module"}'), ("t.mjs", self.PREAMBULE + script)):
                with open(os.path.join(d, nom), "w", encoding="utf-8") as f:
                    f.write(texte)
            res = subprocess.run(["node", "t.mjs"], cwd=d, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout)

    def test_action_selon_ce_que_moodle_autorise(self):
        r = self.node("""console.log(JSON.stringify([CAS.map((c) => actionDevoir(devoir(c), false)),
          CAS.map((c) => actionDevoir(devoir(c), true)),
          actionDevoir(devoir(cap(N, N, N), { ouvert: false }), false),
          actionDevoir(devoir(cap(N, O, O), { fichiers: false }), false), actionDevoir(devoir(TOUT, { fichiers: false }), false),
          actionDevoir(devoir(cap(N, N, N), {}, { status: "rendu" }), false)]));""")
        self.assertEqual(r[0], ["panneau", "interdit", "interdit", "panneau", "panneau", "panneau"])
        # après un vrai refus : comme avant, sauf quand Moodle l'annonce lui-même
        self.assertEqual(r[1], ["moodle", "interdit", "interdit", "moodle", "moodle", "moodle"])
        self.assertEqual(r[2:], ["ferme", "interdit", "moodle", "rendu"])      # texte seul : aligné sur les autres devoirs

    def test_ligne_de_devoir(self):
        lignes = self.node("console.log(JSON.stringify(CAS.map((c) => dueRow(devoir(c)))));")
        for ligne in lignes[1:3]:                    # envoi ou brouillon interdit
            self.assertNotIn("Déposer", ligne)
            self.assertNotIn("data-depot", ligne)
            self.assertIn("Moodle n'autorise pas le dépôt depuis Amphi Buddy.", ligne.replace("&#39;", "'"))
            self.assertRegex(ligne, r'<a class="btn hot" href="https://m\.test/voir"[^>]*>.*Rendre sur Moodle</a>')
        for ligne in (lignes[0], *lignes[3:]):       # remise interdite, inconnu, absent : « Déposer » ouvre le panneau
            self.assertIn('data-depot="1"', ligne)
            self.assertNotIn("n'autorise pas", ligne.replace("&#39;", "'"))

    def test_boutons_du_panneau(self):
        r = self.node("""
            const st = (c, depot, reste) => ({ a: devoir(c), depot: devoir(c, depot).depot, staged: [], busy: false, ...reste });
            const pret = { statut: "brouillon" };
            console.log(JSON.stringify([TOUT, cap(I, I, I), undefined].map((c) => actionsDepot(st(c, pret))).concat([
              actionsDepot(st(cap(O, O, N), pret)), actionsDepot(st(cap(O, O, N), {})), actionsDepot(st(cap(O, O, N), pret, { staged: [{}] })),
              actionsDepot(st(cap(O, O, N), { remise_requise: false }, { staged: [{}] })), actionsDepot(st(cap(N, O, O), pret, { staged: [{}] }))])));""")
        for actions in r[:3]:                        # autorisé, inconnu, absent : les deux boutons d'avant
            self.assertEqual(actions["note"], "")
            self.assertRegex(actions["boutons"], r'data-act="save"[^>]*>Enregistrer le brouillon<[\s\S]*data-act="review"[^>]*>Rendre définitivement<')
        pret, vide, en_attente, direct, interdit = r[3:]
        self.assertIn("la remise définitive depuis Amphi Buddy", pret["note"])
        for actions in (pret, vide, en_attente):     # remise interdite : le brouillon reste, la remise renvoie vers Moodle
            self.assertIn('data-act="save"', actions["boutons"])
            self.assertNotIn("data-act=\"review\"", actions["boutons"])
        self.assertRegex(pret["boutons"], r'<a class="btn" id="dp-moodle" href="https://m\.test/voir"[^>]*>.*Rendre sur Moodle</a>')
        for actions in (vide, en_attente):           # rien à rendre sur Moodle tant que le brouillon n'est pas enregistré
            self.assertRegex(actions["boutons"], r"<button[^>]* disabled[^>]*>.*Rendre sur Moodle</button>")
        self.assertIn('data-act="review">Déposer<', direct["boutons"])      # sans étape de remise, rien ne change
        self.assertEqual(direct["note"], "")
        self.assertNotIn("data-act", interdit["boutons"])
        self.assertIn("n'autorise pas le dépôt", interdit["note"].replace("&#39;", "'"))

    def test_message_apres_le_brouillon(self):
        r = self.node("""console.log(JSON.stringify([apresBrouillon(devoir(TOUT).depot), apresBrouillon(devoir(undefined).depot),
          apresBrouillon(devoir(cap(O, O, N)).depot)]));""")
        self.assertEqual(r[:2], ["Tu peux encore le modifier ou le rendre définitivement."] * 2)
        self.assertIn("pas encore rendu", r[2])
        self.assertIn("Moodle", r[2])


if __name__ == "__main__":
    unittest.main()
