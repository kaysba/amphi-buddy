"""Page de préparation d'un DS (#/ds) : adresse, séances restantes, documents, enjeu, et pannes bloc par bloc.

La logique est exécutée telle quelle sous Node : core/ds.js, features/ds/documents.js et features/ds/enjeu.js (qui
s'appuie sur le vrai simulate.js). La vue entière tourne aussi, avec une page réduite à des boîtes et un faux serveur.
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


@unittest.skipUnless(shutil.which("node"), "Node absent : le front n'est pas exécuté")
class NodeTest(unittest.TestCase):
    PREAMBULE = ""

    def node(self, script):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(JS, d, dirs_exist_ok=True)
            with open(os.path.join(d, "package.json"), "w", encoding="utf-8") as f:
                f.write('{"type": "module"}')
            with open(os.path.join(d, "t.mjs"), "w", encoding="utf-8") as f:
                f.write(self.PREAMBULE + script)
            res = subprocess.run(["node", "t.mjs"], cwd=d, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout)


# ── 1. Adresse de la page, DS retrouvé, séances restantes ────
class CreneauTest(NodeTest):
    PREAMBULE = """
        import * as DS from "./core/ds.js";
        const ev = (title, jour, h, duree = 2, autres = {}) => {
          const s = new Date(2026, 11, jour, Math.floor(h), Math.round((h % 1) * 60)), e = new Date(+s + duree * 3600000);
          return { title, start: s.toISOString(), end: e.toISOString(), s, e, room: "Amphi Est", type: "CM", ...autres };
        };
        const now = new Date(2026, 11, 21, 15, 0);
        const dire = (x) => console.log(JSON.stringify(x));
    """

    def test_aller_retour_de_l_adresse(self):
        r = self.node("""
            const cas = [ev("DS - R3.08 Probabilités", 23, 8), ev("DS2 - R305 Système G03", 23, 8), ev("DS - Anglais & co", 24, 9.5)];
            const fuseau = { title: "DS - R3.08", start: "2026-12-23T08:00:00+01:00" };
            dire({
              liens: cas.map(DS.lienDS),
              trouves: cas.map((e) => DS.trouverDS(cas, DS.lireLienDS(DS.lienDS(e)), now)).map((x) => [x.etat, x.ds?.title]),
              fuseau: DS.lireLienDS(DS.lienDS(fuseau)).debut.toISOString(),
              invalides: ["#/ds", "#/ds?cours=R3.08", "#/ds?debut=2026-12-23T08:00:00Z", "#/ds?cours=R3.08&debut=demain"].map(DS.lireLienDS),
            });
        """)
        self.assertRegex(r["liens"][0], r"^#/ds\?cours=R3\.08&debut=2026-")
        self.assertIn("cours=R3.05&", r["liens"][1])                           # code ramené à sa forme commune
        self.assertEqual(r["trouves"], [["ok", "DS - R3.08 Probabilités"], ["ok", "DS2 - R305 Système G03"], ["ok", "DS - Anglais & co"]])
        self.assertEqual(r["fuseau"], "2026-12-23T07:00:00.000Z")              # le « + » du fuseau survit à l'adresse
        self.assertEqual(r["invalides"], [None] * 4)

    def test_passe_en_cours_introuvable(self):
        r = self.node("""
            const passe = ev("DS - R3.08", 21, 8), cours = ev("DS - R3.06", 21, 14), futur = ev("DS - R3.01", 23, 8);
            const td = ev("R3.05 TD", 23, 10);
            const evs = [passe, cours, futur, td];
            const etat = (e, liste = evs) => DS.trouverDS(liste, DS.lireLienDS(DS.lienDS(e)), now).etat;
            dire([etat(passe), etat(ev("DS - R3.08", 18, 8), []), etat(cours), etat(futur), etat(futur, [td]), etat(td),
                  etat(ev("DS - R3.01", 23, 9))]);
        """)
        self.assertEqual(r, ["passe", "passe", "ok", "ok", "introuvable", "introuvable", "introuvable"])

    def test_deux_groupes_un_seul_ds_avec_ses_salles(self):
        r = self.node("""
            const a = ev("DS - R3.06", 23, 9, 1.5, { room: "Amphi Est" }), b = { ...a, room: "Salle 112" }, c = { ...a };
            const x = DS.trouverDS([a, b, c], DS.lireLienDS(DS.lienDS(a)), now);
            dire([x.ds.room, DS.upcomingDS([a, b, c], now).length]);
        """)
        self.assertEqual(r, ["Amphi Est, Salle 112", 1])

    def test_periode_a_charger(self):
        """La première tranche est celle de l'accueil (même cache) ; au-delà, l'API refuse plus de deux mois d'un coup."""
        r = self.node("""
            const t = (jours) => DS.tranches(new Date(2026, 11, 21 + jours, 8), now).map(([a, b]) => [a, b].map((d) => Math.round((d - new Date(2026, 11, 21)) / 86400000)));
            dire([t(0), t(60), t(61), t(150), t(4000).length]);
        """)
        self.assertEqual(r[0], [[0, 60]])
        self.assertEqual(r[1], [[0, 60]])
        self.assertEqual(r[2], [[0, 60], [61, 121]])
        self.assertEqual(r[3][-1], [122, 182])
        self.assertLessEqual(r[4], 6)                                          # une adresse trafiquée ne lance pas 60 requêtes

    def test_seances_restantes(self):
        r = self.node("""
            const ds = ev("DS - R3.06 Réseaux", 28, 9);
            const evs = [
              ev("R3.06 Réseaux CM", 21, 8),                         // déjà passée
              ev("R3.06 Réseaux TD", 21, 14),                        // en cours : elle a commencé, ce n'est plus une séance restante
              ev("R306 Réseaux TP G1", 22, 10, 3, { type: "TP" }), ev("R306 Réseaux TP G1", 22, 10, 3, { type: "TP", room: "B" }),   // doublon
              ev("R3.01 Web CM", 23, 8),                             // autre cours
              ev("DS1 - R3.06 Réseaux", 24, 8), ev("R3.06 Réseaux CM", 24, 14), ds, { ...ds, room: "B" },
              ev("R3.06 Réseaux CM", 29, 8),                         // après le DS
            ];
            dire([DS.seancesRestantes(evs, ds, now).map((e) => [e.title, e.s.getDate()]),
                  DS.seancesRestantes(evs, ev("DS - Anglais", 28, 9), now)]);
        """)
        self.assertEqual(r[0], [["R306 Réseaux TP G1", 22], ["R3.06 Réseaux CM", 24]])
        self.assertIsNone(r[1])                                                # sans code de cours : on ne sait pas, on ne devine pas

    def test_urgence_en_jours_du_calendrier(self):
        """Même règle sur la carte de l'accueil et sur la page : rouge dès la veille, même pour un DS en fin de journée."""
        r = self.node("dire([[21, 18], [22, 23], [23, 0], [28, 23], [29, 0]].map(([j, h]) => DS.urgence(ev('DS', j, h), now)));")
        self.assertEqual(r, ["late", "late", "soon", "soon", ""])

    def test_compte_a_rebours(self):
        r = self.node("""
            const e = (jour, h, n = now) => DS.echeance(ev("DS", jour, h), n);
            dire([e(23, 8), e(22, 8), e(21, 18.5), e(21, 15.5), e(21, 14), e(22, 1, new Date(2026, 11, 21, 23, 30))]);
        """)
        self.assertEqual(r, ["dans 2 jours", "demain", "dans 3 h 30", "dans 30 min", "En cours, jusqu'à 16h00", "dans 1 h 30"])


