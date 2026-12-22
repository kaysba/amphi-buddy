"""« Depuis ta dernière visite » : ce qui a changé depuis l'état de référence gardé dans le navigateur.

features/visite/comparer.js et textes.js sont purs et exécutés tels quels sous Node. Le bloc entier tourne aussi, avec une
page réduite à des boîtes, puis sur les vraies données de la démo.
"""
import datetime as dt
import json
import os
import re
import sys
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import demo, settings  # noqa: E402
from tests.test_page_ds import NodeTest, lire  # noqa: E402
from tests.test_settings import load_dashboard  # noqa: E402

COMMUN = """
    const J = 86400000, H = 3600000;
    const dire = (x) => { console.log(JSON.stringify(x)); process.exit(0); };
    // Lundi 21 décembre 2026, 9 h. Un cours : titre, jour (21 = aujourd'hui), heure, salle, uid.
    let now = new Date(2026, 11, 21, 9, 0).getTime();
    const c = (title, jour, h, room = "Salle 104", uid = `${title}${jour}`, duree = 2) => {
      const s = new Date(2026, 11, jour, Math.floor(h), (h % 1) * 60);
      return { uid, title, room, s, e: new Date(+s + duree * H), start: s.toISOString() };
    };
"""


# ── 1. Planning ──────────────────────────────────────────────
class PlanningTest(NodeTest):
    PREAMBULE = COMMUN + """
        const C = await import("./features/visite/comparer.js");
        const base = [c("R3.06 TD", 21, 14), c("R3.08 CM", 22, 8), c("R3.01 TP", 23, 10), c("R3.05 TD", 28, 10), c("R3.07 CM", 30, 8)];
        const ref = (evs = base, t = now) => C.comparerPlanning(null, evs, t).ref;
        const vu = (r) => r.changements && r.changements.map((x) => [x.genre, (x.apres || x.avant).t, x.avant && new Date(x.avant.d).getDate(), x.apres && new Date(x.apres.d).getDate()]);
        const compare = (evs, t = now, r = ref()) => C.comparerPlanning(r, evs, t, new Set());
        const sauf = (...titres) => base.filter((e) => !titres.includes(e.title));
    """

    def test_premiere_visite_et_rien_de_nouveau(self):
        r = self.node("dire([vu(C.comparerPlanning(null, base, now)), vu(compare(base)), ref().c.length]);")
        self.assertEqual(r, [[], [], 5])

    def test_chaque_changement(self):
        r = self.node("""
            dire({
              salle: compare([...sauf("R3.08 CM"), c("R3.08 CM", 22, 8, "Amphi Est")]).changements.map((x) => [x.genre, x.avant.s, x.apres.s]),
              annule: vu(compare(sauf("R3.08 CM"))),
              ajoute: vu(compare([...base, c("R3.12 TD", 24, 10)])),
              deplace: vu(compare([...sauf("R3.08 CM"), c("R3.08 CM", 24, 16)])),
              duree: vu(compare([...sauf("R3.08 CM"), c("R3.08 CM", 22, 8, "Salle 104", "x", 3)])),
              salleEnfinDonnee: compare([...sauf("R3.08 CM"), c("R3.08 CM", 22, 8, "Salle 9")], now, ref([...sauf("R3.08 CM"), c("R3.08 CM", 22, 8, "")])).changements.map((x) => [x.genre, x.avant.s]),
            });
        """)
        self.assertEqual(r["salle"], [["salle", ["Salle 104"], ["Amphi Est"]]])
        self.assertEqual(r["annule"], [["annule", "R3.08 CM", 22, None]])
        self.assertEqual(r["ajoute"], [["ajoute", "R3.12 TD", None, 24]])
        self.assertEqual(r["deplace"], [["deplace", "R3.08 CM", 22, 24]])
        self.assertEqual(r["duree"], [["deplace", "R3.08 CM", 22, 22]])
        self.assertEqual(r["salleEnfinDonnee"], [["salle", []]])

    def test_uid_instables(self):
        """ADE peut renuméroter tous les cours : le titre et l'horaire suffisent."""
        r = self.node("""
            const autres = base.map((e, i) => ({ ...e, uid: `neuf-${i}` }));
            dire([vu(compare(autres)), vu(compare(base.map((e) => ({ ...e, uid: "" })))),
                  vu(compare([...autres.filter((e) => e.title !== "R3.08 CM"), c("R3.08 CM", 24, 16, "Salle 104", "autre")]))]);
        """)
        self.assertEqual(r, [[], [], [["deplace", "R3.08 CM", 22, 24]]])

    def test_uid_stable_retrouve_un_cours_deplace_loin(self):
        """Déplacé au-delà des 14 jours : l'accueil charge deux mois, on le voit. Ce n'est pas une annulation."""
        r = self.node("dire(vu(compare([...sauf('R3.08 CM'), { ...c('R3.08 CM', 45, 8), uid: 'R3.08 CM22' }])));")
        self.assertEqual(r[0][:3], ["deplace", "R3.08 CM", 22])

    def test_doublons_par_groupe(self):
        r = self.node("""
            const double = [...base, c("R3.08 CM", 22, 8, "Salle 104", "g2")];                            // même salle, deux groupes
            const deuxSalles = [...base, c("R3.08 CM", 22, 8, "Salle 9", "g2")];
            dire([vu(compare(double)), vu(compare(base, now, ref(double))), vu(compare(base, now, ref(deuxSalles))), vu(compare(deuxSalles))]);
        """)
        self.assertEqual(r, [[], [], [], []])                                  # un groupe en plus ou en moins : doute, on se tait

    def test_dans_le_doute_rien(self):
        r = self.node("""
            // Deux séances du même cours bougent à la fois : impossible de dire laquelle est laquelle.
            const deux = [c("R3.06 TP", 24, 8), c("R3.06 TP", 25, 8)];
            const bouge = [c("R3.06 TP", 24, 14, "S", "a"), c("R3.06 TP", 28, 14, "S", "b")];
            const x = compare([...base, ...bouge], now, ref([...base, ...deux]));
            // Un titre réécrit pour le même créneau du même cours n'est ni une annulation ni un ajout.
            const renomme = compare([...sauf("R3.08 CM"), c("CM - R308 Probabilités G03", 22, 8)]);
            dire([vu(x), vu(C.comparerPlanning(x.ref, [...base, ...bouge], now, new Set())), vu(renomme)]);
        """)
        self.assertEqual(r, [[], [], []])

    def test_cours_termine_et_periode_qui_avance(self):
        r = self.node("""
            const loin = [c("R3.06 TD", 35, 8), c("R3.08 CM", 36, 8), c("R3.05 TD", 44, 8)];   // 4, 5 et 13 janvier
            let etat = ref([...base, ...loin]);
            const avant = etat.c.length, suite = [];
            for (let jour = 1; jour <= 10; jour++) {                       // une visite par jour, ADE ne donne plus les cours d'hier
              const t = now + jour * J, evs = [...base, ...loin].filter((e) => +e.e > t - 9 * H);
              const x = C.comparerPlanning(etat, evs, t, new Set());
              suite.push(...vu(x)); etat = x.ref;
            }
            // Un cours vraiment ajouté dans la période déjà connue reste signalé après toutes ces visites.
            const t = now + 10 * J;
            dire([avant, suite, etat.c.length, vu(C.comparerPlanning(etat, [...loin, c("R3.12 TD", 37, 8)], t, new Set())),
                  vu(C.comparerPlanning(ref(), loin, now + 30 * J, new Set()))]);
        """)
        self.assertEqual(r[0], 6)                                              # les 14 prochains jours seulement (jusqu'au 4 janvier)
        self.assertEqual(r[1], [])
        self.assertEqual(r[2], 3)
        self.assertEqual(r[3], [["ajoute", "R3.12 TD", None, 6]])
        self.assertEqual(r[4], [])                                             # un mois sans venir : on repart de l'état actuel

    def test_cours_deplace_puis_heure_d_origine_passee(self):
        """Le lundi 14 h devient jeudi : après lundi 14 h, la ligne reste « déplacé » et ne devient pas « ajouté »."""
        r = self.node("""
            const evs = [...sauf("R3.06 TD"), c("R3.06 TD", 24, 14, "Salle 104", "neuf")];
            const x = compare(evs), connus = new Set(x.changements.map((y) => y.cle));
            const y = C.comparerPlanning(x.ref, evs, now + 9 * H, connus);
            dire([vu(x), vu(y), x.changements[0].cle === y.changements[0].cle]);
        """)
        self.assertEqual(r, [[["deplace", "R3.06 TD", 21, 24]], [["deplace", "R3.06 TD", 21, 24]], True])

    def test_retour_a_l_etat_vu(self):
        r = self.node("""
            const change = compare([...sauf("R3.08 CM"), c("R3.08 CM", 22, 8, "Salle 210")]);
            const encore = C.comparerPlanning(change.ref, [...sauf("R3.08 CM"), c("R3.08 CM", 22, 8, "Salle 305")], now, new Set());
            const retour = C.comparerPlanning(encore.ref, base, now, new Set());
            const ajout = compare([...base, c("R3.12 TD", 24, 10)]);
            dire([encore.changements.map((x) => [x.avant.s, x.apres.s]), vu(retour), vu(C.comparerPlanning(ajout.ref, base, now, new Set()))]);
        """)
        self.assertEqual(r, [[[["Salle 104"], ["Salle 305"]]], [], []])       # 104 → 210 → 305 : une seule ligne

    def test_reponse_vide_ou_amputee(self):
        """ADE peut répondre sans erreur un calendrier vide : jamais « 12 cours annulés », et la référence ne bouge pas."""
        r = self.node("""
            const douze = Array.from({ length: 12 }, (_, i) => c(`R3.${10 + i} TD`, 22 + (i % 5), 8 + i / 2));
            const r0 = ref(douze);
            const vide = C.comparerPlanning(r0, [], now, new Set());
            const ampute = C.comparerPlanning(r0, douze.slice(0, 4), now, new Set());
            const apres = C.comparerPlanning(ampute.ref, douze, now + H, new Set());
            const lendemain = C.comparerPlanning(ampute.ref, douze.slice(0, 4), now + 25 * H, new Set());
            dire({ vide: [vide.changements, vide.ref === r0], premiere: C.comparerPlanning(null, [], now).ref, ampute: vu(ampute),
              cours: ampute.ref.c.length, apres: [vu(apres), apres.ref.c.length], lendemain: [vu(lendemain), lendemain.ref.c.length],
              retour: vu(C.comparerPlanning(lendemain.ref, [...douze.map((e) => (e === douze[3] ? { ...e, room: "Salle 9" } : e))], now + 26 * H, new Set())) });
        """)
        self.assertEqual(r["vide"], [None, True])
        self.assertIsNone(r["premiere"])                                       # sinon tout serait « ajouté » au retour d'ADE
        self.assertEqual([r["ampute"], r["cours"]], [None, 12])                # pas comparé : la référence garde les 12 cours
        self.assertEqual(r["apres"], [[], 12])
        self.assertEqual(r["lendemain"][0], [])                                # toujours pareil un jour après : on l'accepte en silence
        self.assertLess(r["lendemain"][1], 12)
        self.assertEqual([x[0] for x in r["retour"]], ["salle"])               # ADE revient : pas « 8 cours ajoutés », et le reste est comparé


