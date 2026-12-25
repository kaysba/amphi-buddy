"""Gemini Notebook depuis Ressources : la ligne sous le titre, la fenêtre d'envoi et le suivi. Modules du front sous Node."""
import unittest

from tests.test_page_ds import NodeTest


def net(html):
    """Une apostrophe échappée ou non : la même à l'écran."""
    return html.replace("&#39;", "'")


# Une page sans DOM : un faux serveur (`routes`), une fausse zone pour la ligne et une fausse modale pour la fenêtre.
PREAMBULE = """
    const memoire = {}, toasts = [], appels = [], corps = [];
    globalThis.sessionStorage = { getItem: (k) => memoire[k] ?? null, setItem: (k, v) => { memoire[k] = v; },
                                  removeItem: (k) => { delete memoire[k]; } };
    const toast = { set textContent(v) { toasts.push(v); }, classList: { add() {}, remove() {} } };
    const ecoutes = {}, poses = {};
    const poser = (type, f) => { ecoutes[type] = f; poses[type] = (poses[type] || 0) + 1; };
    globalThis.document = { querySelector: (s) => (s === "#toast" ? toast : null), activeElement: null, body: {}, hidden: false, addEventListener: poser };
    globalThis.addEventListener = poser;
    globalThis.location = { search: "", pathname: "/", hash: "#/ressources", assign: (u) => { globalThis.parti = u; } };
    const routes = {};
    globalThis.fetch = async (chemin, o) => {
      appels.push(`${o?.method || "GET"} ${chemin}`);
      if (o?.body) corps.push(JSON.parse(o.body));
      const route = routes[chemin.split("?")[0]];
      if (!route) throw new Error(`route non prévue : ${chemin}`);
      const r = await route(chemin);
      const statut = r.statut || 200;
      return { ok: statut < 400, status: statut, headers: { get: () => "application/json" }, json: async () => r };
    };
    const COURS = { id: 105, name: "R3.06 Architecture des réseaux", short: "R3.06", url: "https://moodle.exemple/course/105" };
    const doc = (cle, etat = "nouveau", autres = {}) => ({ cle, titre: `Doc ${cle}`, nom: `doc-${cle}.pdf`, cat: "CM",
      taille: 2048, etat, raison: "", coche: etat === "nouveau" || etat === "modifie", ...autres });
    const vue = (documents, autres = {}) => ({ connecte: true, titre: "R3.06 Architecture des réseaux (Amphi Buddy)",
      lien: null, auto: false, documents, anciens: [], occupees: documents.filter((d) => d.etat === "envoye").length,
      compte: { envoyes: documents.filter((d) => d.etat === "envoye").length, nouveaux: documents.filter((d) => d.etat === "nouveau").length,
                modifies: documents.filter((d) => d.etat === "modifie").length }, panne: null, envoi: null, ...autres });
    const envoi = (etats, etat = "en_cours", autres = {}) => ({ cours: 105, etat, total: Object.keys(etats).length, message: "",
      faits: Object.values(etats).filter((e) => !["en_attente", "en_cours"].includes(e)).length,
      documents: Object.fromEntries(Object.entries(etats).map(([c, e]) => [c, { etat: e, raison: e === "echec" ? "introuvable sur Moodle" : "" }])),
      ...autres });
    const pause = (ms = 25) => new Promise((ok) => setTimeout(ok, ms));
    const jusqua = async (condition) => { for (let i = 0; i < 200; i++) { if (condition()) return; await pause(5); } throw new Error("jamais : " + condition); };

    const zone = () => {
      const ecoutes = {};
      return { innerHTML: "", isConnected: true, addEventListener: (t, f) => { ecoutes[t] = f; },
        clic: (a) => ecoutes.click({ target: { closest: () => ({ dataset: { nbk: a } }) } }) };
    };
    const fenetres = [];
    const noeud = () => ({ innerHTML: "", value: "", max: 0, disabled: false, hidden: false, checked: false, attrs: {}, dits: [],
      get textContent() { return this.dits.at(-1) || ""; }, set textContent(v) { this.dits.push(v); },
      focus() { globalThis.foyer = this; }, select() { this.selectionne = true; }, setAttribute(k, v) { this.attrs[k] = v; },
      getAttribute(k) { return this.attrs[k] ?? null; } });
    const ouvrir = (options) => {
      const noeuds = {}, ecoutes = {};
      let liste = { html: null, cases: [] };
      // Les cases de la liste, lues dans le HTML du corps et gardées tant qu'il ne change pas.
      const cases = () => {
        const html = noeuds["#nbk-corps"]?.innerHTML || "";
        if (html !== liste.html) liste = { html, cases: [...html.matchAll(/<input type="checkbox" data-cle="([^"]*)"([^>]*)>/g)]
          .map(([, cle, reste]) => Object.assign(noeud(), { dataset: { cle }, checked: reste.includes("checked"), disabled: reste.includes("disabled") })) };
        return liste.cases;
      };
      const box = { isConnected: true, innerHTML: options.html, addEventListener: (t, f) => { ecoutes[t] = f; },
        querySelector: (s) => (noeuds[s] ||= noeud()), querySelectorAll: () => cases().filter((c) => !c.disabled) };
      const f = { box, noeuds, options, close: () => { if (!box.isConnected) return; box.isConnected = false; options.onClose?.(); },
        clic: (a) => ecoutes.click({ target: { closest: () => ({ dataset: { nbk: a } }) } }),
        cases, cocher: (cle, checked) => { const c = cases().find((x) => x.dataset.cle === cle); if (c) c.checked = checked;
          ecoutes.change({ target: { dataset: { cle }, checked } }); },
        regler: (id, checked) => { const c = box.querySelector(`#${id}`); c.checked = checked; ecoutes.change({ target: Object.assign(c, { id, dataset: {} }) }); },
        saisir: (target) => ecoutes.input({ target: { dataset: {}, ...target } }),
        texte: (s) => noeuds[s]?.textContent || "",
        get corps() { return noeuds["#nbk-corps"]?.innerHTML || ""; }, get pied() { return noeuds["#nbk-pied"]?.innerHTML || ""; } };
      fenetres.push(f);
      return f;
    };
    const V = await import("./features/notebook/vues.js");
    const D = await import("./features/notebook/donnees.js");
    const { ligneNotebook } = await import("./features/notebook/entree.js");
    const { ouvrirEnvoi } = await import("./features/notebook/modale.js");
    const { state } = await import("./core/state.js");
    state.me = { notebook: { connecte: true } };
    let oui = true;
    const confirmations = [];
    const fenetre = (autres = {}) => { ouvrirEnvoi(COURS, { ouvrir, delai: 5, confirmer: async (q) => { confirmations.push(q); return oui; }, ...autres }); return fenetres.at(-1); };
    const dire = (x) => process.stdout.write(JSON.stringify(x), () => process.exit(0));
"""