# ── 2. Documents à réviser ───────────────────────────────────
class DocumentsTest(NodeTest):
    PREAMBULE = """
        const memoire = {};
        globalThis.localStorage = { getItem: (k) => memoire[k] ?? null, setItem: (k, v) => { memoire[k] = v; } };
        const D = await import("./features/ds/documents.js");
        const it = (id, category, kind = "pdf") => ({ id, name: `doc ${id}`, category, kind, files: [] });
        const cours = { sections: [
          { name: "A", items: [it(1, "TP"), it(2, "CM"), it(3, "Autre", "link"), it(4, "Autre", "forum"), it(5, "TD", "assign")] },
          { name: "B", items: [it(6, "Examen"), it(7, "CM"), it(8, "TD"), it(9, "Bizarre")] }] };
        const dire = (x) => console.log(JSON.stringify(x));
    """

    def test_tri_annales_cours_td_tp_puis_le_reste(self):
        r = self.node("dire(D.trierDocuments(cours).map((g) => [g.label, g.items.map((i) => i.id), g.items[0].section]));")
        self.assertEqual(r, [["Annales", [6], "B"], ["Cours", [2, 7], "A"], ["TD", [8], "B"], ["TP", [1], "A"],
                             ["Autres documents", [3, 9], "A"]])                # ni forum ni devoir à rendre : rien à relire

    def test_sans_document(self):
        self.assertEqual(self.node("dire([D.trierDocuments({ sections: [] }), D.progression([], new Set([1]))]);"), [[], {"revus": 0, "total": 0}])

    def test_cases_conservees_et_document_disparu(self):
        r = self.node("""
            const g = D.trierDocuments(cours);
            const avant = D.progression(g, D.lireRevus());
            [6, 2, 8].forEach((id) => D.marquerRevu(id, true));
            D.marquerRevu(2, false);
            const pendant = D.progression(g, D.lireRevus());
            const reste = D.trierDocuments({ sections: [{ name: "A", items: [it(1, "TP"), it(8, "TD")] }] });     // l'annale 6 a disparu
            dire([avant, pendant, D.progression(reste, D.lireRevus()), JSON.parse(Object.values(memoire)[0]), Object.keys(memoire)]);
        """)
        self.assertEqual(r[0], {"revus": 0, "total": 7})
        self.assertEqual(r[1], {"revus": 2, "total": 7})
        self.assertEqual(r[2], {"revus": 1, "total": 2})                       # elle ne compte plus, ni en haut ni en bas
        self.assertEqual(r[3], [6, 8])                                         # mais une panne de Moodle n'efface pas la case
        self.assertEqual(r[4], ["ds.revus"])

    def test_stockage_absent_ou_abime(self):
        r = self.node("""
            memoire["ds.revus"] = "{pas du json"; const a = [...D.lireRevus()];
            memoire["ds.revus"] = '{"x":1}'; const b = [...D.lireRevus()];
            globalThis.localStorage = { getItem() { throw new Error("interdit"); }, setItem() { throw new Error("interdit"); } };
            D.marquerRevu(3, true);
            dire([a, b, [...D.lireRevus()]]);
        """)
        self.assertEqual(r, [[], [], [3]])                                     # sans stockage, les cases tiennent le temps de la page


