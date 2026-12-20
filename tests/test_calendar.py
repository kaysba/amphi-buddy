"""Export calendrier .ics : format RFC 5545, UID stables, clé d'accès, contenu (DS, devoirs non rendus, rappels).

Le serveur tourne en mode démo (aucun réseau, aucun fichier écrit) ; les réglages restent en mémoire.
"""
import datetime as dt
import http.client
import json
import os
import re
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import calendrier, demo, ds, settings  # noqa: E402
from sources.settings import ReglageInvalide, opt  # noqa: E402
from tests.test_settings import load_dashboard  # noqa: E402

UTC = dt.timezone.utc


def deplier(texte):
    """Lignes logiques d'un .ics (inverse du pliage)."""
    out = []
    for ligne in texte.split("\r\n"):
        if ligne.startswith(" ") and out:
            out[-1] += ligne[1:]
        else:
            out.append(ligne)
    return out[:-1] if out and out[-1] == "" else out


def vevents(texte):
    evs, cur = [], None
    for ligne in deplier(texte):
        if ligne == "BEGIN:VEVENT":
            cur = []
        elif ligne == "END:VEVENT":
            evs.append(cur)
            cur = None
        elif cur is not None:
            cur.append(ligne)
    return evs


def prop(ev, nom):
    return next((l.split(":", 1)[1] for l in ev if l.split(":", 1)[0].split(";")[0] == nom), None)


def creneau(titre, debut, heures=2, salle="Amphi Est", prof="M. Garnier"):
    return {"uid": "x", "title": titre, "type": "Examen", "room": salle, "teacher": prof, "groups": ["G1"],
            "start": debut.isoformat(), "end": (debut + dt.timedelta(hours=heures)).isoformat()}


def devoir(i, nom, due, status="a_rendre", court="R3.06"):
    return {"id": i, "cmid": 100 + i, "name": nom, "course": "Cours", "courseShort": court, "due": int(due.timestamp()),
            "cutoff": 0, "opens": 0, "status": status, "graded": False,
            "url": f"https://lms.example.fr/mod/assign/view.php?id={100 + i}"}


