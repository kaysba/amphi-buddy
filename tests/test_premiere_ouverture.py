"""Première ouverture et facilité d'usage : devoirs de l'accueil, lien ADE collé, dépôt interrompu, retour Outlook,
messages qui disent quoi faire.

La logique du front sans import (core/devoirs.js, core/ade.js, features/depot/reprise.js) est exécutée telle quelle
sous Node. Ce qui touche à la page elle-même n'est vérifié ici que par la structure des fichiers."""
import http.client
import imaplib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
JS = os.path.join(ROOT, "web", "js")

from sources import ade, defaults, journal, moodle, outlook  # noqa: E402
from sources.common import SourceError  # noqa: E402
from tests.aide import avec_config  # noqa: E402
from tests.test_settings import load_dashboard  # noqa: E402


def lire(*chemin):
    with open(os.path.join(JS, *chemin), encoding="utf-8") as f:
        return f.read()


def node(test, module, script):
    """Exécute `script` (module ES) à côté d'une copie de web/js/<module>, et renvoie son JSON."""
    with tempfile.TemporaryDirectory() as d:
        nom = os.path.basename(module)[:-3] + ".mjs"
        with open(os.path.join(d, nom), "w", encoding="utf-8") as f:
            f.write(lire(*module.split("/")))
        with open(os.path.join(d, "t.mjs"), "w", encoding="utf-8") as f:
            f.write(script)
        res = subprocess.run(["node", "t.mjs"], cwd=d, capture_output=True, encoding="utf-8", timeout=30)
        test.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)


AVEC_NODE = unittest.skipUnless(shutil.which("node"), "Node absent : la logique du front n'est pas exécutée")

NOW, H, J = 1_000_000_000, 3600, 86400


def devoir(nom, delai, ouvert=True, fichiers=True, statut="a_rendre", depot=True):
    return {"name": nom, "due": NOW + delai if delai else 0, "status": statut,
            "depot": {"ouvert": ouvert, "fichiers": fichiers} if depot else None}


@AVEC_NODE
class DevoirsDeLAccueilTest(unittest.TestCase):
    def accueil(self, liste):
        return node(self, "core/devoirs.js", f"""
            import {{ pourAccueil }} from "./devoirs.mjs";
            const r = pourAccueil({json.dumps(liste)}, {NOW});
            console.log(JSON.stringify([r.visibles.map((a) => a.name), r.retardsCaches]));""")

    def test_le_rendu_de_ce_soir_passe_devant_trois_retards(self):
        liste = [devoir("vieux", -30 * J), devoir("r3j", -3 * J), devoir("r2j", -2 * J), devoir("r1j", -J),
                 devoir("ferme", -2 * H, ouvert=False), devoir("loin", 12 * J), devoir("ce_soir", 10 * H),
                 devoir("rendu", H, statut="rendu"), devoir("sans_date", 0)]
        # à venir d'abord, puis les retards encore déposables, le plus récent en tête ; au-delà de 7 jours, rien
        self.assertEqual(self.accueil(liste), [["ce_soir", "loin", "r1j"], 3])

    def test_sans_rien_a_venir_les_retards_ouverts_s_affichent(self):
        liste = [devoir("r3j", -3 * J), devoir("r1j", -J), devoir("ferme", -H, ouvert=False), devoir("r2j", -2 * J)]
        self.assertEqual(self.accueil(liste), [["r1j", "r2j", "r3j"], 1])

    def test_un_retard_sans_information_de_depot_reste_visible(self):
        self.assertEqual(self.accueil([devoir("moodle", -J, depot=False)]), [["moodle"], 0])

    def test_action_proposee_pour_un_devoir(self):
        cas = [(devoir("a", H, statut="rendu"), False), (devoir("b", H), False), (devoir("c", -H, ouvert=False), False),
               (devoir("d", -H, ouvert=False), True), (devoir("e", H), True), (devoir("f", H, depot=False), False),
               (devoir("g", H, fichiers=False), False)]
        r = node(self, "core/devoirs.js", f"""
            import {{ actionDevoir }} from "./devoirs.mjs";
            console.log(JSON.stringify({json.dumps(cas)}.map(([a, off]) => actionDevoir(a, off))));""")
        self.assertEqual(r, ["rendu", "panneau", "ferme", "ferme", "moodle", "moodle", "moodle"])


