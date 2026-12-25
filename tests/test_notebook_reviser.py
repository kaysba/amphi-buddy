"""« Réviser dans mon notebook » : le bouton de la page d'un DS et la fenêtre de consigne."""
import unittest

from tests.test_notebook_front import PREAMBULE, Front

COMMUN = PREAMBULE + """
    D.reglages.intervalle = 60;
    const LIEN = "https://notebook.google.com/notebook/nb-1";
    let docs = [doc("1", "envoye", { cat: "Examen" }), doc("2", "envoye")], plus = {}, chez = null;
    const reponse = () => vue(docs, { lien: LIEN, ...plus });
    routes["/api/notebook/cours"] = (chemin) => (chemin.includes("verifier=1") && chez ? chez() : reponse());
    const DS = { title: "DS2 - R308 Probabilités G03", s: new Date(2026, 11, 23, 8), e: new Date(2026, 11, 23, 9, 30) };
"""


class PageDSTest(Front):
    PREAMBULE = COMMUN + """
        const { boutonNotebook } = await import("./features/notebook/entree.js");
        let principal = null;                                  // « Réviser avec mon IA » reste-t-il le bouton principal ?
        const bloc = async () => {
          const z = zone();
          boutonNotebook(z, COURS, { ds: () => DS, principal: (oui) => { principal = oui; } });
          await jusqua(() => appels.length);
          await pause(30);
          return z;
        };
    """

    def test_sans_notebook_rien_ne_change(self):
        r = self.node("""
            plus = { lien: null };
            const z = await bloc();
            const sans = { html: z.innerHTML, principal, appels: appels.length };
            state.me = {};
            const y = zone();
            boutonNotebook(y, COURS, { ds: () => DS, principal: () => { throw new Error("appelé"); } });
            await pause(20);
            dire({ sans, desactive: y.innerHTML, appels: appels.length });
        """)
        self.assertEqual(r["sans"], {"html": "", "principal": True, "appels": 1})
        self.assertEqual((r["desactive"], r["appels"]), ("", 1))

    def test_avec_un_notebook(self):
        r = self.node("""
            const z = await bloc();
            const ajour = { html: z.innerHTML, principal };
            docs = [doc("1", "envoye"), doc("3"), doc("4", "modifie")];
            await D.relire(105);
            const nouveautes = z.innerHTML;
            plus = { connecte: false };
            await D.relire(105);
            const coupe = z.innerHTML;
            plus = { envoi: envoi({ 3: "en_cours" }) };
            await D.relire(105);
            dire({ ajour, nouveautes, coupe, pendant: z.innerHTML });
        """)
        self.assertIn('class="btn primary" type="button" data-nbk="reviser">Réviser dans mon notebook</button>', r["ajour"]["html"])
        self.assertFalse(r["ajour"]["principal"])
        self.assertNotIn("Envoyer les nouveautés", r["ajour"]["html"])
        self.assertIn(">1 nouveau, 1 modifié.<", r["nouveautes"])
        self.assertIn('data-nbk="envoyer">Envoyer les nouveautés</button>', r["nouveautes"])
        self.assertNotIn("Envoyer les nouveautés", r["coupe"])                  # pas connecté : rien à envoyer d'ici
        self.assertIn('data-nbk="reviser"', r["coupe"])
        self.assertIn("Envoi : 0 sur 1.", r["pendant"])
        self.assertNotIn("Envoyer les nouveautés", r["pendant"])

    def test_notebook_disparu(self):
        r = self.node("""
            chez = () => ({ ...reponse(), panne: { code: "introuvable", message: "Ce notebook n'existe plus." } });
            const z = await bloc();
            await jusqua(() => z.innerHTML.includes("accessible"));
            dire({ html: z.innerHTML, principal });
        """)
        self.assertNotIn('data-nbk="reviser"', r["html"])
        self.assertIn('data-nbk="nouveau">Créer un nouveau notebook</button>', r["html"])
        self.assertTrue(r["principal"], "« Réviser avec mon IA » redevient le bouton principal")

    def test_apres_un_notebook_oublie_le_focus_reste_sur_la_page(self):
        r = self.node("""
            let rendu = 0;
            chez = () => ({ ...reponse(), panne: { code: "introuvable", message: "x" } });
            routes["/api/notebook/oublier"] = () => { plus = { lien: null }; chez = null; return { ok: true }; };
            const z = zone();
            z.parentElement = { querySelector: () => ({ focus: () => { rendu++; } }) };     // « Réviser avec mon IA »
            boutonNotebook(z, COURS, { ds: () => DS, principal: () => {}, ouvrir, confirmer: async () => true });
            await jusqua(() => z.innerHTML.includes("accessible"));
            z.clic("nouveau");
            await jusqua(() => fenetres[0]?.corps.includes("data-cle"));
            fenetres[0].close();
            dire({ html: z.innerHTML, rendu });
        """)
        self.assertEqual(r, {"html": "", "rendu": 1})

    def test_une_erreur_laisse_la_page_comme_avant(self):
        r = self.node("""
            routes["/api/notebook/cours"] = () => ({ statut: 500, error: "boum" });
            const z = await bloc();
            dire({ html: z.innerHTML, principal, toasts });
        """)
        self.assertEqual(r, {"html": "", "principal": True, "toasts": []})