# ── 2. Devoirs et documents ──────────────────────────────────
class MoodleTest(NodeTest):
    PREAMBULE = COMMUN + """
        const C = await import("./features/visite/comparer.js");
        const sec = (jours) => Math.round(now / 1000) + jours * 86400;
        const a = (id, due, status = "a_rendre") => ({ id, name: `TP${id}`, courseShort: "R3.06", due, status });
        const vu = (r) => r.changements && r.changements.map((x) => [x.genre, x.id, x.avant ?? null, x.apres]);
        const doc = (id, modified, kind = "pdf") => ({ id, name: `doc ${id}`, kind, modified });
        const cours = (id, ...items) => ({ id, short: `R3.0${id}`, name: `R3.0${id} Cours`, sections: [{ name: "S", items }] });
    """

    def test_devoirs(self):
        r = self.node("""
            const base = [a(1, sec(3)), a(2, sec(5)), a(3, 0)];
            const ref = C.comparerDevoirs(null, base, now).ref;
            dire({
              premiere: vu(C.comparerDevoirs(null, base, now)),
              rien: vu(C.comparerDevoirs(ref, base, now)),
              nouveau: vu(C.comparerDevoirs(ref, [...base, a(4, sec(9))], now)),
              date: vu(C.comparerDevoirs(ref, [a(1, sec(6)), a(2, sec(5)), a(3, sec(8))], now)),
              sansInteret: vu(C.comparerDevoirs(ref, [a(1, sec(6), "rendu"), a(2, sec(5)), a(3, 0), a(5, sec(2), "rendu"), a(6, sec(-9))], now)),
              vide: C.comparerDevoirs(ref, [], now).changements,
              revient: vu(C.comparerDevoirs(C.comparerDevoirs(ref, [a(1, sec(3))], now).ref, base, now)),
            });
        """)
        self.assertEqual(r["premiere"], [])
        self.assertEqual(r["rien"], [])
        self.assertEqual([x[:2] for x in r["nouveau"]], [["nouveau", 4]])
        self.assertEqual([x[:2] for x in r["date"]], [["date", 1], ["date", 3]])
        self.assertEqual(r["date"][0][3] - r["date"][0][2], 3 * 86400)
        self.assertEqual(r["sansInteret"], [])                                 # déjà rendu, ou devoir ancien rendu visible
        self.assertIsNone(r["vide"])
        self.assertEqual(r["revient"], [])                                     # masqué puis remontré : pas nouveau

    def test_documents(self):
        r = self.node("""
            const base = [cours(5, doc(1, 100), doc(2, 100)), cours(6, doc(3, 100))];
            const ref = C.comparerDocuments(null, base).ref;
            const essai = (cs, r = ref) => vu(C.comparerDocuments(r, cs));
            const enErreur = { ...cours(5), error: "Accès refusé" };
            dire({
              premiere: essai(base, null),
              change: essai([cours(5, doc(1, 150), doc(2, 100), doc(4, 200)), cours(6, doc(3, 90))]),
              forumEtDevoir: essai([cours(5, doc(1, 100), doc(2, 100), doc(8, 1, "forum"), doc(9, 1, "assign")), cours(6, doc(3, 100))]),
              nouveauCours: essai([...base, cours(7, doc(10, 5), doc(11, 5))]),
              erreur: essai([enErreur, cours(6, doc(3, 100))]),
              puisRetour: essai(base, C.comparerDocuments(ref, [enErreur, cours(6, doc(3, 100))]).ref),
              videPuisRetour: essai(base, C.comparerDocuments(ref, [cours(5), cours(6, doc(3, 100))]).ref),
              vide: C.comparerDocuments(ref, []).changements,
              erreurPremiere: Object.keys(C.comparerDocuments(null, [enErreur, cours(6, doc(3, 100))]).ref),
            });
        """)
        self.assertEqual(r["premiere"], [])
        self.assertEqual(r["change"], [["modifie", 1, 100, 150], ["nouveau", 4, None, 200]])
        for cas in ("forumEtDevoir", "nouveauCours", "erreur", "puisRetour", "videPuisRetour"):
            with self.subTest(cas=cas):
                self.assertEqual(r[cas], [])
        self.assertIsNone(r["vide"])
        self.assertEqual(r["erreurPremiere"], ["6"])                           # le cours en erreur sera découvert plus tard, en silence

    def test_expiration_a_sept_jours(self):
        r = self.node("""
            const ch = [{ cle: "d|1" }, { cle: "d|2" }];
            const j0 = C.suivre({ "p|x": 5 }, "d|", ch, now);
            const j6 = C.suivre(j0.depuis, "d|", ch, now + 6 * J), j7 = C.suivre(j6.depuis, "d|", ch, now + 7 * J);
            dire([j0.actifs.length, j0.depuis["p|x"], j6.actifs.length, j7.actifs.length, j7.perimes.length, Object.keys(j7.depuis),
                  Object.keys(C.suivre(j0.depuis, "d|", [ch[0]], now).depuis)]);
        """)
        self.assertEqual(r, [2, 5, 2, 0, 2, ["p|x"], ["p|x", "d|1"]])


