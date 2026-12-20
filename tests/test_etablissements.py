"""Profils d'établissement (sources/profils/*.json), réglage ETABLISSEMENT et premier pas de l'assistant.

Rien ne touche au vrai dossier .cache/ ni au vrai config.py : chaque test travaille dans un dossier temporaire.
Les profils de remplacement (« autre ») sont injectés le temps d'un test : aucun profil réel n'est modifié.
"""
import contextlib
import copy
import http.client
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import etablissements, settings  # noqa: E402
from sources.common import SourceError  # noqa: E402
from sources.defaults import DEFAULTS, OPTIONS_PROFIL  # noqa: E402
from sources.settings import ReglageInvalide, opt  # noqa: E402
from sources.sso import cas_login  # noqa: E402
from tests.aide import avec_config  # noqa: E402
from tests.test_settings import MOT_DE_PASSE, DossierCache, load_dashboard  # noqa: E402
from tests.test_sso import FakeCAS, done  # noqa: E402

UNICA = etablissements.obtenir("unica-iut")

UNIV = {   # une université de test : tous ses services sont communs à ses composantes
    "id": "exemple",
    "nom": "Université d'Exemple",
    "nom_court": "Exemple",
    "libelles": {"compte": "Compte Exemple", "identifiant": "Identifiant Exemple", "exemple_identifiant": "ex. jdupont"},
    "services": {
        "connexion": {"type": "cas"},
        "moodle": {"type": "moodle", "url": "https://moodle.autre.test"},
        "edt": {"type": "ade", "domaine": "edt.autre.test", "site": "https://planning.edt.autre.test"},
        "mail": {"type": "outlook", "domaine": "etu.autre.test"},
    },
}


def comp(ident, nom="IUT d'Exemple", **services):
    """Fichier de composante de l'université de test ; `services` : ceux qu'elle ajoute, remplace ou retire (None)."""
    c = {"id": ident, "universite": "exemple", "nom": nom, "marque": {"titre": "IUT Exemple", "sous_titre": "BUT Réseaux"}}
    if services:
        c["services"] = services
    return c


def profil_de(c):
    profils, pb = etablissements.assembler([UNIV], [c])
    assert not pb, pb
    return profils[c["id"]]


AUTRE = profil_de(comp("autre"))
SANS_EDT = profil_de(comp("sans-edt", "Faculté d'Exemple", edt=None, mail=None, notes=None))
LIEN_AUTRE = "https://planning.edt.autre.test/jsp/custom/modules/plannings/anonymous_cal.jsp?data=abc"
LIEN_UNICA = "https://edtweb.univ-cotedazur.fr/jsp/custom/modules/plannings/anonymous_cal.jsp?data=abc"


def avec_profils(test):
    """Ajoute les établissements « autre » et « sans-edt » le temps du test."""
    p = mock.patch.dict(etablissements.PROFILS, {"autre": AUTRE, "sans-edt": SANS_EDT})
    p.start()
    test.addCleanup(p.stop)


def varie(**changements):
    """Copie du profil UniCA avec des champs remplacés (chemin « a.b.c » possible)."""
    p = copy.deepcopy(UNICA)
    for chemin, valeur in changements.items():
        cible = p
        *debut, fin = chemin.split(".")
        for cle in debut:
            cible = cible[cle]
        if valeur is None:
            cible.pop(fin, None)
        else:
            cible[fin] = valeur
    return p