# ── 3. Enjeu ─────────────────────────────────────────────────
class EnjeuTest(NodeTest):
    PREAMBULE = """
        const { preparerEnjeu, calculerEnjeu } = await import("./features/ds/enjeu.js");
        const S = await import("./features/notes/simulate.js");
        const ev = (id, date, note, coef = 1, autres = {}) => ({ id, titre: `Éval ${id}`, date, type: "normale", etat: null, coef, note, poids: {}, ...autres });
        const mod = (code, evaluations) => ({ code, titre: code, evaluations });
        // Relevé dont les moyennes officielles sont celles de la formule, sauf `officiel` : { "UE1": 12.3 }.
        const releve = (modules, ues, officiel = {}) => {
          const r = { publie: true, message: "", options: { promo: true }, semestre: { moyenne: null, bonus: null }, modules,
            ues: Object.entries(ues).map(([code, coefs]) => ({ code, titre: code, moyenne: null, ects_total: 5,
              modules: Object.entries(coefs).map(([c, coef]) => ({ code: c, titre: c, coef, moyenne: null })) })) };
          const base = S.recalculer(r, null);
          r.modules.forEach((m) => { m.moyenne = base.modules[m.code]; });
          r.ues.forEach((u) => { u.moyenne = officiel[u.code] ?? base.ues[u.code]; u.modules.forEach((m) => { m.moyenne = base.ueModules[`${u.code}|${m.code}`]; }); });
          return r;
        };
        const JOUR = "2026-12-23";
        const dire = (x) => console.log(JSON.stringify(x));
        const vu = (p) => ({ statut: p.statut, mode: p.mode, id: p.id, ues: (p.ues || []).map((u) => [u.code, u.avant, u.ecart, u.besoin]) });
    """

    def test_choix_de_l_evaluation(self):
        r = self.node("""
            const essai = (evals) => { const p = preparerEnjeu(releve([mod("R3.08", evals)], { UE1: { "R3.08": 1 } }), "R3.08", JOUR); return [p.mode, p.id, p.coef]; };
            dire({
              memeDate: essai([ev(1, "2026-10-01", 8, 2), ev(2, "2027-01-15", null, 3), ev(3, JOUR, null, 4)]),
              seule: essai([ev(1, "2026-10-01", 8, 2), ev(2, "2027-01-15", null, 3)]),
              aucune: essai([ev(1, "2026-10-01", 8, 2), ev(2, "2026-10-02", 9, 3)]),
              plusieurs: essai([ev(1, "2027-01-15", null, 2), ev(2, "2027-01-16", null, 3)]),
              dejaNotee: essai([ev(1, JOUR, 8, 2)]),
              sansCoef: essai([ev(1, "2026-10-01", 8, 2), ev(2, JOUR, null, null)]),
              bonus: essai([ev(1, "2026-10-01", 8, 2), ev(2, JOUR, null, 1, { type: "bonus" })]),
              deuxLeMemeJour: essai([ev(1, JOUR, null, 2, { titre: "TP noté" }), ev(2, JOUR, null, 3, { titre: "DS réseaux" })]),
            });
        """)
        self.assertEqual(r["memeDate"], ["date", 3, 4])
        self.assertEqual(r["seule"], ["seule", 2, 3])
        for cas, coef in (("aucune", 2.5), ("plusieurs", 2.5), ("dejaNotee", 2), ("sansCoef", 2), ("bonus", 2)):
            with self.subTest(cas=cas):
                self.assertEqual(r[cas][0], "ajout")
                self.assertLess(r[cas][1], 0)
                self.assertEqual(r[cas][2], coef)                              # coefParDefaut
        self.assertEqual(r["deuxLeMemeJour"], ["date", 2, 3])                  # celle dont le titre dit DS

    def test_module_dans_plusieurs_ue(self):
        r = self.node("""
            const r0 = releve([mod("R3.06", [ev(1, "2026-10-01", 9, 1), ev(2, JOUR, null, 1, { poids: { UE1: 1, UE2: 2, UE4: 0 } })]),
                               mod("R3.01", [ev(3, "2026-10-01", 8)]), mod("R3.02", [ev(4, "2027-01-10", null)])],
              { UE1: { "R3.06": 10, "R3.01": 10 }, UE2: { "R3.06": 5, "R3.02": 5 }, UE3: { "R3.01": 1 }, UE4: { "R3.06": 1, "R3.01": 1 } });
            r0.modules[0].evaluations[0].poids = { UE1: 1, UE2: 1, UE4: 1 };
            const avant = JSON.stringify(r0);
            const p = preparerEnjeu(r0, "R3.06", JOUR);
            const c = calculerEnjeu(p, 15);
            const officiel = S.recalculer(r0, new Map([[2, 15]]));
            dire([vu(p), c, [officiel.modules["R3.06"], officiel.ues.UE1, officiel.ues.UE2], JSON.stringify(r0) === avant]);
        """)
        p, c, attendu, intact = r
        self.assertEqual([u[0] for u in p["ues"]], ["UE1", "UE2"])             # UE3 : pas ce module ; UE4 : poids 0
        self.assertEqual([c["module"], c["ues"]["UE1"], c["ues"]["UE2"]], attendu)   # mêmes nombres que simulate.js
        self.assertEqual(c["module"], 12)
        self.assertEqual(p["ues"][0][1], 8.5)
        self.assertEqual(p["ues"][0][3], {"statut": "note", "note": 15})       # (9 + 15) / 2 = 12, et (12 + 8) / 2 = 10
        # UE2 : R3.02 n'a pas de note ; ce DS seul compte, l'évaluation du 10 janvier reste sans note.
        self.assertEqual(p["ues"][1][3], {"statut": "note", "note": 10.5})     # (9 + 2 × 10,5) / 3 = 10
        self.assertTrue(intact, "le relevé d'origine est modifié")

    def test_ue_deja_validee_et_ue_impossible(self):
        r = self.node("""
            const r0 = releve([mod("R3.06", [ev(1, "2026-10-01", 5), ev(2, JOUR, null)]), mod("R3.01", [ev(3, "2026-10-01", 16)]), mod("R3.02", [ev(4, "2026-10-01", 4)])],
              { UE1: { "R3.06": 1, "R3.01": 9 }, UE2: { "R3.06": 1, "R3.02": 9 }, UE3: { "R3.06": 1 } });
            const p = preparerEnjeu(r0, "R3.06", JOUR);
            const vide = preparerEnjeu(releve([mod("R3.06", [ev(2, JOUR, null)])], { UE1: { "R3.06": 1 } }), "R3.06", JOUR);
            dire([vu(p), vu(vide), calculerEnjeu(vide, 13)]);
        """)
        self.assertEqual([u[3] for u in r[0]["ues"]], [None, {"statut": "impossible", "note": None}, {"statut": "note", "note": 15}])
        self.assertEqual(r[1]["ues"][0][1:], [None, False, None])              # pas encore de moyenne : rien à rattraper
        self.assertEqual(r[2]["ues"]["UE1"], 13)

    def test_pas_de_chiffre_invente(self):
        r = self.node("""
            const evals = [ev(1, "2026-10-01", 8), ev(2, JOUR, null)];
            const ues = { UE1: { "R3.06": 1 } };
            const fige = (autres) => preparerEnjeu(releve([mod("R3.06", [...evals, ev(3, "2026-10-02", null, 1, autres)])], ues), "R3.06", JOUR);
            const zero = preparerEnjeu(releve([mod("R3.06", [ev(1, "2026-10-01", 8), ev(2, JOUR, null, 1, { poids: { UE1: 0 } })])], ues), "R3.06", JOUR);
            dire([
              vu(fige({ etat: "ABS" })), vu(fige({ type: "rattrapage" })), vu(fige({ type: "session2" })),
              vu(preparerEnjeu(releve([mod("R3.06", evals)], ues), "R3.99", JOUR)),
              vu(preparerEnjeu(releve([mod("R3.06", evals)], ues), "Anglais", JOUR)),
              vu(preparerEnjeu(releve([mod("R3.06", evals)], ues, { UE1: 9 }), "R3.06", JOUR)),
              vu(zero),
              vu(preparerEnjeu({ publie: false, message: "Pas encore publié." }, "R3.06", JOUR)),
            ]);
        """)
        self.assertEqual([x["statut"] for x in r], ["fige", "fige", "fige", "absent", "absent", "ecart", "sans_ue", "non_publie"])
        for x in r:
            self.assertFalse([u for u in x["ues"] if u[3]], x)

    def test_ecart_sur_une_seule_ue(self):
        """L'écart masque les chiffres de son UE ; l'autre UE, vérifiée, garde les siens."""
        r = self.node("""
            const r0 = releve([mod("R3.06", [ev(1, "2026-10-01", 8), ev(2, JOUR, null)])], { UE1: { "R3.06": 1 }, UE2: { "R3.06": 1 } }, { UE1: 8.5 });
            const p = preparerEnjeu(r0, "R3.06", JOUR);
            dire([vu(p), calculerEnjeu(p, 14).ues]);
        """)
        self.assertEqual(r[0]["statut"], "ok")
        self.assertEqual([[u[0], u[2]] for u in r[0]["ues"]], [["UE1", True], ["UE2", False]])
        self.assertIsNone(r[0]["ues"][0][3])
        self.assertEqual(r[1], {"UE2": 11})

    def test_moyenne_de_la_matiere_non_verifiee(self):
        r = self.node("""
            const r0 = releve([mod("R3.06", [ev(1, "2026-10-01", 8), ev(2, JOUR, null)])], { UE1: { "R3.06": 1 } });
            const bon = calculerEnjeu(preparerEnjeu(r0, "R3.06", JOUR), 14).module;
            r0.modules[0].moyenne = 9;                                        // le relevé dit autre chose que la formule
            const p = preparerEnjeu(r0, "R3.06", JOUR);
            dire([bon, p.avant, calculerEnjeu(p, 14)]);
        """)
        self.assertEqual(r, [11, 9, {"module": None, "ues": {"UE1": 11}}])

    def test_code_du_module_ecrit_autrement(self):
        r = self.node("""
            const r0 = (code) => releve([mod(code, [ev(1, JOUR, null)])], { UE1: { [code]: 1 } });
            dire([["R3.06", "R3.06"], ["TBFTR306", "R3.06"], ["R306", "R3.06"], ["SAÉ3.01", "S3.01"]].map(([c, d]) => preparerEnjeu(r0(c), d, JOUR).statut));
        """)
        self.assertEqual(r, ["ok"] * 4)