# ── 3. Lignes affichées ──────────────────────────────────────
class TextesTest(NodeTest):
    PREAMBULE = COMMUN + """
        const T = await import("./features/visite/textes.js");
        const k = (t, jour, h, ...s) => ({ t, d: +c(t, jour, h).s, f: +c(t, jour, h).e, s });
        const lignes = (x) => T.lignes({ planning: [], notes: [], devoirs: [], documents: [], ...x }, new Date(now));
        const textes = (x) => lignes(x).map((l) => l.texte);
    """

    def test_planning(self):
        r = self.node("""
            const p = (genre, avant, apres) => ({ genre, cle: "x", avant, apres });
            const dit = (...x) => textes({ planning: [p(...x)] })[0];
            dire([
              dit("salle", k("R3.06 TD", 22, 10, "Salle 104"), k("R3.06 TD", 22, 10, "Salle 210")),
              dit("salle", k("TD - R306 Réseaux G03", 21, 10, "Amphi Est"), k("TD - R306 Réseaux G03", 21, 10, "Salle 210")),
              dit("salle", k("Anglais", 22, 10), k("Anglais", 22, 10, "Salle 210")),
              dit("annule", k("DS - R3.08 Probabilités", 22, 8), null),
              dit("ajoute", null, k("SAÉ 3.01 Projet", 28, 10.25, "Salle 118")),
              dit("deplace", k("R3.06 TD", 22, 10), k("R3.06 TD", 22, 14)),
              dit("deplace", k("R3.06 TD", 22, 10), k("R3.06 TD", 24, 14)),
              dit("deplace", { ...k("R3.06 TD", 22, 10) }, { ...k("R3.06 TD", 22, 10), f: +new Date(2026, 11, 22, 13) }),
            ]);
        """)
        self.assertEqual(r, [
            "R3.06 TD demain : salle 104 → 210",
            "R3.06 TD aujourd'hui : Amphi Est → Salle 210",
            "Anglais demain : salle 210",
            "DS de R3.08 demain à 8h00 : annulé",
            "SAÉ 3.01 ajouté : 28 déc. à 10h15, Salle 118",
            "R3.06 TD demain : 10h00 → 14h00",
            "R3.06 TD déplacé : demain 10h00 → jeudi 14h00",
            "R3.06 TD demain : fin à 13h00 au lieu de 12h00",
        ])

    def test_notes_devoirs_documents(self):
        r = self.node("""
            const s = (jour, h = 23.5) => +c("", jour, h).s / 1000;
            dire(textes({
              notes: [{ code: "R3.08", n: 1 }, { code: "SAÉ3.01", n: 2 }],
              devoirs: [{ genre: "date", nom: "TP4", avant: s(24), apres: s(27) }, { genre: "date", nom: "TP5", avant: s(24, 18), apres: s(24) },
                        { genre: "date", nom: "TP6", avant: s(28), apres: s(34) }, { genre: "date", nom: "TP7", avant: 0, apres: s(24) },
                        { genre: "date", nom: "TP8", avant: s(24), apres: 0 }, { genre: "nouveau", nom: "TP9", cours: "R3.06", apres: 0 }],
              documents: [{ genre: "nouveau", cours: { short: "R3.05" }, nom: "a" }, { genre: "nouveau", cours: { short: "R3.05" }, nom: "b" }, { genre: "nouveau", cours: { short: "R3.05" }, nom: "c" },
                          { genre: "modifie", cours: { short: "R3.06" }, nom: "TD3" },
                          { genre: "nouveau", cours: { short: "TBFTR307" }, nom: "d" }, { genre: "modifie", cours: { short: "TBFTR307" }, nom: "e" }, { genre: "modifie", cours: { short: "TBFTR307" }, nom: "f" }],
            }));
        """)
        self.assertEqual(r, [
            "Nouvelle note en R3.08", "2 nouvelles notes en SAÉ 3.01",
            "Date limite déplacée : TP4, 24 → 27 déc.", "Date limite déplacée : TP5, 24 déc., 18h00 → 23h30",
            "Date limite déplacée : TP6, 28 déc. → 3 janv.", "Date limite ajoutée : TP7, 24 déc.", "Date limite retirée : TP8",
            "Nouveau devoir en R3.06 : TP9",
            "3 nouveaux documents en R3.05", "Document modifié en R3.06 : TD3", "1 nouveau document et 2 modifiés en R3.07"])

    def test_ordre_et_liens(self):
        r = self.node("""
            const l = lignes({
              planning: [{ genre: "annule", cle: "a", avant: k("R3.01 TD", 28, 8), apres: null }, { genre: "deplace", cle: "b", avant: k("R3.05 TD", 22, 8), apres: k("R3.05 TD", 29, 8) },
                         { genre: "ajoute", cle: "c", avant: null, apres: k("R3.06 TD", 21, 14) }],
              notes: [{ code: "R3.08", n: 1 }], devoirs: [{ genre: "nouveau", nom: "TP", cours: "R3.06", apres: 0 }], documents: [{ genre: "nouveau", cours: { short: "R3.06", name: "R3.06 Réseaux" }, nom: "d" }] });
            dire(l.map((x) => [x.texte.slice(0, 12), x.href]));
        """)
        self.assertEqual(r, [
            ["R3.06 TD ajo", "#/planning?jour=2026-12-21"], ["R3.05 TD dép", "#/planning?jour=2026-12-29"],   # demain → plus tard : c'est urgent
            ["Nouvelle not", "#/notes"], ["Nouveau devo", "#/devoirs"], ["R3.01 TD 28 ", "#/planning?jour=2026-12-28"],
            ["Nouveau docu", "#/ressources?cours=R3.06"]])