# ── 1. Les profils sont des données valides ──────────────────
class ProfilsTest(unittest.TestCase):
    def test_profils_reels_valides(self):
        universites, composantes, pb = etablissements.lire_dossier()
        self.assertEqual(pb, [], "nom des fichiers et identifiants")
        self.assertTrue(universites and composantes)
        profils, pb = etablissements.assembler(universites, composantes)
        self.assertEqual(pb, [])
        self.assertEqual(set(profils), set(etablissements.PROFILS))
        for p in profils.values():
            self.assertEqual(etablissements.verifier(p), [])

    def test_profil_par_defaut_present_et_complet(self):
        self.assertIsNotNone(etablissements.obtenir(etablissements.DEFAUT))
        self.assertEqual(etablissements.DEFAUT, DEFAULTS["ETABLISSEMENT"])
        for service in etablissements.OBLIGATOIRES:
            self.assertIn(service, UNICA["services"])
        self.assertEqual(etablissements.verifier(AUTRE), [])
        self.assertEqual(etablissements.verifier(SANS_EDT), [])

    def test_toutes_les_urls_en_https(self):
        for p in etablissements.liste():
            for nom, bloc in p["services"].items():
                for cle in ("url", "site"):
                    if cle in bloc:
                        self.assertTrue(bloc[cle].startswith("https://"), f"{p['id']}.{nom}.{cle}")

    def test_refuse_les_profils_incorrects(self):
        cas = {
            "champ obligatoire manquant": (varie(nom=None), "nom manquant"),
            "nom_court vide": (varie(nom_court=" "), "nom_court manquant"),
            "libellé manquant": (varie(**{"libelles.compte": None}), "libelles.compte manquant"),
            "champ inconnu": (varie(couleur="rouge"), "champ inconnu"),
            "id invalide": (varie(id="UniCA iut"), "id manquant ou invalide"),
            "université manquante": (varie(universite=None), "universite manquant"),
            "composante manquante": (varie(composante=None), "composante manquant"),
            "url en http": (varie(**{"services.moodle.url": "http://lms.exemple.fr"}), "https://"),
            "url avec identifiants": (varie(**{"services.notes.url": "https://a:b@notes.exemple.fr"}), "https://"),
            "site hors du domaine": (varie(**{"services.edt.site": "https://edt.autre.example"}), "dans services.edt.domaine"),
            "domaine invalide": (varie(**{"services.mail.domaine": "@etu.exemple.fr"}), "domaine invalide"),
            "type de connecteur inconnu": (varie(**{"services.edt.type": "hyperplanning"}), "type"),
            "service inconnu": (varie(**{"services.cantine": {"type": "x"}}), "service inconnu"),
            "moodle absent": (varie(**{"services.moodle": None}), "service obligatoire absent : moodle"),
            "connexion absente": (varie(**{"services.connexion": None}), "service obligatoire absent : connexion"),
        }
        for nom, (profil, morceau) in cas.items():
            with self.subTest(nom):
                pb = etablissements.verifier(profil)
                self.assertTrue(any(morceau in x for x in pb), pb)
        self.assertTrue(etablissements.verifier("pas un objet"))

    def test_identifiants_uniques(self):
        _, pb = etablissements.assembler([UNIV], [comp("a"), comp("a", "Autre IUT")])
        self.assertTrue(any("identifiant en double" in x for x in pb), pb)
        _, pb = etablissements.assembler([UNIV, copy.deepcopy(UNIV)], [])
        self.assertTrue(any("université en double" in x for x in pb), pb)

    def test_public_ne_donne_aucune_adresse_de_serveur(self):
        pub = etablissements.public(UNICA)
        texte = json.dumps(pub, ensure_ascii=False)
        self.assertNotIn(UNICA["services"]["moodle"]["url"], texte)
        self.assertNotIn(UNICA["services"]["notes"]["url"], texte)
        self.assertNotIn("lms.", texte)
        self.assertEqual(pub["services"]["edt"], {"type": "ade", "site": UNICA["services"]["edt"]["site"]})
        self.assertEqual(pub["services"]["mail"], {"type": "outlook", "domaine": "etu.unice.fr"})
        self.assertEqual(set(pub["services"]), set(UNICA["services"]))
        self.assertEqual(set(pub), {"id", "nom", "nomCourt", "universite", "composante", "marque", "libelles", "services"})
        self.assertEqual(pub["universite"], {"id": "unica", "nom": "Université Côte d'Azur"})
        self.assertEqual(pub["composante"], "IUT Nice Côte d'Azur")
        self.assertEqual(pub["nom"], "Université Côte d'Azur · IUT Nice Côte d'Azur")

    def test_service_absent_absent_du_public(self):
        self.assertNotIn("edt", etablissements.public(SANS_EDT)["services"])
        self.assertEqual(etablissements.adresse_mail(SANS_EDT, "jdupont"), "")
        self.assertEqual(etablissements.adresse_mail(AUTRE, "jdupont"), "jdupont@etu.autre.test")

    def test_les_options_du_profil_sont_connues(self):
        self.assertEqual(set(OPTIONS_PROFIL), set(etablissements.OPTIONS))
        for nom in OPTIONS_PROFIL:
            self.assertEqual(DEFAULTS[nom], "")         # sans profil : pas d'adresse écrite en dur
            self.assertIsNot(etablissements.valeur_option(UNICA, nom), etablissements.MANQUE)
        self.assertIs(etablissements.valeur_option(SANS_EDT, "NOTES_URL"), etablissements.MANQUE)
        self.assertIs(etablissements.valeur_option(UNICA, "PORT"), etablissements.MANQUE)