class ReviserTest(Front):
    PREAMBULE = COMMUN + """
        const R = await import("./features/notebook/reviser.js");
        const etapes = [];
        let libere, refuse = false;
        const copier = (texte) => { etapes.push("copie demandée"); return new Promise((ok) => { libere = () => { etapes.push("copiée"); ok(!refuse); }; }).then((v) => v); };
        const onglet = (adresse) => etapes.push(`onglet ${adresse}`);
        const reviser = async (options = {}) => {
          await R.ouvrirRevisionNotebook(COURS, { ouvrir, copier, onglet, ds: DS, ...options });
          const f = fenetres.at(-1);
          await jusqua(() => f.noeuds["#nbkr-consigne"]?.value);
          return { f, texte: () => f.noeuds["#nbkr-consigne"].value, html: () => f.options.html + f.corps };
        };
    """

    def test_les_quatre_types_et_la_notion(self):
        r = self.node("""
            const { f, texte, html } = await reviser();
            const sorties = { depart: texte(), html: html(), cache: f.noeuds["#nbkr-notion"].hidden };
            for (const t of ["fiche", "blanc", "explique"]) { f.saisir({ name: "nbkr-type", value: t }); sorties[t] = texte(); }
            sorties.visible = !f.noeuds["#nbkr-notion"].hidden;
            f.saisir({ id: "nbkr-champ", value: "loi de Poisson" });
            sorties.notion = texte();
            dire(sorties);
        """)
        for type_ in ("Quiz", "Fiche de révision", "DS blanc", "Explique-moi", "Quelle notion ?"):
            self.assertIn(type_, r["html"])
        self.assertNotIn("Ajouter mes notes", r["html"])
        self.assertIn("Fais-moi un quiz.", r["depart"])
        self.assertIn("documents de ce notebook", r["depart"])
        self.assertIn("Épreuve : DS2 - R308 Probabilités", r["depart"])
        self.assertIn("style des annales du notebook", r["blanc"])
        self.assertEqual((r["cache"], r["visible"]), (True, True))
        self.assertIn("Explique-moi : loi de Poisson", r["notion"])

    def test_annales_seulement_si_elles_sont_dans_le_notebook(self):
        r = self.node("""
            docs = [doc("1", "nouveau", { cat: "Examen" }), doc("2", "envoye")];
            const { f, texte } = await reviser();
            f.saisir({ name: "nbkr-type", value: "blanc" });
            dire(texte());
        """)
        self.assertIn("Je n'ai pas d'annales", r)

    def test_une_annale_modifiee_est_toujours_dans_le_notebook(self):
        r = self.node("""
            docs = [doc("1", "modifie", { cat: "Examen" }), doc("2", "envoye")];
            const { f, texte } = await reviser();
            f.saisir({ name: "nbkr-type", value: "blanc" });
            dire(texte());
        """)
        self.assertIn("style des annales du notebook", r)

    def test_sans_ds(self):
        r = self.node("""
            const { f, texte, html } = await reviser({ ds: null });
            const quiz = texte();
            f.saisir({ name: "nbkr-type", value: "blanc" });
            dire({ quiz, blanc: texte(), html: html() });
        """)
        self.assertTrue(r["quiz"].startswith("Je veux réviser ce cours avec toi."))
        self.assertNotIn("Épreuve", r["blanc"])
        self.assertIn("Fais-moi passer un DS blanc.", r["blanc"])
        self.assertIn("DS blanc", r["html"])

    def test_une_consigne_modifiee_n_est_pas_remplacee(self):
        r = self.node("""
            const { f, texte } = await reviser();
            f.saisir({ id: "nbkr-consigne", value: "Mon texte à moi" });
            f.noeuds["#nbkr-consigne"].value = "Mon texte à moi";
            f.saisir({ name: "nbkr-type", value: "fiche" });
            const garde = { texte: texte(), note: f.noeuds["#nbkr-modifiee"].hidden };
            f.clic("refaire");
            dire({ garde, refaite: texte(), note: f.noeuds["#nbkr-modifiee"].hidden });
        """)
        self.assertEqual(r["garde"], {"texte": "Mon texte à moi", "note": False})
        self.assertIn("Fais-moi une fiche de révision.", r["refaite"])
        self.assertTrue(r["note"])

    def test_la_copie_finit_avant_l_ouverture_de_l_onglet(self):
        r = self.node("""
            const { f } = await reviser();
            const avant = f.noeuds["#nbkr-lien"]?.hidden;
            f.clic("copier");
            await pause(30);
            const pendant = [...etapes];
            libere();
            await jusqua(() => f.texte("#nbkr-etat"));
            dire({ avant, pendant, etapes, etat: f.texte("#nbkr-etat"), lien: f.noeuds["#nbkr-lien"].hidden, html: f.options.html });
        """)
        self.assertEqual(r["pendant"], ["copie demandée"])
        self.assertEqual(r["etapes"], ["copie demandée", "copiée", "onglet https://notebook.google.com/notebook/nb-1"])
        self.assertEqual(r["etat"], "Consigne copiée. Colle-la dans ton notebook avec Ctrl+V.")
        self.assertEqual(r["lien"], False)
        self.assertIn('href="https://notebook.google.com/notebook/nb-1" target="_blank" rel="noopener noreferrer"', r["html"])

    def test_apres_un_changement_la_copie_n_est_plus_annoncee(self):
        r = self.node("""
            const { f } = await reviser();
            f.clic("copier");
            libere();
            await jusqua(() => f.texte("#nbkr-etat"));
            f.saisir({ name: "nbkr-type", value: "blanc" });
            dire({ etat: f.texte("#nbkr-etat"), lien: f.noeuds["#nbkr-lien"].hidden });
        """)
        self.assertEqual(r, {"etat": "", "lien": False})

    def test_copie_refusee_le_texte_est_selectionne(self):
        r = self.node("""
            refuse = true;
            const { f } = await reviser();
            f.clic("copier");
            libere();
            await jusqua(() => f.texte("#nbkr-etat"));
            dire({ etapes, etat: f.texte("#nbkr-etat"), choisi: f.noeuds["#nbkr-consigne"].selectionne, lien: f.noeuds["#nbkr-lien"].hidden });
        """)
        self.assertEqual(r["etapes"], ["copie demandée", "copiée"])            # pas d'onglet : il faut d'abord Ctrl+C
        self.assertIn("refusé la copie", r["etat"])
        self.assertEqual((r["choisi"], r["lien"]), (True, False))


if __name__ == "__main__":
    unittest.main()
