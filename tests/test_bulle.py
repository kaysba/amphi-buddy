"""Bulle de détail des créneaux : code de cours, recherche du cours, liens vers Ressources, et structure du front.

La logique est dans web/js/core/cours.js (aucun import) : exécutée telle quelle sous Node, comme simulate.js.
Le reste vérifie que les créneaux sont de vrais boutons, que le code n'est pas copié et que la bulle réutilise la modale commune.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
JS = os.path.join(ROOT, "web", "js")


def lire(*chemin):
    with open(os.path.join(JS, *chemin), encoding="utf-8") as f:
        return f.read()


def item(cat):
    return {"name": f"doc {cat}", "category": cat, "files": []}


# Un cours par situation : tout, sans TD ni examen, sans document, nom seul (pas de nom court), SAÉ.
COURS = [
    {"id": 1, "short": "R3.06", "name": "R3.06 Architecture des réseaux",
     "sections": [{"name": "A", "items": [item("CM"), item("TD"), item("TP"), item("Examen")]}]},
    {"id": 2, "short": "R3.05", "name": "R3.05 Programmation système", "sections": [{"name": "A", "items": [item("CM"), item("Autre")]}]},
    {"id": 3, "short": "R3.07", "name": "R3.07 SQL", "sections": []},
    {"id": 4, "short": "", "name": "R3.12 Anglais", "sections": [{"name": "A", "items": [item("TD")]}]},
    {"id": 5, "short": "SAÉ 3.01", "name": "SAÉ 3.01 Développement d'une application", "sections": [{"name": "A", "items": [item("Autre")]}]},
    # Formats réels (intitulés fictifs) : ADE écrit « R311 » sans point, Moodle préfixe le code (« TBFTR311 »),
    # et les SAÉ n'ont pas de code dans ADE : le nom du cours reprend l'intitulé, avec une apostrophe typographique.
    {"id": 6, "short": "TBFTR311", "name": "TBFTR311 - Sujet fictif", "sections": [{"name": "A", "items": [item("TD")]}]},
    {"id": 7, "short": "TBFTE301", "name": "TBFTE301 - Projet SAÉ : Mise en place d’un service fictif", "sections": [{"name": "A", "items": [item("Autre")]}]},
]

SCRIPT = """
import { cherchable, courseCode, courseByCode, courseFor, catOf, lienRessources, lienAnnales, liensCours } from "./cours.mjs";
import { readFileSync } from "node:fs";
const { cours, titres, evs } = JSON.parse(readFileSync(new URL("./donnees.json", import.meta.url), "utf-8"));
const id = (c) => (c ? c.id : null);
console.log(JSON.stringify({
  codes: titres.map((t) => courseCode(t)),
  cours: titres.map((t) => id(courseFor(cours, t))),
  parCode: ["r3.06", "R3.12", "SAÉ 3.01", "S3.01", "sae 3.01", "R9.99", "", null, "TBFTR311", "r311", "TBFTE301"].map((t) => id(courseByCode(cours, t))),
  cherchable: titres.map((t) => cherchable(t)),
  cat: ["CM", "TD", "TP", "Examen", "Autre", "Projet", undefined].map(catOf),
  liens: evs.map((e) => liensCours(e, cours)),
  annales: titres.map((t) => lienAnnales(cours, t)),
  lienSae: lienRessources(cours[4], "SAÉ 3.01 Projet", "TP"),
}));
"""

TITRES = ["R3.06 Réseaux CM", "DS - r3.08 Probabilités", "R3.12 Anglais TD", "Anglais TD", "SAÉ 3.01 Projet", "SAE 3.01 Projet",
          "S3.01 Projet", "TD - R311 Sujet fictif G03", "DS - R304 - Autre sujet", "TBFTR311", "TD - SAÉ : Mise en place d'un service fictif G03",
          "TD - SAÉ : Un sujet que Moodle ignore G03", "SAÉ : G03", "Salle 112 Amphi 301", "Réunion ADS projet", "R9.99 Inconnu", "", "DS2 - R3.06 Architecture", "R3.05 DS"]


def ev(titre, type_):
    return {"title": titre, "type": type_}


EVS = [
    ev("R3.06 Réseaux CM", "CM"),                 # 0 : cat CM
    ev("R3.06 Réseaux TD", "TD"),                 # 1 : cat TD
    ev("R3.06 Réseaux TP", "TP"),                 # 2 : cat TP
    ev("R3.06 Réseaux", "Autre"),                 # 3 : pas de cat
    ev("DS - R3.06 Architecture", "Examen"),      # 4 : ressources + Annales
    ev("DS - R3.05 Système", "Examen"),           # 5 : pas d'examen dans ce cours : pas d'Annales
    ev("R3.05 Système TD", "TD"),                 # 6 : le cours n'a pas de TD : pas de cat (sinon page vide)
    ev("R3.07 SQL TD", "TD"),                     # 7 : cours sans document : pas de lien
    ev("Anglais TD", "TD"),                       # 8 : pas de code : pas de lien
    ev("R9.99 Inconnu", "CM"),                    # 9 : code inconnu : pas de lien
    ev("SAÉ 3.01 Projet", "Projet"),              # 10 : SAÉ -> cours « SAÉ 3.01 »
    ev("R3.12 Anglais TD", "TD"),                 # 11 : cours trouvé par le code de son nom
    ev("TD - R311 Sujet fictif G03", "TD"),       # 12 : code sans point, nom court préfixé
    ev("TD - SAÉ : Mise en place d'un service fictif G03", "TD"),   # 13 : SAÉ sans code : trouvée par son intitulé
    ev("TD - SAÉ : Un sujet que Moodle ignore G03", "TD"),          # 14 : intitulé inconnu : pas de lien
]


@unittest.skipUnless(shutil.which("node"), "Node absent : cours.js n'est pas exécuté")
class CoursTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(os.path.join(JS, "core", "cours.js"), os.path.join(d, "cours.mjs"))
            with open(os.path.join(d, "donnees.json"), "w", encoding="utf-8") as f:
                json.dump({"cours": COURS, "titres": TITRES, "evs": EVS}, f)
            with open(os.path.join(d, "t.mjs"), "w", encoding="utf-8") as f:
                f.write(SCRIPT)
            res = subprocess.run(["node", "t.mjs"], cwd=d, capture_output=True, encoding="utf-8", timeout=30)
        assert res.returncode == 0, res.stderr
        cls.r = json.loads(res.stdout)

    def test_extraction_du_code(self):
        codes = dict(zip(TITRES, self.r["codes"]))
        self.assertEqual(codes["R3.06 Réseaux CM"], "R3.06")                # avec code
        self.assertEqual(codes["DS - r3.08 Probabilités"], "R3.08")        # casse ignorée, DS
        self.assertEqual(codes["Anglais TD"], "")                           # sans code
        self.assertEqual(codes["Réunion ADS projet"], "")
        self.assertEqual(codes[""], "")
        for saé in ("SAÉ 3.01 Projet", "SAE 3.01 Projet", "S3.01 Projet"):   # SAÉ 3.01 = S3.01
            self.assertEqual(codes[saé], "S3.01", saé)
        self.assertEqual(codes["TD - R311 Sujet fictif G03"], "R3.11")      # ADE : sans point
        self.assertEqual(codes["DS - R304 - Autre sujet"], "R3.04")
        self.assertEqual(codes["TBFTR311"], "R3.11")                        # Moodle : code préfixé
        self.assertEqual(codes["Salle 112 Amphi 301"], "")                  # pas un code de cours
        self.assertEqual(codes["TD - SAÉ : Mise en place d'un service fictif G03"], "")   # SAÉ sans code

    def test_recherche_du_cours(self):
        trouve = dict(zip(TITRES, self.r["cours"]))
        self.assertEqual(trouve["R3.06 Réseaux CM"], 1)
        self.assertEqual(trouve["R3.12 Anglais TD"], 4)                     # par le code du nom (pas de nom court)
        self.assertIsNone(trouve["Anglais TD"])                             # sans code
        self.assertIsNone(trouve["R9.99 Inconnu"])                          # code inconnu
        self.assertEqual(trouve["SAÉ 3.01 Projet"], 5)                      # SAÉ
        self.assertEqual(trouve["S3.01 Projet"], 5)
        self.assertEqual(trouve["DS2 - R3.06 Architecture"], 1)
        # Paramètre `cours` de la vue Ressources : nom court, code, SAÉ sans accent, inconnu, vide.
        self.assertEqual(self.r["parCode"], [1, 4, 5, 5, 5, None, None, None, 6, 6, 7])
        self.assertEqual(trouve["TD - R311 Sujet fictif G03"], 6)           # formats réels
        self.assertEqual(trouve["TBFTR311"], 6)
        self.assertIsNone(trouve["DS - R304 - Autre sujet"])                # R3.04 : pas dans cette liste de cours
        self.assertEqual(trouve["TD - SAÉ : Mise en place d'un service fictif G03"], 7)   # par l'intitulé, malgré ’ et '
        self.assertIsNone(trouve["TD - SAÉ : Un sujet que Moodle ignore G03"])
        self.assertIsNone(trouve["SAÉ : G03"])                              # intitulé trop court pour deviner

    def test_cherchable_evite_une_requete_moodle_inutile(self):
        cherchable = dict(zip(TITRES, self.r["cherchable"]))
        self.assertTrue(cherchable["TD - R311 Sujet fictif G03"])
        self.assertTrue(cherchable["TD - SAÉ : Mise en place d'un service fictif G03"])   # SAÉ sans code
        for t in ("Anglais TD", "Réunion ADS projet", "", "SAÉ : G03"):
            self.assertFalse(cherchable[t], t)

    def test_categorie_selon_le_type(self):
        self.assertEqual(self.r["cat"], ["CM", "TD", "TP", "", "", "", ""])

    def test_liens_de_la_bulle(self):
        liens = [x["liens"] for x in self.r["liens"]]
        notes = [x["note"] for x in self.r["liens"]]
        ress = "Ressources du cours"
        self.assertEqual(liens[0], [{"label": ress, "href": "#/ressources?cours=R3.06&cat=CM"}])
        self.assertEqual(liens[1], [{"label": ress, "href": "#/ressources?cours=R3.06&cat=TD"}])
        self.assertEqual(liens[2], [{"label": ress, "href": "#/ressources?cours=R3.06&cat=TP"}])
        self.assertEqual(liens[3], [{"label": ress, "href": "#/ressources?cours=R3.06"}])
        self.assertEqual(liens[4], [{"label": ress, "href": "#/ressources?cours=R3.06"},                  # DS : Annales
                                    {"label": "Annales", "href": "#/ressources?cours=R3.06&cat=Examen"}])
        self.assertEqual(liens[5], [{"label": ress, "href": "#/ressources?cours=R3.05"}])                 # pas d'annales
        self.assertEqual(liens[6], [{"label": ress, "href": "#/ressources?cours=R3.05"}])                 # pas de TD : tout le cours
        self.assertEqual(liens[10], [{"label": ress, "href": "#/ressources?cours=SA%C3%89%203.01"}])
        self.assertEqual(liens[11], [{"label": ress, "href": "#/ressources?cours=R3.12&cat=TD"}])   # nom court vide : le code du titre le remplace
        for i in (7, 8, 9):                    # cours sans document, sans code, code inconnu : jamais de lien
            self.assertEqual(liens[i], [], i)
            self.assertTrue(notes[i], i)
        self.assertEqual(liens[12], [{"label": ress, "href": "#/ressources?cours=TBFTR311&cat=TD"}])   # le nom court sert de paramètre
        self.assertEqual(liens[13], [{"label": ress, "href": "#/ressources?cours=TBFTE301"}])
        self.assertEqual(liens[14], [])
        self.assertEqual(notes[0], "")

    def test_annales_seulement_si_le_cours_en_a(self):
        annales = dict(zip(TITRES, self.r["annales"]))
        self.assertEqual(annales["DS2 - R3.06 Architecture"], "#/ressources?cours=R3.06&cat=Examen")
        self.assertEqual(annales["R3.05 DS"], "")                  # cours trouvé, aucun document d'examen
        self.assertEqual(annales["Anglais TD"], "")                # pas de code
        self.assertEqual(annales["R9.99 Inconnu"], "")             # code inconnu
        self.assertEqual(self.r["lienSae"], "#/ressources?cours=SA%C3%89%203.01&cat=TP")


class StructureTest(unittest.TestCase):
    def test_les_creneaux_sont_de_vrais_boutons_sans_title(self):
        for fichier in (("components", "strip.js"), ("views", "planning.js")):
            src = lire(*fichier)
            with self.subTest(fichier=fichier[-1]):
                self.assertIn("creneauAttrs(e)", src)
                self.assertNotRegex(src, r'class="(strip-ev|wev|slot)[^"]*"[^>]*\btitle=')
                self.assertNotRegex(src, r'\btitle="\$\{esc\(`\$\{e\.title\}')
        self.assertEqual(len(re.findall(r"<button \$\{creneauAttrs\(e\)\} class=\"(?:strip-ev|slot|wev)", lire("components", "strip.js") + lire("views", "planning.js"))), 3)
        attrs = lire("core", "creneaux.js")
        self.assertIn('type="button"', attrs)
        self.assertIn("data-creneau", attrs)

    def test_code_de_cours_partage_sans_copie(self):
        for fichier in (("components", "ds.js"), ("views", "ressources.js"), ("components", "bulle.js")):
            src = lire(*fichier)
            with self.subTest(fichier=fichier[-1]):
                self.assertIn('core/cours.js"', src)
                self.assertNotRegex(src, r"\[RS\]\\d", "l'extraction du code est dans core/cours.js")
                self.assertNotRegex(src, r"(const|function)\s+courseCode\b|function\s+courseFor\b")

    def test_la_bulle_reutilise_la_modale_commune(self):
        src = lire("components", "bulle.js")
        self.assertIn("openModal", src)       # feuille du téléphone
        self.assertIn("trapFocus", src)       # piège du focus, partagé avec la modale
        self.assertIn("export function trapFocus", lire("core", "modal.js"))
        self.assertNotRegex(src, r"await\s+resources\(")   # l'ouverture n'attend jamais Moodle

    def test_installee_au_demarrage(self):
        self.assertIn("installBulles();", lire("main.js"))
        with open(os.path.join(ROOT, "web", "css", "components.css"), encoding="utf-8") as f:
            css = f.read()
        for classe in (".bulle-pop", ".bulle-feuille", "button.wev", "button.slot", "button.strip-ev"):
            self.assertIn(classe, css)


if __name__ == "__main__":
    unittest.main()