# ── 1 bis. Une composante hérite des services de son université ──
NOTES_IUT = {"type": "scodoc-passerelle", "url": "https://notes.autre.test"}


class HeritageTest(unittest.TestCase):
    def test_herite_des_services_de_l_universite(self):
        p = profil_de(comp("exemple-iut", notes=NOTES_IUT))
        self.assertEqual(p["services"]["moodle"], UNIV["services"]["moodle"])   # commun
        self.assertEqual(p["services"]["mail"], UNIV["services"]["mail"])
        self.assertEqual(p["services"]["notes"], NOTES_IUT)                     # propre à la composante
        self.assertNotIn("notes", UNIV["services"])                             # l'université n'est pas modifiée
        self.assertEqual(p["nom"], "Université d'Exemple · IUT d'Exemple")
        self.assertEqual((p["universite"], p["composante"]), ({"id": "exemple", "nom": "Université d'Exemple"}, "IUT d'Exemple"))
        self.assertEqual((p["nom_court"], p["libelles"]), ("Exemple", UNIV["libelles"]))
        self.assertEqual(p["marque"]["titre"], "IUT Exemple")                   # la marque est celle de la composante

    def test_un_service_declare_remplace_celui_de_l_universite(self):
        edt = {"type": "ade", "domaine": "poly.autre.test", "site": "https://edt.poly.autre.test"}
        p = profil_de(comp("exemple-poly", "Polytech Exemple", edt=edt))
        self.assertEqual(p["services"]["edt"], edt)
        self.assertEqual(p["services"]["moodle"], UNIV["services"]["moodle"])

    def test_null_retire_un_service(self):
        p = profil_de(comp("exemple-poly", "Polytech Exemple", notes=None, mail=None))
        self.assertNotIn("mail", p["services"])
        self.assertIn("edt", p["services"])
        self.assertEqual(etablissements.adresse_mail(p, "jdupont"), "")

    def test_composante_ou_universite_incorrecte(self):
        profils, pb = etablissements.assembler([UNIV], [{**comp("x"), "universite": "inconnue"}])
        self.assertEqual(profils, {})
        self.assertTrue(any("université inconnue" in x for x in pb), pb)
        sans_marque = comp("y")
        del sans_marque["marque"]
        profils, pb = etablissements.assembler([UNIV], [sans_marque, comp("z", services_en_trop=1)])
        self.assertEqual(profils, {})
        self.assertTrue(any("marque manquant" in x for x in pb), pb)
        self.assertTrue(any("service inconnu" in x for x in pb), pb)
        _, pb = etablissements.assembler([{**UNIV, "nom_court": ""}], [])
        self.assertTrue(any("nom_court manquant" in x for x in pb), pb)

    def test_services_obligatoires_apres_fusion(self):
        sans_moodle = {**UNIV, "services": {"connexion": {"type": "cas"}}}
        _, pb = etablissements.assembler([sans_moodle], [comp("a")])
        self.assertTrue(any("service obligatoire absent : moodle" in x for x in pb), pb)
        moodle = {"type": "moodle", "url": "https://moodle.propre.test"}
        profils, pb = etablissements.assembler([sans_moodle], [comp("a", moodle=moodle)])     # la composante le fournit
        self.assertEqual(pb, [])
        _, pb = etablissements.assembler([UNIV], [comp("b", moodle=None)])                    # ou le retire : refusé
        self.assertTrue(any("service obligatoire absent : moodle" in x for x in pb), pb)

    def test_un_service_mal_forme_de_la_composante_est_refuse(self):
        _, pb = etablissements.assembler([UNIV], [comp("a", notes={"type": "scodoc-passerelle", "url": "http://x.test"})])
        self.assertTrue(any("https://" in x for x in pb), pb)
        _, pb = etablissements.assembler([UNIV], [comp("a", notes="oui")])
        self.assertTrue(any("objet attendu" in x for x in pb), pb)

    def test_regroupement_par_universite(self):
        p = mock.patch.dict(etablissements.PROFILS, {"autre": AUTRE, "sans-edt": SANS_EDT})
        p.start()
        self.addCleanup(p.stop)
        groupes = {g["id"]: [c["id"] for c in g["composantes"]] for g in etablissements.universites()}
        self.assertEqual(groupes, {"unica": ["unica-iut"], "exemple": ["sans-edt", "autre"]})   # triées par nom de composante
        self.assertEqual([g["id"] for g in etablissements.universites()], ["unica", "exemple"])  # triées par nom


