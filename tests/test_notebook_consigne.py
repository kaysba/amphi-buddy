"""La consigne pour Gemini Notebook, et la preuve que celle qui accompagne des fichiers n'a pas changé d'un caractère."""
import unittest

from tests.test_page_ds import NodeTest

# Empreintes des textes produits avant l'arrivée du support « notebook » (16 premiers caractères du SHA-256).
AVANT = ["5f50e3a3d32d36b4", "35fd5003aabe4963", "abe82a151605eb45", "c13aef4e85e2cd4a", "6f9fb820d95ff9fa", "c18c74b9f7fef7a6",
         "5a9eb447f6a6ce0d", "27a0a088dd07883f", "ffa966abb96ae60f", "17e2724227072d1f", "63d9f981fb3d9d27", "ad886b727bfc7537",
         "89d1d26ba9fc3361", "c1994b788d78f905", "7140a5d6b8664b0f", "d5c5c223efb83dc2"]


class ConsigneNotebookTest(NodeTest):
    PREAMBULE = """
        const { createHash } = await import("node:crypto");
        const C = await import("./features/reviser/consignes.js");
        const dire = (x) => console.log(JSON.stringify(x));
        const docs = [{ nom: "Annales DS 2025.pdf", annales: true }, { nom: "CM3.pptx", annales: false }];
        const base = { matiere: "R3.08 Probabilités", titre: "DS2 - R308 Probabilités G03", debut: new Date(2026, 11, 23, 8), fin: new Date(2026, 11, 23, 9, 30), documents: docs };
        const tous = (plus) => Object.fromEntries(C.TYPES.map(([t]) => [t, C.construireConsigne({ ...base, type: t, support: "notebook", ...plus })]));
        const SANS_DS = { titre: undefined, debut: undefined, fin: undefined };
    """

    def test_fichiers_identique_a_avant(self):
        r = self.node("""
            const cas = [{}, { documents: [docs[1]], fin: null }, { documents: [] },
                         { notion: " loi de Poisson ", notes: [{ titre: "DS1 G2", note: 8.5, coef: 0.5 }, { titre: "TP", note: 14, coef: null }] }];
            const emp = (x) => createHash("sha256").update(x).digest("hex").slice(0, 16);
            const faire = (support) => C.TYPES.flatMap(([t]) => cas.map((c) => emp(C.construireConsigne({ ...base, type: t, ...support, ...c }))));
            dire([faire({}), faire({ support: "fichiers" })]);
        """)
        self.assertEqual(r[0], AVANT)
        self.assertEqual(r[1], AVANT)

    def commun(self, textes):
        self.assertEqual(list(textes), ["quiz", "fiche", "blanc", "explique"])
        for nom, texte in textes.items():
            with self.subTest(type=nom):
                self.assertIn("Matière : R3.08 Probabilités\n", texte)
                self.assertIn("- Appuie-toi sur les documents de ce notebook et cite à chaque fois celui que tu utilises.\n", texte)
                self.assertIn("- Si une réponse n'y est pas, dis-le clairement avant de répondre autrement.", texte)
                for absent in ("joint", "Annales DS 2025.pdf", "CM3.pptx", "aucun fichier"):
                    self.assertNotIn(absent, texte)

    def test_avec_un_ds(self):
        r = self.node("dire([tous({ notion: ' loi de Poisson ' }), tous({ documents: [docs[1]] }), tous({ documents: [] })]);")
        for textes in r:
            self.commun(textes)
        avec, sans_annales, vide = r
        for texte in avec.values():
            self.assertTrue(texte.startswith("Je prépare un DS et je veux réviser avec toi.\n"))
            self.assertIn("Épreuve : DS2 - R308 Probabilités, le mercredi 23 décembre 2026 à 8h00", texte)
            self.assertIn("programme exact du DS : ne l'invente pas", texte)
        self.assertIn("style des annales du notebook", avec["blanc"])
        self.assertIn("1 h 30", avec["blanc"])
        self.assertIn("Explique-moi : loi de Poisson\n", avec["explique"])
        self.assertIn("tiré des documents de ce notebook", avec["explique"])
        for textes in (sans_annales, vide):
            self.assertIn("Je n'ai pas d'annales : inspire-toi des exercices des documents de ce notebook", textes["blanc"])

    def test_sans_ds(self):
        r = self.node("dire([tous(SANS_DS), tous({ ...SANS_DS, documents: [] })]);")
        for textes in r:
            self.commun(textes)
            for nom, texte in textes.items():
                with self.subTest(type=nom):
                    self.assertTrue(texte.startswith("Je veux réviser ce cours avec toi.\nMatière : R3.08 Probabilités\n"))
                    for absent in ("Épreuve", "tenir en", "programme exact", "vrai DS", "un DS et"):
                        self.assertNotIn(absent, texte)
                    self.assertNotIn("DS", texte.replace("DS blanc", ""))
            self.assertIn("Fais-moi passer un DS blanc.", textes["blanc"])


if __name__ == "__main__":
    unittest.main()