class Front(NodeTest):
    PREAMBULE = PREAMBULE


# ── 1. La ligne ──────────────────────────────────────────────
class LigneTest(Front):
    def test_chaque_situation(self):
        r = self.node("""
            const douze = Array.from({ length: 12 }, (_, i) => doc(String(i), "envoye"));
            const l = (v, o) => V.ligneHTML(v, 105, o);
            dire({
              deconnecte: l(vue([doc("1")], { connecte: false, lien: "about:blank" })),
              sans: l(vue(Array.from({ length: 12 }, (_, i) => doc(String(i))))),
              un: l(vue([doc("1"), doc("2", "refuse")])),
              ajour: l(vue(douze, { lien: "https://notebook.google.com/notebook/nb-1", occupees: 12 })),
              nouveautes: l(vue([doc("1"), doc("2"), doc("3", "modifie")], { lien: "about:blank", occupees: 1 })),
              modifie: l(vue([doc("3", "modifie")], { lien: "about:blank" })),
              encours: l(vue([doc("1")], { envoi: envoi(Object.fromEntries(Array.from({ length: 12 }, (_, i) => [String(i), i < 3 ? "envoye" : "en_attente"]))) })),
              ailleurs: l(vue([doc("1")], { envoi: { ...envoi({ 1: "en_attente" }), cours: 999 } })),
              fini: l(vue([doc("1")], { envoi: envoi({ 1: "envoye" }, "fini") })),
              rien: l(vue([doc("1", "refuse")])), vide: l(vue([])), riendeconnecte: l(vue([], { connecte: false })),
            });
        """)
        self.assertIn("Révise cette matière avec Gemini Notebook.", r["deconnecte"])
        self.assertIn('data-nbk="connecter">Connecter</button>', r["deconnecte"])
        self.assertIn("12 documents peuvent aller dans Gemini Notebook.", r["sans"])
        self.assertIn('data-nbk="creer">Créer mon notebook</button>', r["sans"])
        self.assertIn("1 document peut aller dans Gemini Notebook.", r["un"])
        self.assertIn("Ton notebook contient 12 documents.", r["ajour"])
        self.assertIn('href="https://notebook.google.com/notebook/nb-1" target="_blank" rel="noopener noreferrer"', r["ajour"])
        self.assertEqual(r["ajour"].count("<button"), 1)                 # de quoi rouvrir la fenêtre, sans rien pousser à envoyer
        self.assertIn('data-nbk="voir">Voir les documents</button>', r["ajour"])
        self.assertIn("2 nouveaux, 1 modifié.", r["nouveautes"])
        self.assertIn("Ouvrir mon notebook", r["nouveautes"])
        self.assertIn('data-nbk="envoyer">Envoyer les nouveautés</button>', r["nouveautes"])
        self.assertIn(">1 modifié.<", r["modifie"])
        self.assertIn("Envoi : 3 sur 12.", r["encours"])
        self.assertIn('data-nbk="voir">Voir</button>', r["encours"])
        for cas in ("ailleurs", "fini"):
            self.assertIn("1 document peut aller", r[cas], cas)
        self.assertEqual((r["rien"], r["vide"], r["riendeconnecte"]), ("", "", ""))

    def test_notebook_perdu_et_connexion_refusee(self):
        r = self.node("""
            const v = vue([doc("1", "envoye")], { lien: "about:blank", occupees: 1 });
            dire([V.ligneHTML(v, 105, { perdu: true }),
                  V.ligneHTML(vue([doc("1")], { connecte: false }), 105, { message: "<b>refusé</b>" }),
                  V.ligneHTML(vue([doc("1")], { lien: 'x" onmouseover="y', occupees: 0 }), 105)]);
        """)
        self.assertIn("Ton notebook n'est plus accessible.", net(r[0]))
        self.assertNotIn("contient", r[0])
        self.assertIn('data-nbk="nouveau">Créer un nouveau notebook</button>', r[0])
        self.assertIn("&lt;b&gt;refusé", r[1])
        self.assertIn('href="x&quot; onmouseover=&quot;y"', r[2])

    def test_rien_sans_state_me_notebook(self):
        r = self.node("""
            state.me = {};
            const z = zone();
            ligneNotebook(z, COURS);
            state.me = null;
            ligneNotebook(z, COURS);
            await pause();
            dire([z.innerHTML, appels]);
        """)
        self.assertEqual(r, ["", []])

    def test_la_recherche_ne_relance_aucun_appel(self):
        r = self.node("""
            routes["/api/notebook/cours"] = () => vue([doc("1")]);
            const a = zone();
            ligneNotebook(a, COURS);
            await jusqua(() => a.innerHTML);
            const suivantes = [zone(), zone(), zone()].map((z) => { ligneNotebook(z, COURS); return z.innerHTML; });
            await pause();
            dire({ appels, tout_de_suite: suivantes.every((h) => h === a.innerHTML) });
        """)
        self.assertEqual(r, {"appels": ["GET /api/notebook/cours?id=105"], "tout_de_suite": True})

    def test_une_erreur_ne_casse_rien_et_n_est_pas_redemandee(self):
        for reponse in ('{ statut: 500, error: "boum" }', '{ statut: 503, error: "Moodle", code: "service_indisponible" }'):
            with self.subTest(reponse=reponse):
                r = self.node("""
                    routes["/api/notebook/cours"] = () => (%s);
                    const z = zone();
                    ligneNotebook(z, COURS);
                    await pause();
                    for (let i = 0; i < 5; i++) ligneNotebook(zone(), COURS);
                    await pause();
                    dire([z.innerHTML, appels.length]);
                """ % reponse)
                self.assertEqual(r, ["", 1])

    def test_connecter_revient_sur_la_matiere(self):
        r = self.node("""
            routes["/api/notebook/cours"] = () => vue([doc("1")], { connecte: false });
            routes["/api/notebook/connexion"] = () => ({ url: "https://accounts.exemple/auth" });
            const z = zone();
            ligneNotebook(z, COURS);
            await jusqua(() => z.innerHTML);
            z.clic("connecter");
            await jusqua(() => globalThis.parti);
            dire([appels[1], globalThis.parti, memoire[D.CLE_RETOUR]]);
        """)
        self.assertEqual(r, ["POST /api/notebook/connexion", "https://accounts.exemple/auth", "#/ressources?cours=R3.06"])

    def test_pendant_un_envoi_la_ligne_se_relit(self):
        r = self.node("""
            let n = 0;
            routes["/api/notebook/cours"] = () => (++n < 3 ? vue([doc("1")], { envoi: envoi({ 1: "en_cours" }) })
                                                             : vue([doc("1", "envoye")], { lien: "about:blank", occupees: 1 }));
            const z = zone();
            ligneNotebook(z, COURS, { delai: 5 });
            await jusqua(() => z.innerHTML.includes("contient"));
            await pause();
            const apres = appels.length;
            const parti = zone();
            routes["/api/notebook/cours"] = () => vue([doc("1")], { envoi: envoi({ 1: "en_cours" }) });
            D.oublierTout();
            ligneNotebook(parti, COURS, { delai: 5 });
            await jusqua(() => parti.innerHTML);
            parti.isConnected = false;                       // on a quitté la page
            const avant = appels.length;
            await pause(40);
            dire([apres, appels.length - avant]);
        """)
        self.assertEqual(r, [3, 0])