@AVEC_NODE
class LienAdeColleTest(unittest.TestCase):
    LIEN = "https://edtweb.exemple.fr/jsp/custom/modules/plannings/anonymous_cal.jsp?data=abc123&firstDate=2026-09-01"

    def test_seul_un_lien_d_export_est_repris(self):
        textes = [self.LIEN, f"  {self.LIEN}\n", f"Voici mon lien : {self.LIEN} merci",
                  "https://edtweb.exemple.fr/direct/index.jsp?data=abc", self.LIEN.replace("https", "http"),
                  "mon mot de passe", "", None]
        r = node(self, "core/ade.js", f"""
            import {{ lienAde }} from "./ade.mjs";
            console.log(JSON.stringify({json.dumps(textes)}.map((t) => lienAde(t))));""")
        self.assertEqual(r, [self.LIEN] * 3 + [""] * 5)


@AVEC_NODE
class DepotInterrompuTest(unittest.TestCase):
    def scenario(self, corps):
        return node(self, "features/depot/reprise.js", f"""
            import {{ mettreDeCote, fichiersGardes, reprendre }} from "./reprise.mjs";
            const out = [];
            {corps}
            console.log(JSON.stringify(out));""")

    def test_les_fichiers_reviennent_une_seule_fois_au_meme_compte(self):
        r = self.scenario("""
            out.push(fichiersGardes());
            mettreDeCote({ id: 7, staged: ["tp.pdf"], login: "ab123456" });
            out.push(fichiersGardes());
            out.push(reprendre("AB123456 ")?.id ?? null);
            out.push(reprendre("ab123456"), fichiersGardes());""")
        self.assertEqual(r, [False, True, 7, None, False])

    def test_un_autre_compte_ne_voit_jamais_les_fichiers(self):
        r = self.scenario("""
            mettreDeCote({ id: 7, staged: ["tp.pdf"], login: "ab123456" });
            out.push(reprendre("cd654321"), reprendre("ab123456"), fichiersGardes());""")
        self.assertEqual(r, [None, None, False])


class StructureDuFrontTest(unittest.TestCase):
    def test_se_souvenir_de_moi_coche_par_defaut(self):
        src = lire("views", "login.js")
        self.assertIn('<input name="remember" type="checkbox" checked>', src)
        self.assertIn("ordinateur partagé", src)

    def test_l_assistant_ne_demande_plus_outlook(self):
        src = lire("views", "setup.js")
        self.assertNotIn("mailConnect", src)
        self.assertIn("autresEtablissements", src)     # le choix n'est proposé que s'il y en a un

    def test_les_notes_viennent_apres_la_journee_dans_la_page(self):
        src = lire("views", "home.js")
        self.assertLess(src.index('class="home-body"'), src.index('class="notes-col"'))

    def test_rien_ne_se_rafraichit_sur_l_ecran_de_connexion(self):
        """badges() sur un écran verrouillé recevait « non connecté » et réaffichait le formulaire, vidé, chaque minute."""
        src = lire("main.js")
        self.assertIn('const verrouille = () => document.body.classList.contains("locked");', src)
        corps = src.split("function badges() {", 1)[1]
        self.assertIn("if (verrouille()) return;", corps.split("assignments()", 1)[0])
        self.assertIn("if (document.hidden || verrouille()) return;", src)


