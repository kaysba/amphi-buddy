"""Gemini Notebook côté page : la vérification en arrière-plan, l'envoi automatique, et tout cocher ou décocher."""
import unittest

from tests.test_notebook_front import PREAMBULE, Front, net

# Un notebook à jour d'un document. `chez` : ce que Google répond à la vérification (rien : tout va bien).
CARNET = PREAMBULE + """
    D.reglages.intervalle = 60;
    let docs = [doc("1", "envoye")], plus = {}, chez = null;
    const reponse = () => vue(docs, { lien: "https://notebook.google.com/notebook/nb-1", ...plus });
    routes["/api/notebook/cours"] = (chemin) => (chemin.includes("verifier=1") && chez ? chez() : reponse());
    routes["/api/notebook/envoyer"] = () => ({ envoi: null });
    routes["/api/notebook/envoi"] = () => ({ envoi: null });
    routes["/api/notebook/oublier"] = () => ({ ok: true });
    const PERDU = () => ({ ...reponse(), panne: { code: "introuvable", message: "Ce notebook n'existe plus." } });
    const verifs = () => appels.filter((a) => a.includes("verifier=1")).length;
    const revenir = () => { ecoutes.visibilitychange?.(); ecoutes.focus?.(); };
    const ligne = async (options) => { const z = zone(); ligneNotebook(z, COURS, options); await jusqua(() => z.innerHTML); return z; };
"""


