"""La publication sur GitHub : Windows et Linux ne dépendent pas de macOS, la construction n'est écrite qu'une fois, et
seuls les jobs qui touchent à la Release ont le droit d'écrire. Lecture du texte des workflows : rien n'est exécuté."""
import os
import re
import unittest

WORKFLOWS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".github", "workflows")


def lire(nom):
    with open(os.path.join(WORKFLOWS, nom), encoding="utf-8") as f:
        return f.read()


def jobs(texte):
    """nom du job -> son texte, commentaires retirés."""
    corps = texte.split("\njobs:\n", 1)[1]
    corps = "\n".join(ligne for ligne in corps.split("\n") if not ligne.lstrip().startswith("# "))
    morceaux = re.split(r"(?m)^  ([\w-]+):\n", corps)[1:]
    return dict(zip(morceaux[::2], morceaux[1::2]))


class PublierTest(unittest.TestCase):
    def setUp(self):
        self.publier, self.construire = lire("publier.yml"), lire("construire.yml")
        self.jobs = jobs(self.publier)

    def test_le_brouillon_n_attend_que_windows_et_linux(self):
        self.assertEqual(sorted(self.jobs), ["ajouter-macos", "construire", "macos", "release"])
        self.assertIn("os: [windows-latest, ubuntu-latest]", self.jobs["construire"])
        self.assertIn("\n    needs: construire\n", "\n" + self.jobs["release"])
        self.assertIn("--draft", self.jobs["release"])
        self.assertNotIn("macOS", "".join(re.findall(r"name: amphi-buddy-\S+", self.jobs["release"])))

    def test_macos_a_part_puis_dans_le_meme_brouillon(self):
        self.assertIn("os: macos-latest", self.jobs["macos"])
        self.assertNotIn("needs:", self.jobs["macos"])
        self.assertIn("\n    needs: [release, macos]\n", "\n" + self.jobs["ajouter-macos"])
        self.assertIn("isDraft", self.jobs["ajouter-macos"])
        self.assertIn("gh release upload", self.jobs["ajouter-macos"])
        self.assertNotIn("gh release create", self.jobs["ajouter-macos"])

    def test_la_construction_n_est_ecrite_qu_une_fois_avec_ses_verifications(self):
        for nom in ("construire", "macos"):
            self.assertIn("uses: ./.github/workflows/construire.yml", self.jobs[nom], nom)
        for morceau in ("Le tag correspond", "unittest discover tests", "PyInstaller amphi-buddy.spec", "verifier_exe.py",
                        "empaqueter.py"):
            self.assertEqual(self.construire.count(morceau), 1, morceau)
            self.assertNotIn(morceau, self.publier)
        self.assertIn("workflow_call:", self.construire)

    def test_ecrire_est_reserve_aux_jobs_de_la_release(self):
        for texte in (self.publier, self.construire):
            self.assertIn("\npermissions:\n  contents: read\n", texte)
        self.assertEqual([n for n, t in self.jobs.items() if "contents: write" in t], ["release", "ajouter-macos"])
        self.assertNotIn("contents: write", self.construire)

    def test_les_notes(self):
        notes = self.publier.split("<<'NOTES'\n", 1)[1].split("\n          NOTES\n", 1)[0]
        for attendu in ("macOS peut manquer", "Révision", "Gemini Notebook", "DS", "mise en place", "Thunderbird"):
            self.assertIn(attendu, notes)

    def test_aucun_identifiant_google(self):
        for texte in (self.publier, self.construire):
            for interdit in ("AMPHI_GOOGLE_COMMUN", "google_commun", "client_secret", "secrets.", "construire_amis"):
                self.assertNotIn(interdit, texte)


if __name__ == "__main__":
    unittest.main()