# ── 2. Les écrans de la fenêtre ──────────────────────────────
class EcransTest(Front):
    def test_groupes_etats_et_cases(self):
        r = self.node("""
            const v = vue([doc("a", "nouveau", { cat: "Autre" }), doc("b", "modifie", { cat: "TP" }), doc("c", "envoye", { cat: "TD" }),
              doc("d", "traitement", { cat: "CM" }), doc("e", "echec", { cat: "Examen" }), doc("f", "retire", { cat: "Examen" }),
              doc("g", "refuse", { cat: "Autre", raison: "Ce type de fichier n'est pas accepté." })],
              { anciens: ["vieux.pdf", "<vieux>.pdf"] });
            dire(V.choixHTML(v, new Set(v.documents.filter((d) => d.coche).map((d) => d.cle))));
        """)
        html = net(r["corps"])
        titres = [html.index(f">{t}</h3>") for t in ("Annales", "Cours", "TD", "TP", "Autres")]
        self.assertEqual(titres, sorted(titres))
        for texte in ("Nouveau", "Modifié", "Dans ton notebook", "Google le prépare", "Google n'a pas pu le lire",
                      "Retiré de ton notebook", "Ce type de fichier n'est pas accepté.",
                      "Ces documents partent chez Google, dans ton compte. Rien d'autre n'est envoyé. Ils appartiennent à "
                      "tes profs : ne partage pas ton notebook publiquement.",
                      "Retire l'ancienne version dans Gemini Notebook : vieux.pdf, &lt;vieux&gt;.pdf"):
            self.assertIn(texte, html)
        case = lambda cle: html[html.index(f'data-cle="{cle}"'):].split(">")[0]
        self.assertEqual({c for c in "abcdefg" if " checked" in case(c)}, {"a", "b"})
        self.assertEqual({c for c in "abcdefg" if " disabled" in case(c)}, {"c", "d", "g"})   # déjà là, ou refusé
        self.assertIn('class="rev-doc off"', html)
        self.assertEqual(html.count('class="rev-doc off"'), 1)
        self.assertIn("Envoyer 2 documents", r["pied"])

    def test_textes_echappes(self):
        r = self.node("""
            const mauvais = '<img src=x onerror=alert(1)>';
            const v = vue([doc('1:/a"b/<x>.pdf', "nouveau", { titre: mauvais, nom: "x.<b>" }),
                           doc("2", "refuse", { raison: mauvais })], { titre: mauvais, anciens: [mauvais] });
            const e = envoi({ '1:/a"b/<x>.pdf': "echec" }, "panne", { message: mauvais });
            e.documents['1:/a"b/<x>.pdf'].raison = mauvais;
            dire([V.choixHTML(v, new Set()).corps, V.envoiHTML(v, e).corps, V.finHTML(v, e).corps,
                  V.choixHTML(vue([doc("1")], { panne: { code: "indisponible", message: mauvais } }), new Set()).corps]);
        """)
        for html in r:
            self.assertNotIn("<img", html)
            self.assertNotIn("<x>", html)
        self.assertIn('data-cle="1:/a&quot;b/&lt;x&gt;.pdf"', r[0])

    def test_compteur_et_plus_de_cinquante(self):
        r = self.node("""
            const docs = Array.from({ length: 8 }, (_, i) => doc(String(i))).concat([doc("x", "envoye")]);
            const c = (occupees, choix) => V.compte(vue(docs, { occupees }), new Set(choix));
            dire([c(45, ["0", "1", "2", "3", "4"]), c(45, ["0", "1", "2", "3", "4", "5"]), c(0, ["0", "x"]), c(0, []),
                  c(0, ["inconnu"])]);
        """)
        self.assertEqual((r[0]["n"], r[0]["alerte"]), (5, ""))
        self.assertEqual(r[1]["alerte"], "Gemini Notebook accepte 50 documents en gratuit, 100 avec l'offre Plus.")
        self.assertEqual((r[2]["n"], r[2]["bouton"], r[2]["phrase"]), (1, "Envoyer 1 document", "1 document choisi."))
        self.assertEqual((r[3]["n"], r[3]["bouton"]), (0, "Envoyer"))
        self.assertEqual(r[4]["n"], 0)

    def test_etats_de_fin(self):
        r = self.node("""
            const v = vue([doc("1"), doc("2"), doc("3")], { lien: "about:blank", anciens: ["ancien.pdf"] });
            const fin = (etat, message, etats = { 1: "envoye", 2: "echec", 3: "en_attente" }) => {
              const x = V.finHTML(v, envoi(etats, etat, { message }));
              return x.corps + x.pied;
            };
            dire({ fini: fin("fini", "2 documents envoyés. 1 en échec.", { 1: "envoye", 2: "echec", 3: "traitement" }),
              sans_echec: fin("fini", "", { 1: "envoye", 2: "envoye" }),
              plein: fin("plein", "Ton notebook est plein : retire des documents."), limite: fin("limite", "Google demande de patienter."),
              panne: fin("panne", "Active l'API Gemini Notebook dans ton projet Google Cloud."),
              deconnecte: fin("deconnecte", "Google n'est plus connecté."), session: fin("session", "Ta session Moodle a expiré."),
              annule: fin("annule", "Envoi annulé.") });
        """)
        r = {cle: net(html) for cle, html in r.items()}
        actions = lambda h: {a for a in ("reessayer", "connecter", "reconnecter", "retour") if f'data-nbk="{a}"' in h}
        self.assertIn("1 document prêt.", r["fini"])
        self.assertIn("Google en prépare encore 1.", r["fini"])
        self.assertIn("Doc 2 : introuvable sur Moodle", r["fini"])
        self.assertIn("Page introuvable ? Choisis le bon compte Google en haut à droite.", r["fini"])
        self.assertIn("Retire l'ancienne version dans Gemini Notebook : ancien.pdf", r["fini"])
        self.assertIn("Ouvrir mon notebook", r["fini"])
        self.assertEqual(actions(r["fini"]), {"reessayer"})
        self.assertIn("2 documents prêts.", r["sans_echec"])
        self.assertEqual(actions(r["sans_echec"]), set())
        for etat, attendu, message in (
                ("plein", set(), "Ton notebook est plein"), ("limite", {"reessayer"}, "Google demande de patienter."),
                ("panne", {"reessayer"}, "Active l'API Gemini Notebook dans ton projet Google Cloud."),
                ("deconnecte", {"connecter"}, "Google n'est plus connecté."),
                ("session", {"reconnecter"}, "Ta session Moodle a expiré."), ("annule", {"retour"}, "Envoi annulé.")):
            with self.subTest(etat=etat):
                self.assertIn(message, r[etat])
                self.assertEqual(actions(r[etat]), attendu)
        self.assertIn("Ouvrir mon notebook", r["plein"])