class VerificationTest(Front):
    PREAMBULE = CARNET

    def test_suppression_vue_au_chargement(self):
        r = self.node("""
            chez = () => pause(40).then(PERDU);
            const z = await ligne();
            const avant = z.innerHTML;
            await jusqua(() => z.innerHTML.includes("accessible"));
            dire({ avant, apres: z.innerHTML, appels });
        """)
        self.assertIn("Ton notebook contient 1 document.", r["avant"])          # tout de suite, d'après le suivi
        self.assertIn("Ton notebook n'est plus accessible.", net(r["apres"]))
        self.assertIn('data-nbk="nouveau">Créer un nouveau notebook</button>', r["apres"])
        self.assertNotIn("Ouvrir mon notebook", r["apres"])
        self.assertEqual(r["appels"], ["GET /api/notebook/cours?id=105", "GET /api/notebook/cours?id=105&verifier=1"])

    def test_suppression_vue_au_retour_sur_l_onglet(self):
        r = self.node("""
            const z = await ligne();
            await jusqua(() => verifs() === 1);
            await pause(80);
            chez = PERDU;
            revenir();                                        // les deux événements arrivent ensemble
            await jusqua(() => z.innerHTML.includes("accessible"));
            await pause(120);
            dire({ verifs: verifs(), oublis: appels.filter((a) => a.includes("oublier")).length });
        """)
        self.assertEqual(r, {"verifs": 2, "oublis": 0})

    def test_une_toutes_les_dix_secondes_sans_perdre_le_retour(self):
        r = self.node("""
            D.reglages.intervalle = 250;
            const z = await ligne();
            await jusqua(() => verifs() === 1);
            chez = PERDU;
            revenir(); revenir(); revenir();                  // trop tôt : pas tout de suite
            await pause(60);
            const trop_tot = verifs();
            await jusqua(() => z.innerHTML.includes("accessible"));
            await pause(300);
            dire({ trop_tot, a_la_fin: verifs() });
        """)
        self.assertEqual(r, {"trop_tot": 1, "a_la_fin": 2})

    def test_la_recherche_n_en_lance_pas_et_un_seul_ecouteur(self):
        r = self.node("""
            await ligne();
            await jusqua(() => verifs() === 1);
            await pause(90);                                   // le délai est passé : une arrivée revérifierait
            for (let i = 0; i < 4; i++) await ligne({ arrivee: false });
            await pause(30);
            const redessins = verifs();
            await ligne({ arrivee: true });
            await jusqua(() => verifs() === 2);
            dire({ redessins, poses });
        """)
        self.assertEqual(r, {"redessins": 1, "poses": {"visibilitychange": 1, "focus": 1}})

    def test_le_focus_reste_dans_la_ligne_redessinee(self):
        r = self.node("""
            const rendu = [], lien = { dataset: {} };          // « Ouvrir mon notebook » : un lien, sans data-nbk
            chez = () => pause(40).then(PERDU);
            const z = zone();
            z.contains = (el) => el === lien && z.innerHTML.includes("Ouvrir mon notebook");
            z.querySelector = (s) => ({ focus: () => rendu.push(s) });
            globalThis.document.activeElement = lien;
            ligneNotebook(z, COURS);
            await jusqua(() => z.innerHTML.includes("accessible"));
            dire(rendu);
        """)
        self.assertEqual(r, ["[data-nbk], a"])

    def test_google_ne_repond_pas_rien_ne_change(self):
        for cas in ('({ ...reponse(), panne: { code: "indisponible", message: "Gemini Notebook ne répond pas." } })',
                    '({ statut: 500, error: "boum" })'):
            with self.subTest(cas=cas):
                r = self.node(f"""
                    chez = () => {cas};
                    const z = await ligne();
                    const avant = z.innerHTML;
                    await jusqua(() => verifs() === 1);
                    await pause(40);
                    dire({{ pareil: z.innerHTML === avant, html: z.innerHTML, toasts }});
                """)
                self.assertTrue(r["pareil"], r["html"])
                self.assertEqual(r["toasts"], [])

    def test_le_nombre_suit_les_documents_retires_chez_google(self):
        r = self.node("""
            docs = [doc("1", "envoye"), doc("2", "envoye")];
            chez = async () => { await pause(40); docs = [doc("1", "envoye"), doc("2", "retire")]; return reponse(); };
            const z = await ligne();
            const avant = z.innerHTML;
            await jusqua(() => z.innerHTML.includes("1 document."));
            dire(avant);
        """)
        self.assertIn("Ton notebook contient 2 documents.", r)

    def test_rien_pendant_un_envoi_ni_onglet_cache(self):
        r = self.node("""
            plus = { envoi: { ...envoi({ 9: "en_cours" }), cours: 999 } };   // pour une autre matière
            await ligne();
            await pause(90);
            revenir();
            await pause(40);
            const pendant = verifs();
            plus = {};                                          // fini : la relecture locale le dit, puis on vérifie
            await pause(90);
            globalThis.document.hidden = true;
            revenir();
            await pause(40);
            const cache = verifs();
            globalThis.document.hidden = false;
            revenir();
            await jusqua(() => verifs() === 1);
            dire({ pendant, cache });
        """)
        self.assertEqual(r, {"pendant": 0, "cache": 0})

    def test_une_reponse_arrivee_apres_un_envoi_est_ignoree(self):
        r = self.node("""
            let lacher;
            chez = () => new Promise((ok) => { lacher = ok; });
            routes["/api/notebook/envoyer"] = () => ({ envoi: envoi({ 2: "en_attente" }) });
            const z = await ligne();
            await jusqua(() => lacher);
            await D.envoyer(105, ["2"]);
            lacher(PERDU());
            await pause(30);
            dire({ html: z.innerHTML, perdu: D.perdu(105) });
        """)
        self.assertEqual(r["perdu"], False)
        self.assertIn("Envoi : 0 sur 1.", r["html"])

    def test_la_fenetre_reprend_une_verification_de_moins_de_dix_secondes(self):
        r = self.node("""
            D.reglages.intervalle = 10000;
            await ligne();
            await jusqua(() => verifs() === 1);
            const f = fenetre();
            await jusqua(() => f.corps.includes("data-cle"));
            dire(verifs());
        """)
        self.assertEqual(r, 1)

    def test_creer_un_nouveau_notebook_depuis_la_ligne(self):
        r = self.node("""
            chez = PERDU;
            const z = await ligne({ ouvrir, confirmer: async (q) => { confirmations.push(q); return oui; } });
            await jusqua(() => z.innerHTML.includes("accessible"));
            oui = false;
            z.clic("nouveau");
            await pause(30);
            const refuse = { posts: corps.length, fenetres: fenetres.length };
            oui = true;
            chez = null;
            routes["/api/notebook/oublier"] = () => { docs = [doc("1")]; plus = { lien: null }; return { ok: true }; };
            z.clic("nouveau");
            await jusqua(() => fenetres.length === 1 && fenetres[0].corps.includes("data-cle"));
            dire({ refuse, corps, choix: fenetres[0].corps, ligne: z.innerHTML, demandes: confirmations.length });
        """)
        self.assertEqual(r["refuse"], {"posts": 0, "fenetres": 0})
        self.assertEqual(r["corps"], [{"cours": 105}])
        self.assertEqual(r["demandes"], 2)
        self.assertIn("1 document peut aller", r["ligne"])


