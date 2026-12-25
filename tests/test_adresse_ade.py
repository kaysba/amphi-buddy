"""L'adresse d'ADE : le bouton « Ouvrir ADE » et les liens d'export acceptés."""
import json
import unittest

from sources import etablissements, settings
from tests.test_page_ds import NodeTest
from tests.test_pannes import avec_config

SITE = "https://ade-consult.univ-cotedazur.fr/"
EXPORT = "/jsp/custom/modules/plannings/anonymous_cal.jsp?data=abc"


def unica():
    return settings.profil()               # le profil par défaut : celui de l'IUT


class AdresseAdeTest(unittest.TestCase):
    def setUp(self):
        avec_config(self)

    def test_adresse_du_profil(self):
        self.assertEqual(etablissements.public(unica())["services"]["edt"]["site"], SITE)

    def test_liens_des_deux_adresses(self):
        for hote in ("ade-consult.univ-cotedazur.fr", "edtweb.univ-cotedazur.fr"):   # edtweb : déjà enregistrés
            with self.subTest(hote=hote):
                lien = f"https://{hote}{EXPORT}"
                self.assertEqual(settings.valider("ADE_ICAL_URL", lien), lien)

    def test_autre_domaine_refuse(self):
        for hote in ("ade-consult.univ-cotedazur.fr.evil.example", "ade-consult.example.fr", "evilotedazur.fr"):
            with self.subTest(hote=hote), self.assertRaises(settings.ReglageInvalide):
                settings.valider("ADE_ICAL_URL", f"https://{hote}{EXPORT}")


class BoutonOuvrirAdeTest(NodeTest):
    def test_assistant_et_reglages(self):
        """Les deux affichent le même adeForm(), avec le profil que la page reçoit."""
        profil = json.dumps(etablissements.public(unica()))
        html = self.node(f"""
            globalThis.document = {{ querySelector: () => null, addEventListener() {{}} }};
            globalThis.addEventListener = () => {{}};
            globalThis.location = {{ search: "", pathname: "/", hash: "" }};
            const {{ choisir }} = await import("./core/etablissement.js");
            const {{ adeForm }} = await import("./features/ade/form.js");
            choisir({profil});
            console.log(JSON.stringify(adeForm()));
            process.exit(0);
        """)
        self.assertIn(f'<a class="btn" href="{SITE}" target="_blank"', html)
        self.assertNotIn("//…", html)          # l'exemple de lien ne double pas la barre


if __name__ == "__main__":
    unittest.main()