class FormatTest(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
        demain = (self.now + dt.timedelta(days=1)).astimezone()
        self.events = [
            creneau("DS - R3.06 Réseaux, partie 1; QCM", demain, prof="Mme Haddad"),
            creneau("DS - R3.06 Réseaux, partie 1; QCM", demain, prof="Mme Haddad"),   # même DS, autre groupe
            creneau("R3.06 Réseaux CM", demain + dt.timedelta(hours=3)),             # pas un DS
            creneau("Réunion ADS projet", demain + dt.timedelta(hours=5)),           # ADS n'est pas un DS
            creneau("DS - R3.01 Web", self.now - dt.timedelta(days=2)),              # passé
        ]
        self.devoirs = [
            devoir(1, "Compte rendu TP3 " + "très long " * 8, self.now + dt.timedelta(days=3)),
            devoir(2, "TP4, brouillon", self.now + dt.timedelta(days=5), status="brouillon"),
            devoir(3, "Déjà rendu", self.now + dt.timedelta(days=4), status="rendu"),
            devoir(4, "En retard", self.now - dt.timedelta(days=1)),
        ]
        self.ics = calendrier.calendrier(self.events, self.devoirs, self.now)

    def test_crlf_et_lignes_pliees_a_75_octets(self):
        self.assertTrue(self.ics.endswith("END:VCALENDAR\r\n"))
        self.assertNotIn("\n", self.ics.replace("\r\n", ""))
        brutes = self.ics.split("\r\n")[:-1]
        for ligne in brutes:
            self.assertLessEqual(len(ligne.encode("utf-8")), 75, ligne)
        self.assertTrue(any(l.startswith(" ") for l in brutes), "le titre long doit être plié")
        lignes = deplier(self.ics)
        self.assertEqual(lignes[0], "BEGIN:VCALENDAR")
        self.assertIn("VERSION:2.0", lignes)
        self.assertTrue(any(l.startswith("PRODID:") for l in lignes))
        self.assertEqual(sum(l == "BEGIN:VEVENT" for l in lignes), sum(l == "END:VEVENT" for l in lignes))
        for ev in vevents(self.ics):
            for nom in ("UID", "DTSTAMP", "DTSTART", "SUMMARY"):
                self.assertIsNotNone(prop(ev, nom), nom)

    def test_pliage_ne_coupe_pas_un_caractere(self):
        ligne = "SUMMARY:" + "é–" * 60
        morceaux = calendrier.plier(ligne)
        self.assertGreater(len(morceaux), 1)
        for m in morceaux:
            m.encode("utf-8")
            self.assertLessEqual(len(m.encode("utf-8")), 75)
        self.assertEqual(morceaux[0] + "".join(m[1:] for m in morceaux[1:]), ligne)

    def test_echappement(self):
        self.assertEqual(calendrier.echapper("a,b;c\\d\ne"), "a\\,b\\;c\\\\d\\ne")
        sommaires = [prop(ev, "SUMMARY") for ev in vevents(self.ics)]
        self.assertIn("DS - R3.06 Réseaux\\, partie 1\\; QCM", sommaires)
        self.assertIn("À rendre : TP4\\, brouillon (R3.06)", sommaires)

    def test_ds_dedoublonnes_et_filtres(self):
        ds_evs = [ev for ev in vevents(self.ics) if prop(ev, "UID").startswith("ds-")]
        self.assertEqual(len(ds_evs), 1)
        self.assertEqual(prop(ds_evs[0], "LOCATION"), "Amphi Est")
        self.assertRegex(prop(ds_evs[0], "DTSTART"), r"^\d{8}T\d{6}Z$")

    def test_devoir_rendu_ou_passe_absent(self):
        uids = [prop(ev, "UID") for ev in vevents(self.ics)]
        self.assertIn("devoir-1@iut-dashboard", uids)
        self.assertIn("devoir-2@iut-dashboard", uids)       # brouillon : pas encore rendu
        self.assertNotIn("devoir-3@iut-dashboard", uids)    # rendu
        self.assertNotIn("devoir-4@iut-dashboard", uids)    # échéance passée

    def test_rappels_veille_18h_et_2h_avant(self):
        ev = next(ev for ev in vevents(self.ics) if prop(ev, "UID") == "devoir-1@iut-dashboard")
        self.assertEqual(ev.count("BEGIN:VALARM"), 2)
        self.assertIn("TRIGGER:-PT2H", ev)
        trig = next(l for l in ev if l.startswith("TRIGGER;VALUE=DATE-TIME:"))
        rappel = dt.datetime.strptime(trig.split(":", 1)[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).astimezone()
        due = (self.now + dt.timedelta(days=3)).astimezone()
        self.assertEqual((rappel.date(), rappel.hour, rappel.minute), (due.date() - dt.timedelta(days=1), 18, 0))
        self.assertEqual(ev.count("ACTION:DISPLAY"), 2)
        self.assertEqual(prop(ev, "URL"), "https://lms.example.fr/mod/assign/view.php?id=101")

    def test_rien_de_prive(self):
        self.assertNotIn("Haddad", self.ics)
        self.assertNotIn("Garnier", self.ics)
        self.assertNotIn("G1", self.ics)
        self.assertNotIn("anonymous_cal", self.ics)

    def test_uid_stables(self):
        plus_tard = self.now + dt.timedelta(minutes=30)
        autre = calendrier.calendrier(list(reversed(self.events)), list(reversed(self.devoirs)), plus_tard)
        self.assertEqual(sorted(prop(ev, "UID") for ev in vevents(self.ics)),
                         sorted(prop(ev, "UID") for ev in vevents(autre)))
        self.assertRegex(calendrier.uid_ds(self.events[0]), r"^ds-[0-9a-f]{16}@iut-dashboard$")


class RegleDSTest(unittest.TestCase):
    def test_meme_regle_que_le_js(self):
        with open(os.path.join(ROOT, "web", "js", "components", "ds.js"), encoding="utf-8") as f:
            m = re.search(r"export const DS_RE = /(.+)/(\w*);", f.read())
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), ds.DS_RE.pattern)
        self.assertEqual(m.group(2), "i")
        self.assertTrue(ds.DS_RE.flags & re.I)

    def test_exemples(self):
        for t in ("DS - R3.08", "DS2 - R3.05", "Rattrapage (DS)", "R3.01 DS", "ds: web"):
            self.assertTrue(ds.is_ds(t), t)
        for t in ("Réunion ADS projet", "DSI", "Deds", "R3.01 TD", "", None):
            self.assertFalse(ds.is_ds(t), t)


class RouteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load_dashboard()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), cls.d.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        avant = settings.tout().get("CALENDAR_KEY")
        self.addCleanup(lambda: settings.enregistrer({"CALENDAR_KEY": avant}))
        settings.enregistrer({"CALENDAR_KEY": None})

    def req(self, method, path, payload=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        body = json.dumps(payload).encode() if payload is not None else None
        c.request(method, path, body=body, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        raw, headers = r.read(), dict(r.getheaders())
        c.close()
        return r.status, headers, raw

    def cle(self, nouvelle=False):
        st, _, raw = self.req("POST", "/api/calendar/key", {"nouvelle": nouvelle})
        self.assertEqual(st, 200)
        lien = json.loads(raw)["lien"]
        self.assertRegex(lien, r"^/api/calendar\.ics\?k=[A-Za-z0-9_-]{32}$")
        return lien

    def test_sans_cle_ou_mauvaise_cle_404(self):
        self.assertEqual(self.req("GET", "/api/calendar.ics")[0], 404)
        self.assertEqual(self.req("GET", "/api/calendar.ics?k=")[0], 404)
        lien = self.cle()
        self.assertEqual(self.req("GET", "/api/calendar.ics")[0], 404)
        self.assertEqual(self.req("GET", "/api/calendar.ics?k=" + "x" * 32)[0], 404)
        self.assertEqual(self.req("GET", lien[:-1] + ("A" if lien[-1] != "A" else "B"))[0], 404)

    def test_ics_sans_session_avec_la_cle(self):
        lien = self.cle()
        with mock.patch.object(self.d, "logged_in", return_value=False):
            st, h, raw = self.req("GET", lien)
            self.assertEqual(self.req("GET", "/api/planning")[0], 401)   # le reste de l'API demande une session
        self.assertEqual(st, 200)
        self.assertTrue(h["Content-Type"].startswith("text/calendar"))
        texte = raw.decode("utf-8")
        uids = [prop(ev, "UID") for ev in vevents(texte)]
        self.assertTrue(any(u.startswith("ds-") for u in uids))
        self.assertTrue(any(u.startswith("devoir-") for u in uids))
        rendus = [a["id"] for a in demo.assignments() if a["status"] == "rendu"]
        for i in rendus:
            self.assertNotIn(f"devoir-{i}@iut-dashboard", uids)
        self.assertNotIn("Réunion ADS", texte)
        self.assertNotIn("Haddad", texte)
        # Deux appels : mêmes UID.
        self.assertEqual(uids, [prop(ev, "UID") for ev in vevents(self.req("GET", lien)[2].decode("utf-8"))])

    def test_telechargement(self):
        _, h, _ = self.req("GET", self.cle() + "&download=1")
        self.assertIn("attachment", h["Content-Disposition"])
        self.assertIn(".ics", h["Content-Disposition"])

    def test_fichier_amphi_buddy_ics_mais_uid_inchanges(self):
        lien = self.cle()
        _, h, _ = self.req("GET", lien + "&download=1")
        self.assertEqual(h["Content-Disposition"], 'attachment; filename="amphi-buddy.ics"')
        st, h, raw = self.req("GET", lien)
        self.assertEqual(h["Content-Disposition"], 'inline; filename="amphi-buddy.ics"')
        self.assertTrue(h["Server"].startswith("amphi-buddy"))
        uids = [prop(ev, "UID") for ev in vevents(raw.decode("utf-8"))]
        self.assertTrue(uids)
        for u in uids:   # l'ancien nom reste dans les UID : sinon tous les événements seraient en double chez les abonnés
            self.assertTrue(u.endswith("@iut-dashboard"), u)
        self.assertEqual(calendrier.DOMAINE_UID, "iut-dashboard")
        with open(os.path.join(ROOT, "web", "js", "views", "reglages.js"), encoding="utf-8") as f:
            self.assertIn('download: "amphi-buddy.ics"', f.read())     # nom du fichier enregistré par le bouton


    def test_cle_stable_puis_nouvelle_cle_revoque_l_ancienne(self):
        ancien = self.cle()
        self.assertEqual(self.cle(), ancien)                    # créée une seule fois
        self.assertEqual(json.loads(self.req("GET", "/api/me")[2])["settings"]["calendrier"], ancien)
        nouveau = self.cle(nouvelle=True)
        self.assertNotEqual(nouveau, ancien)
        self.assertEqual(self.req("GET", ancien)[0], 404)
        self.assertEqual(self.req("GET", nouveau)[0], 200)

    def test_cle_pas_modifiable_par_les_reglages(self):
        st, _, _ = self.req("POST", "/api/settings", {"CALENDAR_KEY": "a" * 32})
        self.assertEqual(st, 400)
        self.assertEqual(opt("CALENDAR_KEY"), "")
        with self.assertRaises(ReglageInvalide):
            settings.valider("CALENDAR_KEY", "trop-court")

    def test_creation_de_cle_demande_une_session(self):
        with mock.patch.object(self.d, "logged_in", return_value=False):
            self.assertEqual(self.req("POST", "/api/calendar/key", {})[0], 401)


class NomDeLApplicationTest(unittest.TestCase):
    """L'application s'appelle Amphi Buddy : l'ancien nom ne reste que là où il est voulu."""
    ANCIEN = re.compile(r"Dashboard IUT|Tableau de bord IUT|IUTDashboard|iut-dashboard", re.I)
    IGNORES = {".git", ".cache", ".claude", "__pycache__", "maquettes", "captures", "fixtures"}
    EXTENSIONS = (".py", ".js", ".html", ".css", ".md", ".bat", ".sh", ".command", ".json", ".txt")
    # Voulu : DOMAINE_UID (UID des événements déjà abonnés) et les tests qui le vérifient.
    AUTORISES = {"sources/calendrier.py", "tests/test_calendar.py"}

    def test_plus_d_ancien_nom(self):
        for d, dossiers, noms in os.walk(ROOT):
            dossiers[:] = [x for x in dossiers if x not in self.IGNORES]
            for nom in noms:
                chemin = os.path.relpath(os.path.join(d, nom), ROOT).replace(os.sep, "/")
                if not nom.endswith(self.EXTENSIONS) or chemin in self.AUTORISES:
                    continue
                with open(os.path.join(d, nom), encoding="utf-8") as f:
                    for n, ligne in enumerate(f, 1):
                        if self.ANCIEN.search(ligne):
                            # Seule exception : l'ancienne adresse GitHub, citée dans le README (elle redirige).
                            self.assertTrue(chemin == "README.md" and "github.com/kaysba/iut-dashboard" in ligne,
                                            f"{chemin}:{n} : {ligne.strip()[:80]}")


if __name__ == "__main__":
    unittest.main()