class AutomatiqueTest(Front):
    PREAMBULE = CARNET + """
        docs = [doc("1", "envoye"), doc("2"), doc("3")];
        plus = { auto: true };
        routes["/api/notebook/envoyer"] = () => ({ envoi: envoi({ 2: "en_attente", 3: "en_attente" }) });
        routes["/api/notebook/auto"] = () => ({ ok: true });
    """

    def test_part_a_l_ouverture_apres_la_verification(self):
        r = self.node("""
            await ligne();
            await jusqua(() => toasts.length);
            await ligne({ arrivee: false });
            await pause(40);
            dire({ appels: appels.slice(0, 3), corps, toasts });
        """)
        self.assertEqual(r["appels"], ["GET /api/notebook/cours?id=105", "GET /api/notebook/cours?id=105&verifier=1",
                                       "POST /api/notebook/envoyer"])
        self.assertEqual(r["corps"], [{"cours": 105, "auto": True}])
        self.assertEqual(r["toasts"], ["Envoi de 2 nouveaux documents"])

    def test_la_ligne_suit_l_envoi_automatique_sans_attendre_une_minute(self):
        r = self.node("""
            D.reglages.suiviAuto = 20;
            const z = await ligne();
            await jusqua(() => z.innerHTML.includes("Envoi : 0 sur 2."));
            docs = [doc("1", "envoye"), doc("2", "envoye"), doc("3", "envoye")];
            plus = { auto: true, envoi: envoi({ 2: "envoye", 3: "envoye" }, "fini") };
            await jusqua(() => z.innerHTML.includes("contient 3 documents."));
            dire(true);
        """)
        self.assertTrue(r)

    def test_rien_si_coupe_perdu_ou_sans_reponse(self):
        for cas in ('plus = { auto: false }', 'chez = PERDU', 'docs = [doc("1", "envoye"), doc("2", "modifie"), doc("3", "retire")]',
                    'chez = () => ({ ...reponse(), panne: { code: "indisponible", message: "boum" } })',
                    'chez = () => ({ statut: 500, error: "boum" })'):
            with self.subTest(cas=cas):
                r = self.node(f"""
                    {cas};
                    await ligne();
                    await jusqua(() => verifs() === 1);
                    await pause(40);
                    dire({{ corps, toasts }});
                """)
                self.assertEqual(r, {"corps": [], "toasts": []})

    def test_case_dans_la_fenetre(self):
        r = self.node("""
            plus = { auto: false };
            const f = fenetre();
            await jusqua(() => f.corps.includes("data-cle"));
            const avant = { corps: f.corps, note: f.noeuds["#nbk-auto-note"]?.hidden };
            f.regler("nbk-auto", true);
            await jusqua(() => f.texte("#nbk-annonce").includes("décoches"));
            const active = { corps: corps.at(-1), note: f.noeuds["#nbk-auto-note"].hidden, dit: f.texte("#nbk-annonce") };
            routes["/api/notebook/auto"] = () => ({ statut: 500, error: "boum" });
            f.regler("nbk-auto", false);
            await jusqua(() => f.texte("#nbk-erreur"));
            dire({ avant, active, remise: f.noeuds["#nbk-auto"].checked, erreur: f.texte("#nbk-erreur") });
        """)
        self.assertIn("Envoyer tout seul les nouveaux documents de cette matière", r["avant"]["corps"])
        self.assertIn('id="nbk-auto-note" hidden', r["avant"]["corps"])
        self.assertEqual(r["active"]["corps"], {"cours": 105, "actif": True})
        self.assertFalse(r["active"]["note"])
        self.assertIn("décoches", r["active"]["dit"])
        self.assertEqual((r["remise"], r["erreur"]), (True, "boum"))

    def test_la_case_reste_visible_si_le_reglage_est_garde(self):
        r = self.node("""
            plus = { lien: null, auto: true };             // notebook oublié, réglage resté actif
            const f = fenetre();
            await jusqua(() => f.corps.includes("data-cle"));
            dire(f.corps);
        """)
        self.assertIn('id="nbk-auto" checked', r)
        self.assertNotIn('id="nbk-auto-note" hidden', r)

    def test_pas_de_case_sans_notebook(self):
        r = self.node("""
            plus = { lien: null };
            const f = fenetre();
            await jusqua(() => f.corps.includes("data-cle"));
            dire(f.corps);
        """)
        self.assertNotIn("nbk-auto", r)

    def test_apres_un_envoi_automatique_la_fenetre_montre_surtout_les_echecs(self):
        for etats, attendu in (('{ 2: "envoye", 3: "envoye" }', 'data-cle="1"'), ('{ 2: "envoye", 3: "echec" }', "Doc 3 : introuvable sur Moodle")):
            with self.subTest(etats=etats):
                r = self.node(f"""
                    await ligne();
                    await jusqua(() => toasts.length);
                    plus = {{ auto: true, envoi: envoi({etats}, "fini") }};
                    docs = [doc("1", "envoye"), doc("2", "envoye"), doc("3", "envoye")];
                    await pause(90);
                    const f = fenetre();
                    await jusqua(() => f.pied.includes("data-nbk") && !f.corps.includes("skel"));
                    dire(f.corps);
                """)
                self.assertIn(attendu, r)