# ── 4. Le bloc entier, avec le stockage ──────────────────────
class BlocTest(NodeTest):
    PREAMBULE = COMMUN + """
        const memoire = {};
        globalThis.localStorage = { getItem: (k) => memoire[k] ?? null, setItem: (k, v) => { memoire[k] = v; }, removeItem: (k) => { delete memoire[k]; } };
        const boites = {};
        class Boite {
          constructor() { this.innerHTML = ""; this.textContent = ""; this.isConnected = true; this.hidden = false; this.clic = null; }
          querySelector(s) { return boite(s); }
          addEventListener(_, f) { this.clic = f; }
          focus() {}
        }
        const boite = (s) => (boites[s] ||= new Boite());
        globalThis.document = { querySelector: boite, querySelectorAll: () => [] };
        const vraie = Date.now; Date.now = () => now;
        const { state } = await import("./core/state.js");
        const moi = (compte = "abc", ade = "lien1", autres = {}) => { state.me = { reperes: { compte, ade, filtre: "f", ...autres } }; };
        moi();
        const { blocVisite } = await import("./features/visite/bloc.js");
        const N = await import("./features/notes/data.js");
        const evs = (...x) => x;
        const BASE = {
          planning: [c("R3.06 TD", 22, 10, "Salle 104"), c("R3.08 CM", 23, 8), c("R3.01 TP", 24, 8), c("R3.05 TD", 28, 8), c("R3.07 CM", 29, 8)],
          devoirs: [{ id: 1, name: "TP4", courseShort: "R3.06", due: now / 1000 + 3 * 86400, status: "a_rendre" }],
          documents: [{ id: 5, short: "R3.05", name: "R3.05 Système", sections: [{ name: "S", items: [{ id: 1, name: "CM1", kind: "pdf", modified: 100 }] }] }],
          notes: { releve: { publie: true, modules: [{ code: "R3.08", evaluations: [{ id: 30, note: 17.25, date: "2026-12-20" }, { id: 31, note: null, date: "2026-12-30" }] }] } },
        };
        const copie = (x) => ({ planning: x.planning.map((e) => ({ ...e })), devoirs: x.devoirs.map((e) => ({ ...e })), documents: JSON.parse(JSON.stringify(x.documents)), notes: JSON.parse(JSON.stringify(x.notes)) });
        const CHANGE = copie(BASE);
        CHANGE.planning[0].room = "Salle 210";
        CHANGE.devoirs[0].due += 2 * 86400;
        CHANGE.documents[0].sections[0].items.push({ id: 2, name: "TD1", kind: "pdf", modified: 200 });
        CHANGE.notes.releve.modules[0].evaluations[1].note = 13.75;
        const boiteVisite = () => { boites["#visite"] = new Boite(); boites["#visite"].hidden = true; return boites["#visite"]; };
        const visite = async (x) => {
          const b = boiteVisite();
          const p = Object.fromEntries(Object.entries(x).map(([k, v]) => [k, v instanceof Error ? Promise.reject(v) : Promise.resolve(v)]));
          blocVisite(b, p);
          await new Promise((ok) => setTimeout(ok, 5));
          return b.hidden ? [] : [...b.innerHTML.matchAll(/<li[^>]*>.*?<a[^>]*>(.*?)<\\/a>/gs)].map((m) => m[1].replace(/<svg.*?<\\/svg>/gs, "").replace(/<[^>]+>/g, "").trim());
        };
        const cliquer = (attribut) => boites["#visite"].clic({ target: { closest: (s) => (s === `[${attribut}]` ? {} : null) } });
        const enPanne = (x) => Object.fromEntries(Object.entries(x).map(([k, v]) => [k, Array.isArray(v) ? Object.assign([...v], { panne: { depuis: 1, message: "m" } }) : { ...v, panne: { depuis: 1, message: "m" } }]));
    """
    TOUT = ["R3.06 TD demain : salle 104 → 210", "Nouvelle note en R3.08", "Date limite déplacée : TP4, 24 → 26 déc.", "Nouveau document en R3.05 : TD1"]

    def test_premiere_visite_puis_changements(self):
        r = self.node("dire([await visite(BASE), await visite(BASE), await visite(CHANGE), await visite(CHANGE)]);")
        self.assertEqual(r[:2], [[], []])                                      # même la note d'hier : première visite, rien
        self.assertEqual(r[2], self.TOUT)
        self.assertEqual(r[3], self.TOUT)                                      # revenir sur l'accueil ne l'efface pas

    def test_c_est_vu(self):
        r = self.node("""
            await visite(BASE); await visite(CHANGE);
            boite("#nav-notes").textContent = "1";
            cliquer("data-visite-vu");
            const cache = boites["#visite"].hidden, pastille = boite("#nav-notes").textContent;
            dire([cache, pastille, await visite(CHANGE), N.newEvals(CHANGE.notes.releve).size, await visite(BASE)]);
        """)
        self.assertEqual(r[:4], [True, "", [], 0])
        self.assertIn("R3.06 TD demain : salle 210 → 104", r[4])               # la référence est bien l'état vu

    def test_expiration(self):
        r = self.node("""
            await visite(BASE); await visite(CHANGE);
            now += 6 * J; const j6 = await visite(CHANGE), n6 = N.newEvals(CHANGE.notes.releve).size;
            now += 1 * J; const j7 = await visite(CHANGE), n7 = N.newEvals(CHANGE.notes.releve).size;
            dire([j6, n6, j7, n7]);
        """)
        self.assertEqual(r[0], self.TOUT[1:])                                  # le cours de mardi est passé : sa ligne aussi
        self.assertEqual(r[1:], [1, [], 0])                                    # le bloc et la pastille ensemble

    def test_page_notes_et_bloc_toujours_d_accord(self):
        r = self.node("""
            await visite(BASE); await visite(CHANGE);
            const avant = N.newEvals(CHANGE.notes.releve).size;
            N.markSeen(CHANGE.notes.releve);                                  // ce que fait la page Notes
            dire([avant, await visite(CHANGE)]);
        """)
        self.assertEqual(r, [1, [self.TOUT[0], *self.TOUT[2:]]])

    def test_panne_puis_retour(self):
        r = self.node("""
            await visite(BASE);
            const etat = memoire["visite:abc"];
            const vide = { planning: evs(), devoirs: [], documents: [], notes: BASE.notes };
            const gardees = await visite({ ...enPanne(CHANGE), notes: enPanne({ n: BASE.notes }).n });
            const coupe = await visite({ planning: new Error("503"), devoirs: new Error("503"), documents: new Error("503"), notes: new Error("503") });
            const creux = await visite(vide);
            const intact = memoire["visite:abc"] === etat;
            dire([gardees, coupe, creux, intact, await visite(BASE), await visite(CHANGE)]);
        """)
        self.assertEqual(r[:5], [[], [], [], True, []])
        self.assertEqual(r[5], self.TOUT)

    def test_un_service_en_panne_n_empeche_pas_les_autres(self):
        r = self.node("await visite(BASE); dire(await visite({ ...CHANGE, planning: new Error('503') }));")
        self.assertEqual(r, self.TOUT[1:])

    def test_changement_de_compte_et_de_lien_ade(self):
        r = self.node("""
            await visite(BASE);
            moi("autre"); const autre = await visite(CHANGE), pastille = N.newEvals(CHANGE.notes.releve).size;
            moi("abc", "lien2"); const lien = await visite(CHANGE);
            moi("abc", "lien2", { filtre: "g" }); const filtre = await visite({ ...CHANGE, devoirs: [...CHANGE.devoirs, { ...CHANGE.devoirs[0], id: 9 }] });
            dire([autre, pastille, lien, filtre, Object.keys(memoire).sort()]);
        """)
        self.assertEqual(r[0], [])
        self.assertEqual(r[1], 0)                                              # les notes d'un autre compte ne sont pas « nouvelles »
        self.assertEqual(r[2], self.TOUT[1:])                                  # nouveau lien ADE : seul le planning repart de zéro
        self.assertEqual(r[3], [self.TOUT[1]])                                 # autres cours masqués : Moodle repart de zéro
        self.assertEqual(r[4], ["visite:abc", "visite:autre"])

    def test_notes_deja_vues_avant_cette_version(self):
        r = self.node("""
            memoire["notes.seen"] = "[30]"; const n = [...N.newEvals(CHANGE.notes.releve)];
            moi("autre");
            dire([n, [...N.newEvals(CHANGE.notes.releve)], memoire["notes.seen"] ?? null]);
        """)
        self.assertEqual(r, [[31], [], None])                                  # reprises une fois, par le premier compte

    def test_aucune_note_dans_le_stockage(self):
        r = self.node("await visite(BASE); await visite(CHANGE); dire([memoire, boites['#visite'].innerHTML]);")
        self.assertIn('"notes":[30]', r[0]["visite:abc"])                      # l'identifiant de la note vue, rien d'autre
        for valeur in ("17.25", "17,25", "13.75", "13,75"):
            self.assertNotIn(valeur, r[0]["visite:abc"])
            self.assertNotIn(valeur, r[1])
        self.assertNotRegex(r[0]["visite:abc"], r'"(note|moyenne|teacher|prof|groups)"')

    def test_etat_illisible_ou_ancien(self):
        r = self.node("""
            const out = [];
            for (const abime of ["{pas du json", "null", "[]", '{"v":0,"planning":{"j":1}}', '{"v":1,"planning":{"j":"x","c":3},"devoirs":[],"documents":7,"notes":{},"depuis":4}']) {
              moi(`compte${out.length}`);
              memoire[`visite:compte${out.length}`] = abime;
              const premiere = await visite(BASE);
              out.push([premiere, (await visite(CHANGE)).length]);
            }
            globalThis.localStorage = { getItem() { throw new Error("interdit"); }, setItem() { throw new Error("interdit"); }, removeItem() { throw new Error("interdit"); } };
            moi("sans-stockage");
            out.push([await visite(BASE), (await visite(CHANGE)).length]);
            dire(out);
        """)
        self.assertEqual(r, [[[], 4]] * 6)                                     # sans stockage, ça marche le temps de la page

    def test_sans_compte_connu_rien_n_est_garde(self):
        """Serveur pas encore relancé après une mise à jour, ou « Tout effacer » pendant qu'une réponse est en route."""
        r = self.node("""
            memoire["notes.seen"] = "[30]"; state.me = {};
            const sans = [await visite(BASE), Object.keys(memoire)];
            moi(); await visite(BASE);
            state.me.reperes = null; for (const k of Object.keys(memoire)) delete memoire[k];
            await visite(CHANGE); N.newEvals(CHANGE.notes.releve); N.markSeen(CHANGE.notes.releve);
            dire([...sans, Object.keys(memoire)]);
        """)
        self.assertEqual(r, [[], ["notes.seen"], []])

    def test_cinq_lignes_puis_les_autres(self):
        r = self.node("""
            await visite(BASE);
            const x = copie(CHANGE);
            for (let i = 0; i < 3; i++) x.documents[0].sections[0].items.push({ id: 90 + i, name: "x", kind: "pdf", modified: 1 });
            x.devoirs.push(...[7, 8, 9].map((id) => ({ ...x.devoirs[0], id, name: `Devoir <${id}>` })));
            const cinq = await visite(x), html = boites["#visite"].innerHTML;
            cliquer("data-visite-tout"); const tout = (boites["#visite"].innerHTML.match(/<li/g) || []).length;
            dire([cinq.length, html.includes("Voir les 2 autres"), html.includes("<7>"), tout, (await visite(x)).length]);
        """)
        self.assertEqual(r, [5, True, False, 7, 7])                            # reste déplié quand l'accueil se redessine