# ── 4. La vue entière : chaque bloc tombe en panne tout seul ──
class VueTest(NodeTest):
    PREAMBULE = """
        const boites = {};
        class Boite {
          constructor() { this.innerHTML = ""; this.textContent = ""; this.isConnected = true; this.dataset = {}; this.classList = { add() {}, remove() {}, toggle() {} }; }
          querySelector(s) { return boite(s); }
          querySelectorAll() { return []; }
          addEventListener() {}
          setAttribute() {}
          insertAdjacentHTML(_, h) { this.innerHTML += h; }
        }
        const boite = (s) => (boites[s] ||= new Boite());
        globalThis.document = { querySelector: boite, querySelectorAll: () => [], hidden: false };
        globalThis.location = { hash: "" };
        const appels = [];
        const DEMAIN = new Date(); DEMAIN.setDate(DEMAIN.getDate() + 1); DEMAIN.setHours(8, 0, 0, 0);
        const plus = (d, h) => new Date(+d + h * 3600000).toISOString();
        const jour = `${DEMAIN.getFullYear()}-${String(DEMAIN.getMonth() + 1).padStart(2, "0")}-${String(DEMAIN.getDate()).padStart(2, "0")}`;
        const DSEV = { title: "DS - R3.08 Probabilités", start: DEMAIN.toISOString(), end: plus(DEMAIN, 2), room: "Amphi Ouest", type: "Examen" };
        const eval_ = (id, date, note) => ({ id, titre: `Éval ${id}`, date, type: "normale", etat: null, coef: 1, note, poids: {}, moy: note && 10.25 });
        const R = {
          planning: () => [200, { events: [DSEV] }],
          resources: () => [200, { courses: [{ id: 5, short: "R3.08", name: "R3.08 Probabilités", url: "https://moodle.test/c", sections: [{ name: "S", items: [
            { id: 1, name: "Poly <3>", category: "CM", kind: "pdf", url: "https://moodle.test/1", files: [] },
            { id: 2, name: "Annales 2025", category: "Examen", kind: "pdf", url: "https://moodle.test/2", files: [] }] }] }] }],
          notes: () => [200, { semestres: [], releve: { publie: true, message: "", options: { promo: true }, semestre: { moyenne: null },
            modules: [{ code: "R3.08", titre: "Probabilités", moyenne: 8, evaluations: [eval_(1, "2026-01-01", 8), eval_(2, jour, null)] }],
            ues: [{ code: "UE3.5", titre: "Conduire", moyenne: 8, modules: [{ code: "R3.08", titre: "P", coef: 1, moyenne: 8 }] }] } }],
        };
        const panne = () => [503, { error: "Le service est indisponible.", code: "service_indisponible" }];
        globalThis.fetch = async (url) => {
          appels.push(url);
          const [statut, corps] = R[["planning", "resources", "notes"].find((k) => url.includes(k))](url);
          return { ok: statut < 400, status: statut, json: async () => corps };
        };
        const { state } = await import("./core/state.js");
        state.me = { matieres: [], couleursSecours: [], sources: { notes: true } };
        const { lienDS } = await import("./core/ds.js");
        const { viewDS } = await import("./views/ds.js");
        const api = await import("./core/api.js");
        const vue = async (ev = DSEV) => {
          location.hash = lienDS(ev);
          viewDS();
          await new Promise((ok) => setTimeout(ok, 60));
          return Object.fromEntries(["tete", "docs", "enjeu", "notes"].map((k) => [k, boite(`#ds-${k}`).innerHTML]).concat([["page", boite("#main").innerHTML]]));
        };
        const dire = (x) => { console.log(JSON.stringify(x)); process.exit(0); };   // le compte à rebours garde Node éveillé
    """

    @staticmethod
    def texte(html):
        return re.sub(r"<[^>]+>", "", html)

    def test_tout_va_bien(self):
        r = self.node("dire(await vue());")
        self.assertIn("R3.08 Probabilités", r["tete"])
        self.assertIn("Amphi Ouest", r["tete"])
        self.assertIn("Demain", r["tete"])
        self.assertIn("Annales 2025", r["docs"])
        self.assertLess(r["docs"].index("Annales 2025"), r["docs"].index("Poly &lt;3&gt;"))   # annales d'abord, noms échappés
        self.assertEqual(len(re.findall(r'<input type="checkbox"', r["docs"])), 2)
        self.assertIn('type="range"', r["enjeu"])
        self.assertIn("Il te faut 12,00 pour passer au-dessus de 10", self.texte(r["enjeu"]))
        self.assertNotIn("stimation", r["enjeu"])
        self.assertIn("Éval 1", r["notes"])
        self.assertIn("10,25", r["notes"])                                     # moyenne de la promo
        self.assertNotIn("Éval 2", r["notes"])                                 # pas encore notée

    def test_moodle_en_panne(self):
        r = self.node("R.resources = panne; dire(await vue());")
        self.assertIn('data-reessayer="moodle"', r["docs"])
        self.assertIn("Amphi Ouest", r["tete"])
        self.assertIn('type="range"', r["enjeu"])
        self.assertIn("Éval 1", r["notes"])

    def test_notes_en_panne(self):
        r = self.node("R.notes = panne; dire(await vue());")
        self.assertIn('data-reessayer="notes"', r["enjeu"])
        self.assertNotIn('type="range"', r["enjeu"])
        self.assertNotIn("data-reessayer", r["notes"])                         # une seule fois suffit
        self.assertTrue(r["notes"].strip())
        self.assertIn("Annales 2025", r["docs"])
        self.assertIn("Amphi Ouest", r["tete"])

    def test_emploi_du_temps_en_panne(self):
        """L'adresse suffit pour les documents et l'enjeu ; ce n'est surtout pas « DS introuvable »."""
        r = self.node("R.planning = panne; dire(await vue());")
        self.assertIn('data-reessayer="ade"', r["tete"])
        self.assertIn("R3.08", r["tete"])
        self.assertIn("8h00", r["tete"])
        self.assertNotIn("introuvable", (r["tete"] + r["page"]).lower())
        self.assertIn("Annales 2025", r["docs"])
        self.assertIn("Il te faut 12,00", self.texte(r["enjeu"]))

    def test_donnees_gardees_pendant_une_panne(self):
        r = self.node("""
            for (const k of ["planning", "resources", "notes"]) { const avant = R[k]; R[k] = (u) => { const [s, c] = avant(u); return [s, { ...c, panne: { depuis: 1, message: "m" } }]; }; }
            dire(await vue());
        """)
        for bloc, source in (("tete", "ade"), ("docs", "moodle"), ("enjeu", "notes")):
            self.assertIn('class="panne"', r[bloc])
            self.assertIn(f'data-reessayer="{source}"', r[bloc])
        self.assertIn("Annales 2025", r["docs"])
        self.assertIn('type="range"', r["enjeu"])

    def test_mot_de_passe_des_notes_demande_une_seule_fois(self):
        r = self.node('R.notes = () => [401, { error: "NOTES", code: "notes_login_required" }]; dire(await vue());')
        self.assertEqual((r["enjeu"] + r["notes"]).count('id="notes-pw"'), 1)
        self.assertIn("Annales 2025", r["docs"])

    def test_sans_cours_moodle_ni_document_ni_annales(self):
        r = self.node("""
            const [, tout] = R.resources();
            const cas = async (courses) => { R.resources = () => [200, { courses }]; Object.keys(api.store).forEach((k) => delete api.store[k]); return (await vue()).docs; };
            const c = tout.courses[0];
            dire([await cas([]), await cas([{ ...c, sections: [] }]), await cas([{ ...c, sections: [{ name: "S", items: [c.sections[0].items[0]] }] }])]);
        """)
        self.assertIn("Aucun cours Moodle", r[0])
        self.assertIn("Pas encore de documents", r[1])
        self.assertIn("Pas d'annales", r[2])
        self.assertIn("Poly", r[2])

    def test_ds_passe_ou_introuvable(self):
        r = self.node("""
            const hier = { ...DSEV, start: plus(DEMAIN, -48), end: plus(DEMAIN, -46) };
            const deplace = { ...DSEV, start: plus(DEMAIN, 24) };
            const passe = (await vue(hier)).page, introuvable = (await vue(deplace)).page;
            location.hash = "#/ds"; viewDS();
            dire([passe, introuvable, boite("#main").innerHTML]);
        """)
        for page, texte in zip(r, ("est passé", "introuvable", "introuvable")):
            self.assertIn(texte, page.lower())
            self.assertIn('href="#/revision"', page)

    def test_les_trois_services_sont_demandes_tout_de_suite(self):
        """« Réessayer » et « Actualiser » ne forcent que les requêtes parties pendant l'appel de la vue."""
        r = self.node("""
            location.hash = lienDS(DSEV);
            api.setForceNext(true); viewDS(); api.setForceNext(false);
            const tout = [...appels];
            const loin = { ...DSEV, start: plus(DEMAIN, 24 * 70) };
            appels.length = 0; Object.keys(api.store).forEach((k) => delete api.store[k]);
            location.hash = lienDS(loin); viewDS();
            dire([tout, appels.filter((u) => u.includes("planning")).length]);
        """)
        self.assertEqual(len(r[0]), 3)
        self.assertTrue(all("refresh=1" in u for u in r[0]), r[0])
        self.assertEqual(r[1], 2)                                              # un DS à plus de deux mois : deux tranches

    def test_chiffre_masque_toujours_explique(self):
        r = self.node("""
            const [, d] = R.notes(); R.notes = () => [200, d];
            const cas = async (matiere, ue) => { d.releve.modules[0].moyenne = matiere; d.releve.ues[0].moyenne = ue; Object.keys(api.store).forEach((k) => delete api.store[k]); return (await vue()).enjeu; };
            dire([await cas(8, 8), await cas(9, 8), await cas(8, 9)]);
        """)
        self.assertNotIn("ne redonne pas", r[0])
        self.assertIn("ne redonne pas la moyenne officielle de la matière", r[1])
        self.assertIn('type="range"', r[1])                                    # l'UE, elle, est vérifiée
        self.assertIn("ne redonne pas la moyenne officielle (UE3.5)", r[2])    # plus aucune UE vérifiée : une phrase, pas de curseur
        self.assertNotIn('type="range"', r[2])

    def test_estimation_affichee(self):
        r = self.node("""
            const [, d] = R.notes();
            const cas = async (evals) => { d.releve.modules[0].evaluations = evals; R.notes = () => [200, d]; Object.keys(api.store).forEach((k) => delete api.store[k]); return (await vue()).enjeu; };
            dire([await cas([eval_(1, "2026-01-01", 8)]), await cas([eval_(1, "2026-01-01", 8), eval_(2, "2030-01-01", null)])]);
        """)
        self.assertIn("Estimation : coefficient pas encore publié", r[0])
        self.assertIn("Estimation", r[1])
        self.assertNotIn("pas encore publié", r[1])


# ── 5. Structure et accès à la page ──────────────────────────
class StructureTest(unittest.TestCase):
    def test_route_sans_entree_de_menu(self):
        self.assertIn('ds: ["revision", viewDS]', lire("router.js"))           # la page appartient à « Révision »
        with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("#/ds", html)
        self.assertIn("/css/views/ds.css", html)

    def test_acces_depuis_la_carte_et_la_bulle(self):
        self.assertIn("lienDS(", lire("components", "ds.js"))
        self.assertIn("lienAnnales(", lire("components", "ds.js"))             # les liens « Annales » restent
        bulle = lire("components", "bulle.js")
        self.assertIn("Préparer ce DS", bulle)
        self.assertIn("lienDS(", bulle)

    def test_aucune_formule_recopiee(self):
        src = lire("features", "ds", "enjeu.js")
        self.assertIn('notes/simulate.js"', src)
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", src, flags=re.S)
        self.assertNotRegex(code, r"reduce\(|\bnum\b|\bden\b|\.coef \*|\* .*\.coef")


if __name__ == "__main__":
    unittest.main()