class CocherTest(Front):
    PREAMBULE = PREAMBULE + """
        const ETATS = ["nouveau", "modifie", "envoye", "traitement", "refuse", "retire", "echec"];
        let documents = ETATS.map((e, i) => doc(String(i), e));
        routes["/api/notebook/cours"] = () => vue(documents);
        routes["/api/notebook/envoyer"] = () => ({ envoi: envoi({ 0: "envoye" }, "fini") });
        const coches = (f) => f.cases().filter((c) => c.checked).map((c) => c.dataset.cle);
        const gris = (f) => [f.noeuds['[data-nbk="tout"]'].attrs["aria-disabled"], f.noeuds['[data-nbk="rien"]'].attrs["aria-disabled"]];
    """

    def test_tout_cocher_puis_tout_decocher(self):
        r = self.node("""
            const f = fenetre();
            await jusqua(() => f.corps.includes("data-cle"));
            const depart = { coches: coches(f), corps: f.corps }, dits = () => f.noeuds["#nbk-annonce"].dits.length;
            let n = dits();
            f.clic("tout");
            const tout = { coches: coches(f), compte: f.texte("#nbk-compte"), bouton: f.texte("#nbk-envoyer"), gris: gris(f), annonces: dits() - n };
            n = dits();
            f.clic("tout");                                     // sans effet : rien n'est redit
            const encore = dits() - n;
            f.clic("rien");
            const rien = { coches: coches(f), compte: f.texte("#nbk-compte"), grise: f.noeuds["#nbk-envoyer"].disabled, gris: gris(f), annonces: dits() - n };
            f.clic("tout");
            const pareil = f.corps === depart.corps;
            f.clic("envoyer");
            await jusqua(() => corps.length);
            dire({ depart: depart.coches, tout, encore, rien, pareil, envoyes: corps[0].cles });
        """)
        self.assertEqual(r["depart"], ["0", "1"])                    # le choix d'ouverture ne change pas
        self.assertEqual(r["tout"], {"coches": ["0", "1", "5", "6"], "compte": "4 documents choisis.", "bouton": "Envoyer 4 documents",
                                     "gris": ["true", "false"], "annonces": 1})
        self.assertEqual(r["encore"], 0)
        self.assertEqual(r["rien"], {"coches": [], "compte": "Aucun document choisi.", "grise": True, "gris": ["false", "true"], "annonces": 1})
        self.assertTrue(r["pareil"], "la liste n'est pas redessinée")
        self.assertEqual(r["envoyes"], ["0", "1", "5", "6"])

    def test_plus_de_cinquante(self):
        r = self.node("""
            documents = Array.from({ length: 55 }, (_, i) => doc(String(i), "nouveau", { coche: i < 50 }));
            const f = fenetre();
            await jusqua(() => f.corps.includes("data-cle"));
            f.clic("tout");
            const trop = f.texte("#nbk-trop");
            f.clic("rien");
            dire({ trop, apres: f.texte("#nbk-trop"), pied: f.pied });
        """)
        self.assertIn("accepte 50 documents en gratuit", r["trop"])
        self.assertEqual(r["apres"], "")

    def test_les_deux_boutons_sont_au_dessus_de_la_liste(self):
        r = self.node("""
            const f = fenetre();
            await jusqua(() => f.corps.includes("data-cle"));
            dire(f.corps);
        """)
        self.assertLess(r.index('data-nbk="tout"'), r.index('data-nbk="rien"'))
        self.assertLess(r.index('data-nbk="rien"'), r.index("rev-docs"))
        self.assertIn('data-nbk="tout" aria-disabled="false">Tout cocher</button>', r)


if __name__ == "__main__":
    unittest.main()