class NommageDesFichiersTest(unittest.TestCase):
    """sources/profils/<université>/universite.json et <composante>.json : l'id se déduit du dossier et du fichier."""

    def ecrire(self, dossier, fichiers):
        racine = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, racine, True)
        for chemin, contenu in fichiers.items():
            cible = os.path.join(racine, dossier, chemin) if dossier else os.path.join(racine, chemin)
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            with open(cible, "w", encoding="utf-8") as f:
                f.write(contenu if isinstance(contenu, str) else json.dumps(contenu))
        return racine

    def test_bon_nommage(self):
        racine = self.ecrire("exemple", {"universite.json": UNIV, "iut.json": comp("exemple-iut")})
        universites, composantes, pb = etablissements.lire_dossier(racine)
        self.assertEqual((pb, len(universites), len(composantes)), ([], 1, 1))

    def test_nommage_incorrect(self):
        racine = self.ecrire("exemple", {
            "universite.json": {**UNIV, "id": "autre"},                          # l'id n'est pas celui du dossier
            "iut.json": comp("exemple-autre"),                                    # l'id n'est pas dossier-fichier
            "fac.json": {**comp("exemple-fac"), "universite": "ailleurs"},        # mauvaise université
            "casse.json": "{pas du json",
        })
        racine_nue = self.ecrire(None, {"racine.json": comp("x"), "vide/notes.txt": "x"})
        _, _, pb = etablissements.lire_dossier(racine)
        texte = "\n".join(pb)
        for morceau in ("universite.json : l'id doit être « exemple »", "iut.json : l'id doit être « exemple-iut »",
                        "fac.json : universite doit être « exemple »", "casse.json : JSON illisible"):
            self.assertIn(morceau, texte)
        _, _, pb = etablissements.lire_dossier(racine_nue)
        texte = "\n".join(pb)
        self.assertIn("racine.json : un profil va dans le dossier de son université", texte)
        self.assertIn("vide/ : universite.json manquant", texte)


class SansDonneesEnDurTest(unittest.TestCase):
    """Rien de propre à un établissement hors de sources/profils/ : ajouter un profil ne demande rien d'autre."""
    MOTIFS = re.compile(r"UniCA|unice|cotedazur|IUT Nice")
    # demo.py : contenu fictif de la démo (qui utilise le profil unica-iut).
    FICHIERS = ["dashboard.py"] + [os.path.join("sources", f) for f in os.listdir(os.path.join(ROOT, "sources"))
                                   if f.endswith(".py") and f != "demo.py"]

    def test_code_python(self):
        for rel in self.FICHIERS:
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                self.assertIsNone(self.MOTIFS.search(f.read()), rel)

    def test_front(self):
        for d, _, noms in os.walk(os.path.join(ROOT, "web")):
            for nom in noms:
                if nom.endswith((".js", ".html", ".css")):
                    with open(os.path.join(d, nom), encoding="utf-8") as f:
                        self.assertIsNone(self.MOTIFS.search(f.read()), nom)