# ── 5. Serveur, démo, structure ──────────────────────────────
class ReperesTest(unittest.TestCase):
    LIEN = "https://edtweb.univ-cotedazur.fr/jsp/custom/modules/plannings/anonymous_cal.jsp?data=JETONSECRET123,1&firstDate=2026-01-01"

    def reperes(self, login="ab123456", lien=LIEN, masques=()):
        d = load_dashboard()
        valeurs = {"ADE_ICAL_URL": lien, "COURS_MASQUES": list(masques), "UNICA_LOGIN": ""}
        vrai = d.opt
        with mock.patch.object(d, "DEMO", False), mock.patch.dict(d.SESSION, {"ok": True, "login": login}), \
                mock.patch.object(d, "opt", lambda n: valeurs.get(n, vrai(n) if n not in valeurs else None)):
            return d._reperes()

    def test_empreintes(self):
        a = self.reperes()
        self.assertEqual(a, self.reperes())
        self.assertEqual(a, self.reperes(login=" AB123456 "))
        self.assertEqual(a["ade"], self.reperes(lien=self.LIEN.replace("2026-01-01", "2026-09-01"))["ade"])   # seules les dates changent
        self.assertNotEqual(a["compte"], self.reperes(login="cd123456")["compte"])
        self.assertNotEqual(a["ade"], self.reperes(lien=self.LIEN.replace("SECRET123", "SECRET456"))["ade"])
        self.assertNotEqual(a["filtre"], self.reperes(masques=["Bibliothèque"])["filtre"])
        self.assertEqual(self.reperes(masques=["a", "b"])["filtre"], self.reperes(masques=["b", "a"])["filtre"])

    def test_ni_identifiant_ni_lien(self):
        texte = json.dumps(self.reperes())
        self.assertNotIn("ab123456", texte)
        self.assertNotIn("JETONSECRET", texte)
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", v) for v in self.reperes().values()))