# ── Outlook : retour direct, secours, refus ──────────────────
def parametres(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


class OutlookTest(unittest.TestCase):
    def setUp(self):
        avec_config(self)
        self.o = outlook.Outlook(lambda: "camille.martin@etu.exemple.fr")

    def retour(self, demande, **champs):
        champs.setdefault("state", parametres(demande)["state"])
        return f"{parametres(demande)['redirect_uri']}?{urllib.parse.urlencode(champs)}"

    def echanger(self, demandes_et_adresses, reponse=None):
        reponse = reponse or {"access_token": "A", "refresh_token": "R", "expires_in": 3600}
        with mock.patch.object(outlook, "http_post_json", return_value=reponse) as post, \
                mock.patch.object(outlook, "save_secret"), mock.patch.object(outlook, "load_secret", return_value=None):
            for adresse in demandes_et_adresses:
                self.o.finish_auth(adresse)
        return post

    def refus(self, adresse, reponse=None):
        with self.assertRaises(outlook.RefusOutlook) as cm:
            self.echanger([adresse], reponse)
        return cm.exception

    def test_retour_direct_vers_l_appli_avec_les_reglages_par_defaut(self):
        self.assertTrue(self.o.loopback_possible())
        self.assertEqual(parametres(self.o.auth_url(8765))["redirect_uri"], "http://localhost:8765/")

    def test_sans_port_on_revient_au_collage(self):
        self.assertEqual(parametres(self.o.auth_url())["redirect_uri"], defaults.DEFAULTS["MS_REDIRECT_URI"])

    def test_un_config_py_qui_recopie_les_valeurs_par_defaut_garde_le_retour_direct(self):
        avec_config(self, MS_CLIENT_ID=defaults.DEFAULTS["MS_CLIENT_ID"], MS_REDIRECT_URI=defaults.DEFAULTS["MS_REDIRECT_URI"])
        self.assertTrue(self.o.loopback_possible())

    def test_une_application_personnelle_garde_son_adresse_de_retour(self):
        for options, attendu in (({"MS_CLIENT_ID": "mon-appli"}, defaults.DEFAULTS["MS_REDIRECT_URI"]),
                                 ({"MS_REDIRECT_URI": "https://exemple.test/retour"}, "https://exemple.test/retour")):
            with self.subTest(options=options):
                avec_config(self, **options)
                self.assertFalse(self.o.loopback_possible())
                self.assertEqual(parametres(self.o.auth_url(8765))["redirect_uri"], attendu)

    def test_le_nom_thunderbird_n_est_annonce_que_pour_l_identifiant_par_defaut(self):
        self.assertTrue(self.o.client_est_thunderbird())
        avec_config(self, MS_CLIENT_ID="mon-appli")
        self.assertFalse(self.o.client_est_thunderbird())

    def test_l_echange_reprend_l_adresse_de_retour_de_la_demande(self):
        demande = self.o.auth_url(8765)
        post = self.echanger([self.retour(demande, code="C")])
        self.assertEqual(post.call_args.args[1]["redirect_uri"], "http://localhost:8765/")

    def test_une_deuxieme_demande_n_invalide_pas_la_premiere(self):
        premiere, seconde = self.o.auth_url(8765), self.o.auth_url()
        self.echanger([self.retour(premiere, code="C"), self.retour(seconde, code="D")])

    def test_un_state_inconnu_ne_jette_pas_la_demande_en_cours(self):
        demande = self.o.auth_url(8765)
        self.assertEqual(self.refus(self.retour(demande, code="C", state="faux")).refus, "expire")
        self.echanger([self.retour(demande, code="C")])

    def test_un_state_ne_sert_qu_une_fois(self):
        demande = self.o.auth_url(8765)
        self.echanger([self.retour(demande, code="C")])
        self.assertEqual(self.refus(self.retour(demande, code="C")).refus, "expire")

    def test_les_refus_sont_classes(self):
        for erreur, description, attendu in (
                ("access_denied", "AADSTS65004: User declined to consent", "annule"),
                ("access_denied", "", "annule"),
                ("consent_required", "AADSTS65001: not consented", "annule"),
                ("access_denied", "AADSTS90094: admin consent required", "admin"),
                ("invalid_request", "AADSTS50020: user does not exist in tenant", "compte"),
                ("server_error", "autre chose", "echec")):
            with self.subTest(description=description, erreur=erreur):
                self.assertEqual(outlook.classer_refus(erreur, description), attendu)

    def test_le_texte_de_microsoft_n_est_jamais_recopie(self):
        demande = self.o.auth_url(8765)
        e = self.refus(self.retour(demande, error="access_denied", error_description="<script>alert(1)</script>"))
        self.assertEqual(str(e), outlook.REFUS["annule"])

    def test_echec_de_l_echange_le_code_microsoft_sans_l_adresse(self):
        demande = self.o.auth_url(8765)
        e = self.refus(self.retour(demande, code="C"),
                       {"error": "invalid_grant", "error_description": "AADSTS70008: jane.doe@etu.exemple.fr expired"})
        self.assertEqual(e.refus, "echec")
        self.assertIn("AADSTS70008", str(e))
        self.assertNotIn("jane.doe", str(e))

    def test_adresse_collee_incomplete(self):
        self.o.auth_url()
        with self.assertRaisesRegex(SourceError, "copie toute l'adresse"):
            self.o.finish_auth("https://localhost/")

    def test_le_journal_masque_l_adresse_de_retour(self):
        ligne = journal.masquer("GET /?code=SECRETCODE&state=SECRETSTATE HTTP/1.1")
        self.assertNotIn("SECRETCODE", ligne)
        self.assertNotIn("SECRETSTATE", ligne)


class RetourOutlookTest(unittest.TestCase):
    """Vrai serveur du dashboard (démo) : Microsoft renvoie vers « / » avec code et state."""

    def setUp(self):
        self.d = load_dashboard()
        self.srv = self.d.Serveur(("127.0.0.1", 0), self.d.Handler)
        self.port = self.srv.server_address[1]
        fil = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()
        port, mail = self.d.PORT_ACTUEL[0], self.d.DEMO_STATE["mail"]
        self.d.PORT_ACTUEL[0] = self.port
        self.d.DEMO_STATE["mail"] = False

        def arreter():
            self.srv.shutdown()
            fil.join(5)
            self.srv.server_close()
            self.d.PORT_ACTUEL[0], self.d.DEMO_STATE["mail"] = port, mail
        self.addCleanup(arreter)

    def get(self, chemin, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", chemin, headers={"Host": host} if host else {})
        r = c.getresponse()
        corps = r.read().decode("utf-8")
        c.close()
        return r.status, r.getheader("Location"), corps

    def demande(self):
        """Chemin que la page de Microsoft rappellerait (en démo, l'adresse renvoyée le fait directement)."""
        url = json.loads(self.get("/api/mail/auth-url")[2])["url"]
        parts = urllib.parse.urlsplit(url)
        self.assertEqual((parts.scheme, parts.netloc, parts.path), ("http", f"localhost:{self.port}", "/"))
        return f"/?{parts.query}"

    def test_retour_reussi(self):
        st, ou, _ = self.get(self.demande())
        self.assertEqual((st, ou), (303, "/?outlook=ok#/mails"))
        self.assertTrue(self.d.DEMO_STATE["mail"])

    def test_state_inconnu(self):
        bonne = self.demande()
        self.assertEqual(self.get("/?code=x&state=faux")[:2], (303, "/?outlook=expire#/mails"))
        self.assertFalse(self.d.DEMO_STATE["mail"])
        self.assertEqual(self.get(bonne)[1], "/?outlook=ok#/mails")   # la demande en cours a survécu

    def test_refus_sans_rien_recopier(self):
        state = parametres(self.demande())["state"]
        st, ou, corps = self.get(f"/?error=access_denied&error_description=%3Cscript%3E&state={state}")
        self.assertEqual((st, ou, corps), (303, "/?outlook=annule#/mails", ""))

    def test_sans_session(self):
        chemin = self.demande()
        with mock.patch.object(self.d, "logged_in", return_value=False):
            self.assertEqual(self.get(chemin)[1], "/?outlook=session#/mails")
        self.assertFalse(self.d.DEMO_STATE["mail"])

    def test_hors_demo_l_adresse_complete_est_echangee(self):
        with mock.patch.object(self.d, "DEMO", False), mock.patch.object(self.d, "logged_in", return_value=True), \
                mock.patch.object(self.d.outlook, "finish_auth") as finir:
            self.assertEqual(self.get("/?code=C&state=S")[1], "/?outlook=ok#/mails")
            finir.assert_called_once_with("/?code=C&state=S")
            finir.side_effect = OSError("réseau coupé")
            self.assertEqual(self.get("/?code=C&state=S")[1], "/?outlook=echec#/mails")

    def test_un_hote_etranger_est_refuse(self):
        self.assertEqual(self.get("/?code=C&state=S", host="evil.example")[0], 403)

    def test_message_du_retour_meme_sans_session(self):
        with mock.patch.object(self.d, "logged_in", return_value=False):
            for code, attendu in (("admin", "admin"), ("<script>", "echec")):
                st, _, corps = self.get(f"/api/mail/retour?code={urllib.parse.quote(code)}")
                self.assertEqual((st, json.loads(corps)), (200, {"message": outlook.REFUS[attendu]}))

    def test_la_page_d_accueil_reste_servie(self):
        for chemin in ("/", "/?outlook=ok"):
            st, _, corps = self.get(chemin)
            self.assertEqual(st, 200)
            self.assertIn("/js/main.js", corps)

    def test_la_methode_de_secours_ne_revient_pas_seule(self):
        url = json.loads(self.get("/api/mail/auth-url?collage=1")[2])["url"]
        self.assertNotIn("microsoftonline", url)   # la démo n'ouvre jamais la vraie page de Microsoft

    def test_la_page_sait_comment_se_passe_la_connexion(self):
        avec_config(self)
        self.assertEqual(self.d.api_me({})["mailConnexion"], {"direct": True, "thunderbird": True})
        avec_config(self, MS_CLIENT_ID="mon-appli")
        self.assertEqual(self.d.api_me({})["mailConnexion"]["thunderbird"], False)


# ── Des messages qui disent quoi faire ───────────────────────
class MessagesTest(unittest.TestCase):
    def test_mot_de_passe_refuse_sans_jargon(self):
        avec_config(self, MOODLE_URL="https://moodle.test", MOODLE_TOKEN="")
        m = moodle.Moodle()
        m.login, m.password = "ab123456", "x"

        def refuser(*_a, **kw):
            raise SourceError(kw["refused"])
        with mock.patch.object(moodle, "cas_login", refuser), self.assertRaises(SourceError) as cm:
            m._token_via_sso()
        self.assertEqual(str(cm.exception), moodle.refus_connexion())

    def test_refus_d_envoi(self):
        depot = {"ouvert": True, "raison_fermeture": "", "fichiers": True, "fichiers_actuels": [], "max_fichiers": 1,
                 "taille_max": 10, "types": []}
        for fichiers, geste in (([], "ajoute"), ([("a.pdf", 1), ("a.pdf", 1)], "renomme"),
                                ([("a.pdf", 1), ("b.pdf", 1)], "Retire"), ([("a.pdf", 11)], "allège"),
                                ([("a/b.pdf", 1)], "renomme")):
            with self.subTest(fichiers=fichiers), self.assertRaisesRegex(SourceError, geste):
                moodle.verifier_envoi(depot, fichiers, True)

    def test_lien_ade_sans_emploi_du_temps(self):
        self.assertIn("Générer URL", ade.MSG_PAS_EDT)

    def test_erreur_inattendue(self):
        d = load_dashboard()
        h = d.Handler.__new__(d.Handler)
        h.path, envoye = "/api/x", []
        h._json = lambda data, status=200: envoye.append(data)
        with mock.patch.object(d.LOG, "error"):
            h._error(ValueError("boom"))
        self.assertRegex(envoye[0]["error"], r"^Erreur inattendue\. Actualise la page.*boom")

    def test_connexion_imap_refusee(self):
        avec_config(self)
        boite = mock.MagicMock()
        boite.authenticate.side_effect = imaplib.IMAP4.error("AUTHENTICATE failed.")
        o = outlook.Outlook(lambda: "camille.martin@etu.exemple.fr")
        with mock.patch.object(o, "_access_token", return_value="t"), \
                mock.patch.object(outlook.imaplib, "IMAP4_SSL", return_value=boite), \
                self.assertRaisesRegex(SourceError, "Réglages"):
            o.messages()


if __name__ == "__main__":
    unittest.main()