# ── 2. Priorité : settings.json > config.py > profil > defaults ──
class PrioriteProfilTest(DossierCache):
    def setUp(self):
        super().setUp()
        avec_profils(self)

    def test_profil_puis_defaut(self):
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")                 # valeur par défaut
        self.assertEqual(opt("MOODLE_URL"), UNICA["services"]["moodle"]["url"])
        self.assertEqual(opt("NOTES_URL"), UNICA["services"]["notes"]["url"])
        settings.enregistrer({"ETABLISSEMENT": "autre"})
        self.assertEqual(opt("MOODLE_URL"), "https://moodle.autre.test")    # le profil de l'autre établissement
        self.assertEqual(opt("NOTES_URL"), DEFAULTS["NOTES_URL"])           # pas de service notes : defaults.py

    def test_config_py_passe_avant_le_profil(self):
        avec_config(self, MOODLE_URL="https://moodle.perso.test", NOTES_URL="https://notes.perso.test")
        self.assertEqual(opt("MOODLE_URL"), "https://moodle.perso.test")
        self.assertEqual(opt("NOTES_URL"), "https://notes.perso.test")
        settings.enregistrer({"ETABLISSEMENT": "autre"})
        self.assertEqual(opt("MOODLE_URL"), "https://moodle.perso.test")    # toujours config.py

    def test_reglage_puis_config_puis_defaut_pour_etablissement(self):
        avec_config(self, ETABLISSEMENT="autre")
        self.assertEqual(opt("ETABLISSEMENT"), "autre")                     # config.py
        self.assertEqual(settings.profil()["id"], "autre")
        settings.enregistrer({"ETABLISSEMENT": "unica-iut"})
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")                 # la page passe avant
        settings.enregistrer({"ETABLISSEMENT": None})
        self.assertEqual(opt("ETABLISSEMENT"), "autre")                     # retour à config.py

    def test_ancien_config_py_sans_etablissement(self):
        avec_config(self, MOODLE_URL="https://lms.univ-cotedazur.fr/2026", PORT=9000)
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")
        self.assertEqual(opt("MOODLE_URL"), "https://lms.univ-cotedazur.fr/2026")
        self.assertEqual(settings.profil()["id"], "unica-iut")

    def test_etablissement_inconnu_refuse(self):
        for valeur in ("nimporte-quoi", "", 3, ["unica-iut"]):
            with self.assertRaises(ReglageInvalide, msg=repr(valeur)) as cm:
                settings.enregistrer({"ETABLISSEMENT": valeur})
            self.assertIn("Établissement inconnu", str(cm.exception))
        self.assertFalse(os.path.exists(settings.chemin()))                 # tout ou rien

    def test_inconnu_dans_settings_json_ou_config_py(self):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(settings.chemin(), "w", encoding="utf-8") as f:
            json.dump({"ETABLISSEMENT": "disparu", "THEME": "dark"}, f)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            settings.charger()
        self.assertIn("ETABLISSEMENT ignoré", err.getvalue())
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")
        self.assertEqual(opt("THEME"), "dark")                              # le reste est gardé
        avec_config(self, ETABLISSEMENT="disparu")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(settings.profil()["id"], "unica-iut")          # repli sur le profil par défaut
        self.assertIn("inconnu", err.getvalue())


# ── 3. Le lien ADE se valide d'après le domaine du profil ────
class LienAdeTest(DossierCache):
    def setUp(self):
        super().setUp()
        avec_profils(self)

    def refus(self, url, morceau):
        with self.assertRaises(ReglageInvalide) as cm:
            settings.valider_lien_ade("ADE_ICAL_URL", url)
        self.assertIn(morceau, str(cm.exception))

    def test_domaine_du_profil_actif(self):
        self.assertEqual(settings.valider_lien_ade("ADE_ICAL_URL", LIEN_UNICA), LIEN_UNICA)
        self.refus(LIEN_AUTRE, "univ-cotedazur.fr")
        settings.enregistrer({"ETABLISSEMENT": "autre"})
        self.assertEqual(settings.valider_lien_ade("ADE_ICAL_URL", LIEN_AUTRE), LIEN_AUTRE)
        self.refus(LIEN_UNICA, "edt.autre.test")
        for faux in ("http://planning.edt.autre.test/x", "https://edt.autre.test.evil.example/x",
                     "https://evil-edt.autre.test.example/x", "javascript:alert(1)"):
            self.refus(faux, "edt.autre.test")

    def test_meme_ecriture_que_le_changement_d_etablissement(self):
        # Le lien est jugé d'après l'établissement qui sera actif, quel que soit l'ordre des clés envoyées.
        settings.enregistrer({"ADE_ICAL_URL": LIEN_AUTRE, "ETABLISSEMENT": "autre"})
        self.assertEqual(opt("ADE_ICAL_URL"), LIEN_AUTRE)
        with self.assertRaises(ReglageInvalide):
            settings.enregistrer({"ETABLISSEMENT": "unica-iut", "ADE_ICAL_URL": LIEN_AUTRE})
        self.assertEqual(opt("ETABLISSEMENT"), "autre")                     # rien n'a été enregistré

    def test_relu_au_demarrage_d_apres_l_etablissement_enregistre(self):
        settings.enregistrer({"ETABLISSEMENT": "autre", "ADE_ICAL_URL": LIEN_AUTRE})
        settings.oublier()
        settings.charger()
        self.assertEqual((opt("ETABLISSEMENT"), opt("ADE_ICAL_URL")), ("autre", LIEN_AUTRE))

    def test_etablissement_sans_emploi_du_temps(self):
        settings.enregistrer({"ETABLISSEMENT": "sans-edt"})
        self.refus(LIEN_UNICA, "pas d'emploi du temps")
        self.assertEqual(settings.valider_lien_ade("ADE_ICAL_URL", ""), "")  # effacer le lien reste possible