class DemoTest(NodeTest):
    PREAMBULE = BlocTest.PREAMBULE

    @staticmethod
    def donnees(quand):
        """Réponses de la démo lancée à ce moment-là."""
        class Jour(dt.date):
            today = classmethod(lambda _: quand.date())

        class Moment(dt.datetime):
            now = classmethod(lambda _, tz=None: quand)

        horloge = types.SimpleNamespace(date=Jour, datetime=Moment, time=dt.time, timedelta=dt.timedelta)
        with mock.patch.object(demo, "dt", horloge), mock.patch.object(demo, "T0", quand.timestamp()):
            return {"me": demo.reperes(), "events": demo.events(quand.date(), quand.date() + dt.timedelta(days=60)), "notes": demo.notes(),
                    "devoirs": demo.assignments(), "documents": demo.resources(), "now": int(quand.timestamp() * 1000)}

    def test_au_moins_un_changement_de_chaque_type(self):
        """Quel que soit le jour et l'heure où on lance la démo."""
        moments = [dt.datetime(2026, 12, 14 + j, h) for j in range(7) for h in (7, 13, 23)]
        r = self.node(f"const TOUT = {json.dumps([self.donnees(q) for q in moments])}, out = [];" + """
            for (const D of TOUT) {
              now = D.now; state.me = { reperes: D.me };
              memoire["visite:demo"] = JSON.stringify({ v: 1, lancement: "ancien" });          // une démo précédente
              const x = { planning: D.events.map((e) => ({ ...e, s: new Date(e.start), e: new Date(e.end) })), devoirs: D.devoirs, documents: D.documents, notes: D.notes };
              const cinq = await visite(x);
              cliquer("data-visite-tout");
              const tout = await visite(x);
              cliquer("data-visite-vu");
              out.push([cinq, tout, await visite(x)]);
            }
            dire(out);
        """)
        for quand, (cinq, tout, apres) in zip(moments, r):
            self.assertEqual((len(cinq), apres), (5, []), quand)
            texte = " | ".join(tout)
            for motif in (r"demain : .+ → ", r"déplacé : ", r": annulé", r"ajouté : ", r"Nouvelle note en ", r"Nouveau devoir",
                          r"Date limite déplacée", r"nouveaux documents en ", r"Document modifié en "):
                with self.subTest(quand=str(quand), motif=motif):
                    self.assertRegex(texte, motif)

    def test_l_assistant_de_la_demo_est_une_premiere_visite(self):
        self.assertNotIn("etat", demo.reperes(premiere_visite=True))
        self.assertIn("etat", demo.reperes())

    def test_les_dates_de_la_demo_ne_bougent_pas(self):
        """Sinon chaque visite annoncerait des dates limites déplacées et des documents modifiés."""
        def vu():
            return ([(a["id"], a["due"]) for a in demo.assignments()],
                    [(c["id"], [(i["id"], i["modified"]) for s in c["sections"] for i in s["items"]]) for c in demo.resources()])
        avant = vu()
        with mock.patch.object(time, "time", return_value=time.time() + 90):
            self.assertEqual(vu(), avant)