# ── 3. Sondage ───────────────────────────────────────────────
class SondageTest(Front):
    def test_s_arrete_a_la_fin(self):
        r = self.node("""
            const file = [envoi({ 1: "en_cours" }), envoi({ 1: "envoye" }, "fini")], vus = [];
            routes["/api/notebook/envoi"] = () => ({ envoi: file.shift() });
            D.suivre((e) => vus.push(e.etat), { delai: 5 });
            await pause(60);
            dire([vus, appels.length]);
        """)
        self.assertEqual(r, [["en_cours", "fini"], 2])

    def test_arrete_il_ignore_la_reponse_en_route(self):
        r = self.node("""
            let liberer, n = 0;
            routes["/api/notebook/envoi"] = () => new Promise((ok) => { n++; liberer = () => ok({ envoi: envoi({ 1: "en_cours" }) }); });
            const vus = [];
            const stop = D.suivre((e) => vus.push(e), { delai: 5 });
            await jusqua(() => n === 1);
            stop();
            liberer();
            await pause(40);
            dire([vus.length, n]);
        """)
        self.assertEqual(r, [0, 1])

    def test_quelques_echecs_puis_il_abandonne(self):
        r = self.node("""
            let n = 0;
            routes["/api/notebook/envoi"] = () => (++n === 2 ? { envoi: envoi({ 1: "en_cours" }) } : { statut: 500, error: "boum" });
            const vus = [], erreurs = [];
            D.suivre((e) => vus.push(e.etat), { delai: 2, erreur: (e) => erreurs.push(e.message) });
            await jusqua(() => erreurs.length);
            await pause(30);
            dire([vus, erreurs, n]);
        """)
        self.assertEqual(r, [["en_cours"], ["boum"], 7])