# ── 4. Routes (démo) : liste publique et /api/me ─────────────
class RoutesEtablissementsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load_dashboard()
        if not cls.d.DEMO:
            raise unittest.SkipTest("dashboard déjà importé hors démo")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), cls.d.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        avec_config(self)

    def req(self, method, path, payload=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        c.request(method, path, body=json.dumps(payload).encode() if payload is not None else None,
                  headers={"Content-Type": "application/json"})
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, json.loads(raw)

    def sans_session(self):
        for nom, val in (("DEMO_SETUP", True),):
            p = mock.patch.object(self.d, nom, val)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(self.d.SESSION, ok=False)
        p.start()
        self.addCleanup(p.stop)

    def test_liste_publique_sans_connexion(self):
        self.sans_session()
        self.assertFalse(self.d.logged_in())
        st, d = self.req("GET", "/api/etablissements")
        self.assertEqual(st, 200, d)
        self.assertEqual(d["actif"], "unica-iut")
        self.assertEqual([u["id"] for u in d["universites"]], ["unica"])
        self.assertEqual(d["universites"][0]["nom"], "Université Côte d'Azur")
        self.assertEqual([c["id"] for c in d["universites"][0]["composantes"]], ["unica-iut"])
        e = d["universites"][0]["composantes"][0]
        self.assertEqual(e["nom"], UNICA["nom"])
        self.assertEqual(e["composante"], "IUT Nice Côte d'Azur")
        self.assertEqual(e["libelles"]["compte"], "Compte UniCA")
        texte = json.dumps(d)
        for secret in ("lms.univ-cotedazur.fr", "iut-notes", "/2026"):
            self.assertNotIn(secret, texte)                                  # que des informations publiques

    def test_liste_avec_plusieurs_etablissements(self):
        avec_profils(self)
        st, d = self.req("GET", "/api/etablissements")
        self.assertEqual({u["id"]: {c["id"] for c in u["composantes"]} for u in d["universites"]},
                         {"unica": {"unica-iut"}, "exemple": {"autre", "sans-edt"}})
        st, me = self.req("GET", "/api/me")
        self.assertTrue(me["autresEtablissements"])

    def test_api_me_expose_le_profil_actif(self):
        st, me = self.req("GET", "/api/me")
        self.assertEqual(st, 200)
        e = me["etablissement"]
        self.assertEqual(e, etablissements.public(UNICA))
        self.assertEqual(e["marque"], {"titre": "IUT Nice", "sousTitre": "BUT Informatique"})
        self.assertEqual(e["libelles"]["identifiant"], "Identifiant UniCA")
        self.assertEqual(set(e["services"]), {"connexion", "moodle", "edt", "notes", "mail"})
        self.assertFalse(me["autresEtablissements"])                         # un seul profil pour l'instant
        self.assertNotIn("moodle.", json.dumps(e))

    def test_api_me_suit_l_etablissement_choisi(self):
        avec_profils(self)
        settings.enregistrer({"ETABLISSEMENT": "autre"})
        st, me = self.req("GET", "/api/me")
        self.assertEqual(me["etablissement"]["id"], "autre")
        self.assertEqual(me["moodleUrl"], "https://moodle.autre.test")
        self.assertNotIn("notes", me["etablissement"]["services"])

    def test_changer_d_etablissement_passe_par_la_reinitialisation(self):
        avec_profils(self)
        st, d = self.req("POST", "/api/settings", {"ETABLISSEMENT": "autre"})
        self.assertEqual(st, 400)
        self.assertIn("Tout effacer", d["error"])
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")

    def test_connexion_avec_etablissement_inconnu(self):
        self.sans_session()
        st, d = self.req("POST", "/api/login", {"login": "a", "password": "b", "etablissement": "nimporte-quoi"})
        self.assertEqual(st, 400)
        self.assertIn("Établissement inconnu", d["error"])
        self.assertFalse(self.d.SESSION["ok"])


# ── 5. Mode réel : l'établissement est enregistré seulement si la connexion réussit ──
class ConnexionEtablissementTest(DossierCache):
    def setUp(self):
        super().setUp()
        avec_profils(self)
        settings.utiliser_config(None)
        self.d = load_dashboard()
        for nom, val in (("DEMO", False), ("DEMO_SETUP", False)):
            p = mock.patch.object(self.d, nom, val)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.d.SESSION.update, ok=False, login="", prenom="", mail="")
        self.vus = []
        m = self.d.moodle

        def token():
            self.vus.append((opt("ETABLISSEMENT"), opt("MOODLE_URL")))
            if self.refuse:
                raise SourceError(settings.refus_connexion())
            return "jeton"

        self.refuse = False
        for nom, fn in (("token", token), ("site", lambda: {"userid": 3, "firstname": "Léa"}),
                        ("profile_mail", lambda: "")):
            p = mock.patch.object(m, nom, fn)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(self.d.notes, "login", lambda *a: None)
        p.start()
        self.addCleanup(p.stop)

    def login(self, **plus):
        return self.d.api_login({"login": "jdupont", "password": MOT_DE_PASSE, "remember": False, **plus})

    def test_le_choix_sert_pendant_la_connexion_puis_est_enregistre(self):
        self.assertTrue(self.d.api_me({})["setup"])
        self.login(etablissement="autre")
        self.assertEqual(self.vus, [("autre", "https://moodle.autre.test")])    # Moodle de l'autre établissement
        self.assertEqual(opt("ETABLISSEMENT"), "autre")
        self.assertEqual(self.fichier(), {"ETABLISSEMENT": "autre"})
        me = self.d.api_me({})
        self.assertEqual(me["etablissement"]["id"], "autre")
        self.assertEqual(me["mail"], "jdupont@etu.autre.test")                  # domaine du profil
        self.assertEqual(me["settings"]["mailSuggestion"], "jdupont@etu.autre.test")
        self.assertFalse(me["setup"])                                           # l'assistant ne reviendra plus

    def test_connexion_refusee_ne_laisse_rien_sur_le_disque(self):
        self.refuse = True
        with self.assertRaises(SourceError) as cm:
            self.login(etablissement="autre")
        self.assertEqual(str(cm.exception), "Connexion Exemple refusée : vérifie ton identifiant et ton mot de passe.")
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")                     # l'ancien choix est revenu
        self.assertFalse(os.path.exists(settings.chemin()))
        self.assertTrue(self.d.api_me({})["setup"])                             # l'assistant reste proposé

    def test_connexion_sans_etablissement_garde_l_actif(self):
        self.login()
        self.assertEqual(self.vus, [("unica-iut", UNICA["services"]["moodle"]["url"])])
        self.assertNotIn("ETABLISSEMENT", self.fichier())                       # rien de plus que d'habitude

    def test_inconnu_refuse(self):
        with self.assertRaises(ReglageInvalide):
            self.login(etablissement="nimporte-quoi")
        self.assertEqual(self.vus, [])

    def test_pas_de_changement_a_la_volee_une_fois_regle(self):
        self.login(etablissement="unica-iut")
        self.d.api_logout()
        with self.assertRaises(SourceError) as cm:
            self.login(etablissement="autre")
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")
        self.login(etablissement="unica-iut")                                   # le même reste accepté

    def test_tout_effacer_ramene_l_assistant_et_le_defaut(self):
        self.login(etablissement="autre")
        self.d.api_reset({"confirm": True})
        self.assertEqual(opt("ETABLISSEMENT"), "unica-iut")
        self.assertTrue(self.d.api_me({})["setup"])

    def test_identifiant_manquant_nomme_l_etablissement(self):
        with settings.etablissement_provisoire("autre"):
            with self.assertRaises(SourceError) as cm:
                self.d._login({"login": "", "password": "x"})
        self.assertEqual(str(cm.exception), "Entre ton identifiant Exemple.")

    def test_message_du_cas_vient_du_profil(self):
        with settings.etablissement_provisoire("autre"):
            with self.assertRaises(SourceError) as cm:
                cas_login(FakeCAS(accept=False), "https://site.test/start", "x", "mauvais", done)
        self.assertEqual(str(cm.exception), "Connexion Exemple refusée : vérifie ton identifiant et ton mot de passe.")
        with self.assertRaises(SourceError) as cm:
            cas_login(FakeCAS(accept=False), "https://site.test/start", "x", "mauvais", done)
        self.assertIn("Connexion UniCA refusée", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