class StructureTest(unittest.TestCase):
    def test_l_accueil_partage_ses_donnees(self):
        """Le bloc reçoit les réponses que l'accueil affiche : il ne demande rien lui-même."""
        home = lire("views", "home.js")
        self.assertIn("blocVisite(", home)
        for appel in ("planning(today, addDays(today, 60))", "assignments()", "notesData()"):
            self.assertEqual(home.count(appel), 1, appel)
        bloc = lire("features", "visite", "bloc.js")
        self.assertNotRegex(bloc, r"\b(planning|assignments|resources|notesData|api)\(")

    def test_planning_ouvert_au_bon_jour(self):
        src = lire("views", "planning.js")
        self.assertIn('get("jour")', src)
        self.assertIn("replaceState", src)                                     # lu une fois : les flèches et la minute gardent la main

    def test_tout_effacer(self):
        src = lire("views", "reglages.js")
        self.assertLess(src.index("state.me.reperes = null"), src.index("localStorage.clear()"))   # une réponse tardive ne réécrit rien

    def test_nouveau_lien_ade_connu_avant_de_redessiner(self):
        src = lire("features", "ade", "form.js")
        self.assertLess(src.index('dropStore("/api/planning")'), src.index("await refreshMe()"))
        self.assertLess(src.index("await refreshMe()"), src.index("onOk(r)"))


if __name__ == "__main__":
    unittest.main()