# ── 4. La fenêtre ────────────────────────────────────────────
class FenetreTest(Front):
    PREAMBULE = PREAMBULE + """
        let documents = [doc("1"), doc("2", "nouveau", { cat: "TD" })], autres = {}, file = [];
        routes["/api/notebook/cours"] = () => vue(documents, autres);
        routes["/api/notebook/envoi"] = () => ({ envoi: file.length > 1 ? file.shift() : file[0] });
        routes["/api/notebook/envoyer"] = () => ({ envoi: envoi(Object.fromEntries(corps.at(-1).cles.map((c) => [c, "en_attente"]))) });
        routes["/api/notebook/annuler"] = () => ({ ok: true });
        routes["/api/notebook/oublier"] = () => ({ ok: true });
        const pret = async (f) => jusqua(() => f.pied.includes("data-nbk") && !f.corps.includes("skel"));
    """

    def test_ouverture_verifie_puis_envoie_les_cles_cochees(self):
        r = self.node("""
            const f = fenetre();
            const squelette = f.corps.includes("skel");
            await pret(f);
            f.cocher("1", false);
            const bouton = f.texte("#nbk-envoyer");
            file = [envoi({ 2: "en_cours" }), envoi({ 2: "envoye" }, "fini", { message: "1 document envoyé." })];
            autres = { lien: "about:blank" };
            f.clic("envoyer");
            await jusqua(() => f.corps.includes("prêt"));
            await pause(30);
            dire({ squelette, bouton, corps: corps[0], appels, fin: f.corps + f.pied, annonce: f.texte("#nbk-annonce"),
                   ligne: V.ligneHTML(D.connu(105), 105) });
        """)
        self.assertTrue(r["squelette"])
        self.assertEqual(r["bouton"], "Envoyer 1 document")
        self.assertEqual(r["corps"], {"cours": 105, "cles": ["2"]})
        self.assertEqual(r["appels"][0], "GET /api/notebook/cours?id=105&verifier=1")
        self.assertEqual(r["appels"].count("GET /api/notebook/envoi"), 2, "le sondage s'arrête à la fin")
        self.assertIn("1 document prêt.", r["fin"])
        self.assertIn("Ouvrir mon notebook", r["fin"])
        self.assertTrue(r["annonce"])
        self.assertIn("nouveau", r["ligne"], "la ligne suit la fenêtre")

    def test_progression_sans_reconstruire(self):
        r = self.node("""
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "en_cours", 2: "en_attente" })];
            f.clic("envoyer");
            await jusqua(() => f.texte("#nbk-e0") === "Envoi…");
            const avant = f.corps;
            file = [envoi({ 1: "envoye", 2: "en_cours" })];
            await jusqua(() => f.texte("#nbk-e0") === "Dans ton notebook");
            dire({ meme: f.corps === avant, e1: f.texte("#nbk-e1"), avance: f.texte("#nbk-avance"),
                   barre: f.noeuds["#nbk-barre"].value, pied: f.pied, corps: avant });
        """)
        self.assertTrue(r["meme"])
        self.assertEqual((r["e1"], r["avance"], r["barre"]), ("Envoi…", "Envoi : 1 sur 2.", 1))
        self.assertIn("Arrêter", r["pied"])
        self.assertIn("Tu peux fermer cette fenêtre, l'envoi continue.", net(r["corps"]))

    def test_arreter(self):
        r = self.node("""
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "en_cours", 2: "en_attente" })];
            f.clic("envoyer");
            await jusqua(() => f.texte("#nbk-e0") === "Envoi…");
            f.clic("arreter");
            await jusqua(() => appels.includes("POST /api/notebook/annuler"));
            const [dit, grise] = [f.texte("#nbk-arret"), f.noeuds["#nbk-arreter"].disabled];
            file = [envoi({ 1: "envoye", 2: "en_attente" }, "annule", { message: "Envoi annulé." })];
            await jusqua(() => f.corps.includes("Envoi annulé."));
            dire({ dit, grise, fin: f.corps });
        """)
        self.assertEqual((r["dit"], r["grise"]), ("Le document en cours se termine.", True))
        self.assertIn("1 document prêt.", r["fin"])

    def test_fermer_n_arrete_rien_puis_reouvrir(self):
        r = self.node("""
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "en_cours", 2: "en_attente" })];
            f.clic("envoyer");
            await jusqua(() => f.texte("#nbk-e0") === "Envoi…");
            f.close();
            await pause(20);
            const avant = appels.length;
            await pause(40);
            const sondages = appels.length - avant, dit = toasts.at(-1), arrets = appels.filter((a) => a.includes("annuler")).length;
            const ligne = V.ligneHTML(D.connu(105), 105);
            autres = { envoi: envoi({ 1: "envoye", 2: "en_cours" }) };
            file = [envoi({ 1: "envoye", 2: "en_cours" })];
            const g = fenetre();
            await jusqua(() => g.texte("#nbk-e0") === "Dans ton notebook");
            const n = appels.length;
            await jusqua(() => appels.length > n);
            dire({ sondages, dit, arrets, ligne, pied: g.pied });
        """)
        self.assertEqual((r["sondages"], r["arrets"]), (0, 0))
        self.assertEqual(r["dit"], "L'envoi continue : « Voir » pour le suivre.")
        self.assertIn("Envoi : 0 sur 2.", r["ligne"])
        self.assertIn("Arrêter", r["pied"])

    def test_envoi_fini_fenetre_fermee_le_resultat_s_affiche_une_fois(self):
        r = self.node("""
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "en_cours", 2: "en_attente" })];
            f.clic("envoyer");
            await jusqua(() => f.texte("#nbk-e0") === "Envoi…");
            f.close();
            autres = { envoi: envoi({ 1: "envoye", 2: "echec" }, "fini", { message: "1 document envoyé. 1 en échec." }) };
            const g = fenetre();
            await pret(g);
            const premier = { corps: g.corps, pied: g.pied, annonce: g.texte("#nbk-annonce") };
            g.close();
            const h = fenetre();
            await pret(h);
            dire({ premier, ensuite: h.corps });
        """)
        self.assertIn("Doc 2 : introuvable sur Moodle", r["premier"]["corps"])
        self.assertIn('data-nbk="reessayer"', r["premier"]["pied"])
        self.assertEqual(r["premier"]["annonce"], "1 document envoyé. 1 en échec.")
        self.assertIn('type="checkbox"', r["ensuite"])

    def test_envoi_fini_sans_echec_avec_du_nouveau_va_droit_au_choix(self):
        r = self.node("""
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "en_cours" })];
            f.clic("envoyer");
            await jusqua(() => f.texte("#nbk-e0") === "Envoi…");
            f.close();
            documents = [doc("1", "envoye"), doc("3")];
            autres = { envoi: envoi({ 1: "envoye" }, "fini") };
            const g = fenetre();
            await pret(g);
            dire(g.corps);
        """)
        self.assertIn('data-cle="3" checked', r)

    def test_arret_refuse_par_le_serveur(self):
        r = self.node("""
            routes["/api/notebook/annuler"] = () => ({ statut: 500, error: "boum" });
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "en_cours", 2: "en_attente" })];
            f.clic("envoyer");
            await jusqua(() => f.texte("#nbk-e0") === "Envoi…");
            f.clic("arreter");
            await jusqua(() => f.texte("#nbk-erreur"));
            dire({ erreur: f.texte("#nbk-erreur"), dit: f.texte("#nbk-arret"), grise: f.noeuds["#nbk-arreter"].disabled });
        """)
        self.assertEqual((r["erreur"], r["dit"], r["grise"]), ("boum", "", False))

    def test_envoi_d_une_autre_matiere_ou_ancien_envoi(self):
        r = self.node("""
            autres = { envoi: { ...envoi({ 9: "en_cours" }), cours: 999 } };
            const f = fenetre();
            await pret(f);
            f.cocher("1", false);
            f.cocher("1", true);
            const autre = { corps: f.corps, pied: f.pied, grise: f.noeuds["#nbk-envoyer"].disabled };
            f.close();
            autres = { envoi: envoi({ 1: "envoye" }, "fini") };
            const g = fenetre();
            await pret(g);
            dire({ autre, ancien: g.corps + g.pied, appels });
        """)
        self.assertIn("Un envoi est en cours pour une autre matière", r["autre"]["corps"])
        self.assertIn('id="nbk-envoyer" data-nbk="envoyer" disabled', r["autre"]["pied"])
        self.assertTrue(r["autre"]["grise"], "cocher une case ne doit pas rouvrir « Envoyer »")
        self.assertIn('type="checkbox"', r["ancien"])          # un envoi terminé ne réaffiche pas l'écran de fin
        self.assertNotIn("GET /api/notebook/envoi", r["appels"])

    def test_notebook_supprime_puis_recree(self):
        r = self.node("""
            documents = [doc("1", "envoye")];
            autres = { lien: "about:blank", occupees: 1 };
            D.reglages.intervalle = 0;                          // plus de 10 s entre la ligne et la fenêtre
            const z = zone();
            ligneNotebook(z, COURS);
            await jusqua(() => z.innerHTML);
            const avant = z.innerHTML;
            autres = { lien: "about:blank", occupees: 1, panne: { code: "introuvable", message: "Ce notebook n'existe plus, ou ton compte n'y a plus accès." } };
            const f = fenetre();
            await pret(f);
            const ecran = f.corps + f.pied, apres = z.innerHTML;
            oui = false;
            f.clic("nouveau");
            await pause();
            const refuse = appels.filter((a) => a.includes("oublier")).length;
            oui = true;
            routes["/api/notebook/oublier"] = () => { documents = [doc("1")]; autres = {}; return { ok: true }; };
            f.clic("nouveau");
            await jusqua(() => f.corps.includes('type="checkbox"'));
            dire({ avant, ecran, apres, refuse, choix: f.pied, ligne: z.innerHTML, confirmations: confirmations.length, envois: corps });
        """)
        self.assertIn("contient 1 document.", r["avant"])
        self.assertIn('<div class="err">Ton notebook n\'est plus accessible.</div>', r["ecran"])
        self.assertIn("Créer un nouveau notebook", r["ecran"])
        self.assertIn("n'est plus accessible", r["apres"])
        self.assertEqual((r["refuse"], r["confirmations"]), (0, 2))
        self.assertIn("Envoyer 1 document", r["choix"])
        self.assertIn("1 document peut aller", r["ligne"])
        self.assertEqual(r["envois"], [{"cours": 105}])          # rien n'est envoyé sans qu'il le demande

    def test_un_envoi_qui_trouve_le_notebook_supprime(self):
        r = self.node("""
            autres = { lien: "about:blank" };
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "en_attente", 2: "en_attente" }, "introuvable")];
            f.clic("envoyer");
            await jusqua(() => f.pied.includes('data-nbk="nouveau"'));
            dire([f.corps, V.ligneHTML(D.connu(105), 105, { perdu: D.perdu(105) })]);
        """)
        self.assertIn('<div class="err">Ton notebook n\'est plus accessible.</div>', r[0])
        self.assertIn("Ton notebook n'est plus accessible.", r[1])

    def test_reessayer_renvoie_les_echecs_et_les_pas_encore_partis(self):
        r = self.node("""
            documents = [doc("1"), doc("2"), doc("3")];
            const f = fenetre();
            await pret(f);
            file = [envoi({ 1: "envoye", 2: "echec", 3: "en_attente" }, "panne", { message: "Active l'API Gemini Notebook dans ton projet Google Cloud." })];
            f.clic("envoyer");
            await jusqua(() => f.pied.includes('data-nbk="reessayer"'));
            const message = f.corps;
            file = [envoi({ 2: "envoye", 3: "envoye" }, "fini")];
            f.clic("reessayer");
            await jusqua(() => corps.length === 2);
            dire([message, corps[1].cles]);
        """)
        self.assertIn("Active l'API Gemini Notebook dans ton projet Google Cloud.", net(r[0]))
        self.assertEqual(r[1], ["2", "3"])

    def test_chargement_impossible_puis_reessayer(self):
        r = self.node("""
            routes["/api/notebook/cours"] = () => ({ statut: 500, error: "Erreur inattendue." });
            const f = fenetre();
            await jusqua(() => f.pied.includes("recharger"));
            const erreur = f.corps;
            routes["/api/notebook/cours"] = () => vue(documents);
            f.clic("recharger");
            await jusqua(() => f.corps.includes('type="checkbox"'));
            dire(erreur);
        """)
        self.assertIn("Erreur inattendue.", r)

    def test_google_deconnecte(self):
        r = self.node("""
            autres = { connecte: false };
            const f = fenetre();
            await pret(f);
            routes["/api/notebook/connexion"] = () => ({ url: "https://accounts.exemple/auth" });
            f.clic("connecter");
            await jusqua(() => globalThis.parti);
            dire([f.corps, f.pied, memoire[D.CLE_RETOUR]]);
        """)
        self.assertIn('data-nbk="connecter"', r[1])
        self.assertNotIn('type="checkbox"', r[0])
        self.assertEqual(r[2], "#/ressources?cours=R3.06")

    def test_refus_du_serveur_affiche_dans_la_fenetre(self):
        r = self.node("""
            const f = fenetre();
            await pret(f);
            routes["/api/notebook/envoyer"] = () => ({ statut: 409, error: "Un envoi est déjà en cours." });
            f.clic("envoyer");
            await jusqua(() => f.texte("#nbk-erreur"));
            dire([f.texte("#nbk-erreur"), f.noeuds["#nbk-erreur"].hidden, f.corps.includes('type="checkbox"')]);
        """)
        self.assertEqual(r, ["Un envoi est déjà en cours.", False, True])


if __name__ == "__main__":
    unittest.main()
