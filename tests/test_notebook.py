"""Gemini Notebook : quels documents proposer, leur suivi et l'envoi. Contre le faux Google local ; jamais de doublon."""
import collections
import datetime as dt
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sources import revisions  # noqa: E402
from sources import common, notebook as nk, notebook_api as nb  # noqa: E402
from sources.common import DocumentManquant, ServiceIndisponible, SourceError, load_secret  # noqa: E402
from tests.aide import attendre_serveur  # noqa: E402
from tests.faux_google import erreur, fichier_client  # noqa: E402
from tests.test_notebook_api import AvecGoogle  # noqa: E402
from tests.test_settings import load_dashboard  # noqa: E402

LE_23 = dt.datetime(2026, 12, 23, 10).timestamp()


def fichier(nom, taille=1000, modifie=LE_23, chemin="/"):
    return {"name": nom, "size": taille, "path": chemin, "fileurl": f"https://moodle.exemple/pluginfile.php{chemin}{nom}",
            "modified": modifie}


def element(i, nom, kind="pdf", cat="CM", fichiers=None, mod="resource", modifie=LE_23):
    return {"id": i, "name": nom, "kind": kind, "mod": mod, "category": cat, "modified": modifie,
            "files": [fichier(f"{nom}.pdf", modifie=modifie)] if fichiers is None else fichiers}


def un_cours(*elements, ident=105, nom="R3.08 Probabilités"):
    return {"id": ident, "name": nom, "short": "R3.08", "sections": [{"name": "Général", "items": list(elements)}]}


def fiche(documents=None, attente=None, anciens=None, notebook="notebooks/nb-1"):
    return {"notebook": notebook, "auto": False, "documents": documents or {}, "attente": attente or {}, "anciens": anciens or []}


def suivie(titre, n, etat="ACTIVE", modifie=LE_23, taille=1000):
    return {"titre": titre, "source": f"notebooks/nb-1/sources/s{n}", "etat": etat, "modifie": modifie, "taille": taille}


def source(n, titre, etat="ACTIVE"):
    return {"name": f"notebooks/nb-1/sources/s{n}", "displayName": titre, "state": etat}


# ── 1. Documents proposés ────────────────────────────────────
class DocumentsTest(unittest.TestCase):
    def test_un_fichier_par_element_sauf_les_activites(self):
        cours = un_cours(
            element(1, "Poly"),
            element(2, "Deux fichiers", fichiers=[fichier("a.pdf"), fichier("b.pdf")]),
            element(3, "Dossier TD", kind="folder", mod="folder", cat="TD",
                    fichiers=[fichier("un.pdf"), fichier("un.pdf", chemin="/corrigés/")]),
            element(4, "Rendu", kind="assign", mod="assign"), element(5, "Forum", kind="forum"),
            element(6, "Page", kind="page"), element(7, "Quiz", kind="quiz"), element(8, "Lien", kind="link", mod="url"),
            element(9, "Vide", fichiers=[]))
        docs = nk.documents_du_cours(cours)
        self.assertEqual([(d["cle"], d["titre"], d["nom"], d["cat"]) for d in docs], [
            ("1", "Poly", "Poly.pdf", "CM"), ("2", "Deux fichiers", "a.pdf", "CM"),
            ("3:/un.pdf", "un.pdf", "un.pdf", "TD"), ("3:/corrigés/un.pdf", "un.pdf", "un.pdf", "TD")])
        self.assertTrue(all("pluginfile" not in d["cle"] for d in docs), "jamais l'adresse dans la clé")

    def test_types_acceptes_avec_leur_vrai_type(self):
        attendus = {
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "odt": "application/vnd.oasis.opendocument.text", "rtf": "application/rtf", "epub": "application/epub+zip",
            "txt": "text/plain", "md": "text/markdown", "csv": "text/csv",
        }
        cours = un_cours(*[element(i, ext, fichiers=[fichier(f"cours.{ext.upper()}")]) for i, ext in enumerate(attendus)])
        docs = nk.documents_du_cours(cours)
        self.assertEqual([(d["mime"], d["raison"]) for d in docs], [(m, "") for m in attendus.values()])

    def test_refus_avec_la_raison(self):
        docs = nk.documents_du_cours(un_cours(
            element(1, "a", fichiers=[fichier("sources.zip")]), element(2, "b", fichiers=[fichier("sans_extension")]),
            element(3, "c", fichiers=[fichier("enorme.pdf", taille=200 * 1048576 + 1)]),
            element(4, "d", fichiers=[fichier("juste.pdf", taille=200 * 1048576)])))
        self.assertEqual([bool(d["raison"]) for d in docs], [True, True, True, False])
        self.assertIn("200 Mo", docs[2]["raison"])
        self.assertEqual({nk.etat_de(d, fiche()) for d in docs[:3]}, {"refuse"})

    def test_etats(self):
        doc = nk.documents_du_cours(un_cours(element(1, "Poly")))[0]
        cas = {
            "nouveau": fiche(),
            "envoye": fiche({"1": suivie("Poly.pdf", 1)}),
            "traitement": fiche({"1": suivie("Poly.pdf", 1, "PROCESSING")}),
            "echec": fiche({"1": suivie("Poly.pdf", 1, "FAILED")}),
            "retire": fiche({"1": suivie("Poly.pdf", 1, "RETIRE", modifie=1)}),      # modifié aussi : retiré l'emporte
            "modifie": fiche({"1": suivie("Poly.pdf", 1, modifie=1)}),
        }
        for attendu, f in cas.items():
            with self.subTest(etat=attendu):
                self.assertEqual(nk.etat_de(doc, f), attendu)
        self.assertEqual(nk.etat_de(doc, fiche({"1": suivie("Poly.pdf", 1, taille=999)})), "modifie", "la taille compte aussi")

    def coches(self, docs, f=None, occupees=0):
        f = f or fiche()
        return nk.coches([{**d, "etat": nk.etat_de(d, f)} for d in docs], occupees)

    def test_coches_par_type_puis_les_plus_recents(self):
        cats = ["Autre", "TP", "TD", "CM", "Examen"]
        docs = nk.documents_du_cours(un_cours(*[element(i, f"d{i}", cat=cats[i % 5], modifie=1000 + i) for i in range(10)]))
        self.assertEqual(self.coches(docs, occupees=47), {"9", "4", "8"})        # Examen récent, Examen, puis CM récent

    def test_cinquante_places(self):
        docs = nk.documents_du_cours(un_cours(*[element(i, f"d{i}", modifie=1000 + i) for i in range(80)]))
        self.assertEqual(self.coches(docs), {str(i) for i in range(30, 80)})
        self.assertEqual(self.coches(docs, occupees=45), {str(i) for i in range(75, 80)})
        self.assertEqual(self.coches(docs, occupees=60), set())

    def test_seuls_les_nouveaux_et_modifies_sont_coches(self):
        docs = nk.documents_du_cours(un_cours(*[element(i, f"d{i}") for i in range(1, 6)],
                                              element(6, "z", fichiers=[fichier("z.zip")])))
        f = fiche({"1": suivie("d1.pdf", 1), "2": suivie("d2.pdf", 2, "RETIRE"), "3": suivie("d3.pdf", 3, "FAILED"),
                   "4": suivie("d4.pdf", 4, modifie=1)})
        self.assertEqual(self.coches(docs, f), {"4", "5"})


# ── 2. Rapprochement ─────────────────────────────────────────
class RapprocherTest(unittest.TestCase):
    def attente(self, titre, modifie=LE_23):
        return {"titre": titre, "modifie": modifie, "taille": 1000}

    def test_adopte_ce_qui_est_arrive_puis_vide_l_attente(self):
        f = fiche(attente={"1": self.attente("Poly.pdf"), "2": self.attente("Absent.pdf")})
        nk.rapprocher(f, [source(1, "POLY.pdf", "PROCESSING")])
        self.assertEqual(f["documents"], {"1": suivie("Poly.pdf", 1, "PROCESSING")})
        self.assertEqual(f["attente"], {})

    def test_une_source_deja_connue_n_est_pas_adoptee(self):
        f = fiche({"1": suivie("Poly.pdf", 1)}, {"2": self.attente("Poly.pdf")})
        nk.rapprocher(f, [source(1, "Poly.pdf")])
        self.assertEqual(list(f["documents"]), ["1"])

    def test_etats_mis_a_jour_et_retires(self):
        f = fiche({"1": suivie("a", 1, "PROCESSING"), "2": suivie("b", 2), "3": suivie("c", 3)},
                  anciens=[{"titre": "vieux", "source": "notebooks/nb-1/sources/s8"},
                           {"titre": "supprimé", "source": "notebooks/nb-1/sources/s9"}])
        nk.rapprocher(f, [source(1, "a"), source(3, "c", "DELETING"), source(8, "vieux")])
        self.assertEqual({k: e["etat"] for k, e in f["documents"].items()}, {"1": "ACTIVE", "2": "RETIRE", "3": "RETIRE"})
        self.assertEqual([a["titre"] for a in f["anciens"]], ["vieux"])

    def test_la_version_remplacee_passe_dans_les_anciens(self):
        f = fiche({"1": suivie("Poly.pdf", 1, modifie=1)}, {"1": self.attente("Poly (version).pdf")})
        nk.rapprocher(f, [source(1, "Poly.pdf"), source(2, "Poly (version).pdf")])
        self.assertEqual(f["documents"]["1"]["source"], "notebooks/nb-1/sources/s2")
        self.assertEqual(f["anciens"], [{"titre": "Poly.pdf", "source": "notebooks/nb-1/sources/s1"}])

    def test_les_cles_incertaines_restent_en_attente(self):
        f = fiche(attente={"1": self.attente("Poly.pdf")})
        nk.rapprocher(f, [], garder={"1"})
        self.assertEqual(list(f["attente"]), ["1"])


# ── 3. Envoi ─────────────────────────────────────────────────
class AvecNotebooks(AvecGoogle):
    def setUp(self):
        super().setUp()
        self.connecter()
        for nom, valeur in (("APRES_COUPURE", 0.01), ("INTERVALLE", 0.01), ("ATTENTE_PRETS", 2)):
            self.regler(nom, valeur)
        self.compte = "compte-a"
        self.liste = [un_cours(element(1, "Poly"), element(2, "TD1", cat="TD"))]
        self.contenus, self.lectures = {}, []
        self.n = self.neuf()
        self.addCleanup(self._aucun_doublon)

    def regler(self, nom, valeur):
        p = mock.patch.object(nk, nom, valeur)
        p.start()
        self.addCleanup(p.stop)

    def lire(self, url):
        self.lectures.append(url)
        contenu = self.contenus.get(url.rsplit("/", 1)[1], f"contenu de {url}".encode())
        if isinstance(contenu, BaseException):
            raise contenu
        if callable(contenu):
            contenu = contenu()
        yield contenu

    def neuf(self):
        n = nk.Notebooks(self.g, lambda: self.liste, self.lire, lambda: self.compte)
        self.addCleanup(lambda: (n.couper("session"), n.attendre(10)))
        return n

    def _aucun_doublon(self):
        for carnet, sources in self.faux.carnets.items():
            titres = collections.Counter(s.get("displayName", "").casefold() for s in sources)
            contenus = collections.Counter(s["_empreinte"] for s in sources if s.get("_empreinte") and s["state"] != "FAILED")
            self.assertEqual([t for t, c in titres.items() if c > 1], [], f"titres en double dans {carnet}")
            self.assertEqual([e for e, c in contenus.items() if c > 1], [], f"contenu envoyé deux fois dans {carnet}")

    def envoyer(self, *cles, n=None):
        n = n or self.n
        n.envoyer(105, list(cles or ("1", "2")))
        self.assertTrue(n.attendre(15), "l'envoi ne finit pas")
        return n.envoi()

    def suivi(self):
        return load_secret("notebooks.json")

    def fiche(self):
        return self.suivi()["comptes"][self.compte]["105"]

    def etats(self, verifier=False):
        return {d["cle"]: d["etat"] for d in self.n.etat_cours(105, verifier)["documents"]}

    def envois(self):
        return len(self.faux.vers("/upload/"))

    def retenir_un_envoi(self, *cles):
        """Lance un envoi et s'arrête quand le premier document est chez Google, réponse pas encore partie."""
        arrivee, libere = self.faux.retenir("/upload/")
        self.n.envoyer(105, list(cles or ("1", "2")))
        self.assertTrue(arrivee.wait(10))
        return libere

    def jusqu_a(self, condition):
        fin = time.monotonic() + 10
        while not condition():
            self.assertLess(time.monotonic(), fin, "condition jamais remplie")
            time.sleep(0.005)


class EnvoiTest(AvecNotebooks):
    def test_premier_envoi(self):
        etat = self.envoyer()
        self.assertEqual((etat["cours"], etat["etat"], etat["total"], etat["faits"]), (105, "fini", 2, 2))
        self.assertIn("2 documents envoyés", etat["message"])
        self.assertEqual({k: v["etat"] for k, v in etat["documents"].items()}, {"1": "envoye", "2": "envoye"})
        creation = json.loads(self.faux.vers("/v1/notebooks", "POST")[0]["corps"])
        self.assertEqual(creation, {"displayName": "R3.08 Probabilités (Amphi Buddy)"})
        self.assertEqual(self.faux.noms(), ["Poly.pdf", "TD1.pdf"])
        self.assertEqual(self.suivi(), {"version": 1, "comptes": {"compte-a": {"105": fiche({
            "1": suivie("Poly.pdf", 1), "2": suivie("TD1.pdf", 2)})}}})

    def test_deja_envoye_ou_en_traitement_on_passe(self):
        self.envoyer()
        self.faux.requetes.clear()
        etat = self.envoyer()
        self.assertEqual((etat["etat"], etat["faits"], self.envois()), ("fini", 2, 0))
        self.assertEqual(self.faux.vers("/v1/notebooks", "POST"), [])

    def test_seuls_les_documents_choisis_partent(self):
        self.liste = [un_cours(element(1, "Poly"), element(2, "TD1"), element(3, "Secret non coché"))]
        self.envoyer("1")
        self.assertEqual(self.faux.noms(), ["Poly.pdf"])
        self.assertEqual(len(self.lectures), 1)
        for r in self.faux.requetes:
            self.assertNotIn("Secret".encode(), r["corps"])

    def test_titres_nettoyes_et_numerotes(self):
        self.liste = [un_cours(element(1, "a", fichiers=[fichier("Cours: 1?.pdf")]),
                               element(2, "b", fichiers=[fichier("poly.pdf", chemin="/x/")]),
                               element(3, "c", fichiers=[fichier("POLY.pdf", chemin="/y/")]))]
        self.faux.deposer("nb-9", "Poly.pdf")
        common.save_secret("notebooks.json", {"version": 1, "comptes": {"compte-a": {"105": fiche(notebook="notebooks/nb-9")}}})
        self.envoyer("1", "2", "3")
        self.assertEqual(self.faux.noms("nb-9"), ["Poly.pdf", "Cours_ 1_.pdf", "poly (2).pdf", "POLY (3).pdf"])

    def test_une_nouvelle_version_est_datee_et_l_ancienne_listee(self):
        self.envoyer("1")
        self.liste = [un_cours(element(1, "Poly", modifie=LE_23 + 86400))]
        self.contenus = {"Poly.pdf": b"version 2"}
        self.assertEqual(self.etats()["1"], "modifie")
        self.envoyer("1")
        self.assertEqual(self.faux.noms(), ["Poly.pdf", "Poly (version du 24-12-2026).pdf"])
        self.assertEqual(self.fiche()["anciens"], [{"titre": "Poly.pdf", "source": "notebooks/nb-1/sources/s1"}])
        r = self.n.etat_cours(105)
        self.assertEqual((r["anciens"], r["occupees"], r["compte"]), (["Poly.pdf"], 2, {"envoyes": 1, "nouveaux": 0, "modifies": 0}))

    def test_l_attente_est_ecrite_avant_l_envoi(self):
        libere = self.retenir_un_envoi("1")
        self.assertEqual(self.fiche()["attente"], {"1": {"titre": "Poly.pdf", "modifie": LE_23, "taille": 1000}})
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.assertEqual(self.fiche()["attente"], {})

    def test_si_l_attente_ne_s_ecrit_pas_rien_ne_part(self):
        vrai = nk.ecrire_suivi

        def plein(suivi):
            if suivi["comptes"]["compte-a"]["105"]["attente"]:
                raise OSError("disque plein")
            vrai(suivi)
        n = nk.Notebooks(self.g, lambda: self.liste, self.lire, lambda: self.compte, ecrire=plein)
        with self.assertLogs("amphi_buddy", "ERROR"):
            etat = self.envoyer(n=n)
        self.assertEqual((etat["etat"], self.envois()), ("panne", 0))

    def test_reglage_auto_change_pendant_un_envoi(self):
        libere = self.retenir_un_envoi("1")
        self.n.auto(105, True)
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.assertIs(self.fiche()["auto"], True)

    def test_un_document_qui_manque_ne_bloque_pas_les_autres(self):
        for cas, raison in ((DocumentManquant("introuvable sur Moodle"), "introuvable"), (b"", "vide")):
            with self.subTest(raison=raison):
                self.compte = f"compte-{raison}"
                self.contenus = {"Poly.pdf": cas}
                etat = self.envoyer()
                self.assertEqual((etat["etat"], etat["faits"]), ("fini", 2))
                self.assertEqual(etat["documents"]["1"]["etat"], "echec")
                self.assertIn(raison, etat["documents"]["1"]["raison"])
                self.assertEqual(etat["documents"]["2"]["etat"], "envoye")
                self.assertIn("1 en échec", etat["message"])

    def test_200_mo_au_plus_pendant_le_telechargement(self):
        self.regler("TAILLE_MAX", 2000)
        self.contenus = {"Poly.pdf": b"a" * 2001}
        etat = self.envoyer("1")
        self.assertEqual((etat["documents"]["1"]["etat"], self.envois()), ("echec", 0))

    def test_echec_de_traitement_puis_nouvel_essai_a_la_main(self):
        self.faux.echecs.add("Poly.pdf")
        etat = self.envoyer("1")
        self.assertEqual(etat["documents"]["1"]["etat"], "echec")
        self.assertEqual(self.etats()["1"], "echec")
        self.assertNotIn("1", [d["cle"] for d in self.n.etat_cours(105)["documents"] if d["coche"]])
        self.envoyer("1")
        self.assertEqual(self.faux.noms(), ["Poly.pdf", "Poly (2).pdf"])
        self.assertEqual([a["titre"] for a in self.fiche()["anciens"]], ["Poly.pdf"])

    def test_google_prepare_encore_apres_le_delai(self):
        self.faux.tours = 10 ** 6
        self.regler("ATTENTE_PRETS", 0.05)
        etat = self.envoyer()
        self.assertEqual(etat["etat"], "fini")
        self.assertIn("prépare encore 2 documents", etat["message"])
        self.assertEqual(self.etats(), {"1": "traitement", "2": "traitement"})

    def test_un_seul_envoi_a_la_fois(self):
        libere = self.retenir_un_envoi("1")
        for appel in (lambda: self.n.envoyer(105, ["2"]), lambda: self.n.oublier(105)):
            with self.assertRaises(SourceError) as ctx:
                appel()
            self.assertEqual(ctx.exception.status, 409)
        libere.set()
        self.assertTrue(self.n.attendre(10))

    def test_demandes_refusees(self):
        self.liste = [un_cours(element(1, "Poly"), element(2, "z", fichiers=[fichier("z.zip")]))]
        for cles in (["9"], ["2"], ["1", "9"], [], "1", [1], None):
            with self.subTest(cles=cles):
                with self.assertRaises(SourceError) as ctx:
                    self.n.envoyer(105, cles)
                self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(SourceError) as ctx:
            self.n.etat_cours(999)
        self.assertEqual(ctx.exception.status, 404)
        self.g.deconnecter()
        with self.assertRaises(nb.NonConnecte):
            self.n.envoyer(105, ["1"])
        self.assertEqual(self.faux.vers("/v1/"), [])

    def test_la_meme_cle_deux_fois_compte_une_fois(self):
        self.assertEqual(self.envoyer("1", "1")["total"], 1)


class LimitesTest(AvecNotebooks):
    def test_google_demande_d_attendre(self):
        for _ in range(3):
            self.faux.imposer("/upload/", 429, erreur(429, retry="0.01s"))
        etat = self.envoyer("1")
        self.assertEqual((etat["etat"], etat["documents"]["1"]["etat"], self.envois()), ("fini", "envoye", 4))

    def test_trois_attentes_au_plus(self):
        for _ in range(4):
            self.faux.imposer("/upload/", 429, erreur(429, retry="0.01s"))
        etat = self.envoyer()
        self.assertEqual((etat["etat"], self.envois(), self.fiche()["attente"]), ("limite", 4, {}))
        self.assertIn("Réessaie", etat["message"])

    def test_soixante_secondes_au_plus(self):
        self.regler("ATTENTE_MAX", 0.02)
        self.faux.imposer("/upload/", 429, erreur(429, retry="3600s"))
        self.assertEqual(self.envoyer("1")["etat"], "fini")

    def test_plein(self):
        self.faux.imposer("/upload/", 429, erreur(429))
        etat = self.envoyer()
        self.assertEqual((etat["etat"], self.envois(), self.fiche()["attente"]), ("plein", 1, {}))
        self.assertIn("plein", etat["message"])

    def test_sans_delai_hors_envoi_le_notebook_n_est_pas_dit_plein(self):
        self.faux.imposer("/v1/notebooks", 429, erreur(429))
        etat = self.envoyer()
        self.assertEqual((etat["etat"], self.envois()), ("limite", 0))
        self.assertIn("créer un notebook", etat["message"])
        self.faux.imposer("/v1/notebooks/nb-1/sources", 429, erreur(429))
        etat = self.envoyer()
        self.assertEqual((etat["etat"], self.envois()), ("limite", 0))
        self.assertNotIn("plein", etat["message"])

    def test_limite_aussi_a_la_creation_et_a_la_lecture(self):
        self.faux.imposer("/v1/notebooks", 429, erreur(429, retry="0.01s"))
        self.faux.imposer("/v1/notebooks/nb-1/sources", 429, erreur(429, retry="0.01s"))
        self.assertEqual(self.envoyer("1")["etat"], "fini")


class CoupureTest(AvecNotebooks):
    def test_coupure_avant_reception(self):
        self.faux.imposer("/upload/", "coupure")
        etat = self.envoyer("1")
        self.assertEqual((etat["etat"], etat["documents"]["1"]["etat"]), ("fini", "echec"))
        self.envoyer("1")
        self.assertEqual(self.faux.noms(), ["Poly.pdf"])
        self.assertEqual(self.fiche()["attente"], {})

    def test_coupure_apres_reception_le_document_est_retrouve(self):
        self.faux.imposer("/upload/", "recu_puis_coupe")
        etat = self.envoyer()
        self.assertEqual({k: v["etat"] for k, v in etat["documents"].items()}, {"1": "envoye", "2": "envoye"})
        self.assertEqual(self.envois(), 2)

    def test_coupure_et_document_visible_en_retard(self):
        self.faux.retard = 1
        self.faux.imposer("/upload/", "recu_puis_coupe")
        self.assertEqual(self.envoyer("1")["documents"]["1"]["etat"], "echec")
        self.assertEqual(list(self.fiche()["attente"]), ["1"])
        self.faux.requetes.clear()
        self.assertEqual(self.envoyer("1")["documents"]["1"]["etat"], "envoye")
        self.assertEqual(self.envois(), 0)

    def test_retrouve_pendant_la_preparation_il_compte_parmi_les_envoyes(self):
        self.faux.retard, self.faux.tours = 1, 2
        self.contenus = {"TD1.pdf": lambda: setattr(self.faux, "retard", 0) or b"td1"}
        self.faux.imposer("/upload/", "recu_puis_coupe")
        etat = self.envoyer()
        self.assertEqual({k: v["etat"] for k, v in etat["documents"].items()}, {"1": "envoye", "2": "envoye"})
        self.assertEqual(etat["message"], "2 documents envoyés.")

    def test_une_verification_apres_coupure_garde_l_attente(self):
        self.faux.retard = 2                                    # pas encore visible à la vérification
        self.faux.imposer("/upload/", "recu_puis_coupe")
        self.assertEqual(self.envoyer("1")["documents"]["1"]["etat"], "echec")
        self.n.etat_cours(105, verifier=True)
        self.assertEqual(list(self.fiche()["attente"]), ["1"])
        self.faux.requetes.clear()
        self.assertEqual(self.envoyer("1")["documents"]["1"]["etat"], "envoye")
        self.assertEqual(self.envois(), 0)

    def test_coupure_puis_lecture_impossible(self):
        self.faux.imposer("/upload/", "recu_puis_coupe")
        libere = self.retenir_un_envoi("1")
        self.faux.imposer("/v1/notebooks/nb-1/sources", 503)
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.assertEqual(list(self.fiche()["attente"]), ["1"])
        self.faux.requetes.clear()
        self.assertEqual(self.envoyer("1")["documents"]["1"]["etat"], "envoye")
        self.assertEqual(self.envois(), 0)

    def arret_en_plein_envoi(self):
        """L'appli se ferme pendant l'envoi : le suivi reste tel qu'il était sur le disque."""
        libere = self.retenir_un_envoi("1")
        sur_le_disque = self.suivi()
        self.n.couper("session")
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.assertEqual(self.suivi(), sur_le_disque)
        self.faux.requetes.clear()
        return self.neuf()

    def test_fermeture_apres_reception_puis_relance(self):
        self.envoyer("1", n=self.arret_en_plein_envoi())
        self.assertEqual((self.envois(), self.faux.noms()), (0, ["Poly.pdf"]))

    def test_fermeture_verification_puis_relance(self):
        self.faux.retard = 1
        n = self.arret_en_plein_envoi()
        n.etat_cours(105, verifier=True)
        self.assertEqual(list(self.fiche()["attente"]), ["1"])
        self.assertEqual(self.envoyer("1", n=n)["documents"]["1"]["etat"], "envoye")
        self.assertEqual((self.envois(), self.faux.noms()), (0, ["Poly.pdf"]))

    def test_fermeture_avant_reception_puis_relance(self):
        self.faux.imposer("/upload/", "coupure")
        self.envoyer("1", n=self.arret_en_plein_envoi())
        self.assertEqual((self.envois(), self.faux.noms()), (1, ["Poly.pdf"]))

    def test_trois_pannes_de_suite(self):
        self.liste = [un_cours(*[element(i, f"d{i}") for i in range(1, 6)])]
        for _ in range(3):
            self.faux.imposer("/upload/", 503)
        etat = self.envoyer("1", "2", "3", "4", "5")
        self.assertEqual((etat["etat"], etat["faits"], self.envois()), ("panne", 3, 3))
        self.assertIn("indisponible", etat["message"])

    def test_moodle_en_panne_aussi(self):
        self.liste = [un_cours(*[element(i, f"d{i}") for i in range(1, 6)])]
        self.contenus = {f"d{i}.pdf": ServiceIndisponible("Moodle", "erreur 503") for i in range(1, 6)}
        etat = self.envoyer("1", "2", "3", "4", "5")
        self.assertEqual((etat["etat"], len(self.lectures)), ("panne", 3))
        self.assertIn("Moodle", etat["message"])


class ArretTest(AvecNotebooks):
    def lecture_retenue(self):
        arrivee, libere = threading.Event(), threading.Event()

        def contenu():
            arrivee.set()
            libere.wait(10)
            return b"poly"
        self.contenus = {"Poly.pdf": contenu}
        self.n.envoyer(105, ["1", "2"])
        self.assertTrue(arrivee.wait(10))
        return libere

    def test_annulation_pendant_le_telechargement(self):
        libere = self.lecture_retenue()
        self.n.annuler()
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.assertEqual((self.n.envoi()["etat"], self.envois(), self.fiche()["attente"]), ("annule", 0, {}))

    def test_annulation_pendant_une_attente(self):
        self.faux.imposer("/upload/", 429, erreur(429, retry="30s"))
        self.n.envoyer(105, ["1", "2"])
        self.jusqu_a(lambda: self.envois() == 1)
        self.n.annuler()
        self.assertTrue(self.n.attendre(5))
        self.assertEqual((self.n.envoi()["etat"], self.fiche()["attente"]), ("annule", {}))

    def test_annulation_pendant_la_preparation(self):
        self.faux.tours = 10 ** 6
        self.regler("ATTENTE_PRETS", 60)
        self.n.envoyer(105, ["1"])
        self.jusqu_a(lambda: (self.n.envoi()["documents"]["1"]["etat"]) == "traitement")
        self.n.annuler()
        self.assertTrue(self.n.attendre(5))
        self.assertEqual(self.n.envoi()["etat"], "annule")

    def test_annuler_sans_envoi(self):
        self.n.annuler()
        self.assertIsNone(self.n.envoi())

    def test_tout_effacer_pendant_un_envoi(self):
        libere = self.retenir_un_envoi()
        self.n.couper("session")
        common.delete_secret("notebooks.json")
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.assertIsNone(self.suivi(), "le fil n'a rien réécrit")
        self.assertIsNone(self.n.envoi())

    def test_google_deconnecte_pendant_un_envoi(self):
        libere = self.retenir_un_envoi()
        self.n.couper("deconnecte")
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.assertEqual((self.n.envoi()["etat"], self.envois()), ("deconnecte", 1))
        self.assertEqual(list(self.fiche()["attente"]), ["1"])

    def test_acces_retire_chez_google(self):
        self.faux.acces.clear()
        self.faux.renouvellements.clear()
        etat = self.envoyer()
        self.assertEqual(etat["etat"], "deconnecte")
        self.assertEqual(etat["message"], "Ta connexion à Google a expiré.")

    def test_session_moodle_expiree(self):
        self.contenus = {"Poly.pdf": SourceError("SESSION_EXPIRED")}
        etat = self.envoyer()
        self.assertEqual((etat["etat"], self.envois()), ("session", 0))
        self.assertNotIn("SESSION_EXPIRED", etat["message"])

    def test_erreurs_de_compte_ou_de_projet(self):
        for reponse, attendu in (((403, erreur(403, "SERVICE_DISABLED")), "Active l'API"),
                                 ((404, erreur(404)), "Ouvre une fois Gemini Notebook")):
            with self.subTest(attendu=attendu):
                self.faux.imposer("/v1/notebooks", *reponse)
                etat = self.envoyer()
                self.assertEqual((etat["etat"], self.envois()), ("panne", 0))
                self.assertIn(attendu, etat["message"])

    def test_erreur_inattendue(self):
        self.contenus = {"Poly.pdf": b"x"}
        with mock.patch.object(revisions, "nom_sur", side_effect=RuntimeError("bogue")), \
                self.assertLogs("amphi_buddy", "ERROR"):
            etat = self.envoyer()
        self.assertEqual(etat["etat"], "panne")
        self.assertNotIn("bogue", etat["message"])

    def test_notebook_supprime_puis_oublie(self):
        self.envoyer("1")
        del self.faux.carnets["nb-1"]
        self.assertEqual(self.envoyer("2")["etat"], "introuvable")
        r = self.n.etat_cours(105, verifier=True)
        self.assertEqual(r["panne"]["code"], "introuvable")
        self.assertEqual({d["cle"]: d["etat"] for d in r["documents"]}["1"], "envoye", "rien n'est marqué retiré")
        self.n.auto(105, True)
        self.n.oublier(105)
        self.assertEqual(self.fiche(), {**fiche(notebook=""), "auto": True})
        self.assertEqual(self.envoyer()["etat"], "fini")
        self.assertEqual(self.faux.noms("nb-2"), ["Poly.pdf", "TD1.pdf"])


class AutoTest(AvecNotebooks):
    """L'envoi automatique : seulement les nouveaux documents, jamais à l'aveugle, jamais en boucle."""

    def preparer(self, *cles, actif=True):
        """Un notebook avec `cles`, relu depuis le lancement, l'envoi automatique réglé."""
        self.envoyer(*(cles or ("1",)))
        self.n.etat_cours(105, verifier=True)
        self.n.auto(105, actif)

    def auto(self):
        r = self.n.envoyer_auto(105)
        if r is None:
            return None
        self.assertTrue(self.n.attendre(15), "l'envoi ne finit pas")
        return sorted(r["documents"])

    def test_seulement_les_nouveaux(self):
        self.liste = [un_cours(element(1, "Poly"), element(2, "TD1", cat="TD"), element(3, "TP1", cat="TP"))]
        self.preparer("1", "2")
        self.liste = [un_cours(element(1, "Poly", modifie=LE_23 + 60), element(2, "TD1", cat="TD"), element(3, "TP1", cat="TP"),
                               element(4, "CM2"), element(5, "z", fichiers=[fichier("z.zip")]))]
        del self.faux.carnets["nb-1"][1]                       # TD1 retiré chez Google
        self.n.etat_cours(105, verifier=True)
        self.assertEqual(self.auto(), ["3", "4"])
        self.assertEqual(self.etats(), {"1": "modifie", "2": "retire", "3": "envoye", "4": "envoye", "5": "refuse"})
        self.assertIsNone(self.auto(), "plus rien de nouveau")

    def test_rien_sans_reglage_ni_notebook_ni_relecture(self):
        self.n.auto(105, True)
        self.assertIsNone(self.auto(), "pas de notebook")
        self.preparer(actif=False)
        self.assertIsNone(self.auto(), "réglage coupé")
        self.n.auto(105, True)
        self.assertIsNone(self.neuf().envoyer_auto(105), "rien n'est vérifié depuis le lancement")
        self.g.deconnecter()
        self.assertIsNone(self.auto(), "Google déconnecté")

    def test_notebook_disparu_rien_ne_part(self):
        self.preparer()
        del self.faux.carnets["nb-1"]
        self.assertEqual(self.n.etat_cours(105, verifier=True)["panne"]["code"], "introuvable")
        self.assertIsNone(self.auto())

    def test_cinquante_au_maximum(self):
        self.liste = [un_cours(*[element(i, f"d{i}", cat="Examen" if i == 1 else "CM", modifie=LE_23 + i) for i in range(60)])]
        self.preparer("0")
        for i in range(47):
            self.faux.deposer("nb-1", f"à la main {i}.pdf")
        self.n.etat_cours(105, verifier=True)                  # 48 dans le notebook : il reste 2 places
        self.assertEqual(self.auto(), ["1", "59"])             # l'annale, puis le plus récent
        self.assertIsNone(self.auto(), "plein")

    def test_juste_apres_la_creation_du_notebook(self):
        self.envoyer("1")                       # crée le notebook ; la fenêtre n'a rien relu depuis
        self.n.auto(105, True)
        self.assertEqual(self.auto(), ["2"])

    def test_la_creation_compte_les_documents_deja_la(self):
        """L'envoi relit le notebook : les documents hors suivi qu'il y voit comptent dans les places."""
        self.envoyer("1")
        self.n.oublier(105)
        self.n._client.sources = mock.Mock(wraps=self.n._client.sources)
        vrai = self.n._client.creer
        def creer(titre):
            carnet = vrai(titre)
            self.faux.carnets[carnet.split("/")[1]].append(source(99, "Ajouté à la main"))
            return carnet
        with mock.patch.object(self.n._client, "creer", creer):
            self.envoyer("1")
        self.assertEqual(self.n.etat_cours(105)["occupees"], 2)

    def test_pas_de_boucle_apres_un_echec(self):
        self.preparer()
        self.contenus = {"TD1.pdf": DocumentManquant("introuvable sur Moodle")}
        self.assertEqual(self.auto(), ["2"])
        self.assertIsNone(self.auto())
        self.liste = [un_cours(element(1, "Poly"), element(2, "TD1", cat="TD"), element(3, "TP1", cat="TP"))]
        self.assertIsNone(self.auto(), "une seule tentative jusqu'au prochain lancement")
        self.n = self.neuf()                                   # appli relancée
        self.n.etat_cours(105, verifier=True)
        self.assertEqual(self.auto(), ["2", "3"])

    def test_pas_de_reprise_apres_un_envoi_arrete(self):
        self.preparer()
        arrivee, libere = self.faux.retenir("/upload/")
        self.assertIsNotNone(self.n.envoyer_auto(105))
        self.assertTrue(arrivee.wait(10))
        self.assertIsNone(self.n.envoyer_auto(105), "un envoi à la fois")
        self.n.annuler()
        libere.set()
        self.assertTrue(self.n.attendre(15))
        self.assertIsNone(self.auto())


class SuiviTest(AvecNotebooks):
    def test_cours_sans_notebook_sans_appel_a_google(self):
        r = self.n.etat_cours(105)
        self.assertEqual((r["connecte"], r["titre"], r["lien"], r["auto"], r["panne"], r["envoi"], r["occupees"]),
                         (True, "R3.08 Probabilités (Amphi Buddy)", None, False, None, None, 0))
        self.assertEqual(r["documents"][0], {"cle": "1", "titre": "Poly", "nom": "Poly.pdf", "cat": "CM", "taille": 1000,
                                             "etat": "nouveau", "raison": "", "coche": True})
        self.n.etat_cours(105, verifier=True)
        self.assertEqual(self.faux.requetes, [])
        self.assertIsNone(self.suivi(), "consulter n'écrit rien")

    def test_lien_construit_par_le_serveur(self):
        self.envoyer()
        self.faux.requetes.clear()
        self.assertEqual(self.n.etat_cours(105)["lien"], "https://notebook.google.com/notebook/nb-1")
        self.assertEqual(self.faux.requetes, [])
        common.save_secret("notebooks.json", {"version": 1, "comptes": {"compte-a": {"105": fiche(notebook="javascript:x")}}})
        self.assertIsNone(self.n.etat_cours(105)["lien"])

    def test_retire_a_la_main_jamais_renvoye_de_soi_meme(self):
        self.envoyer()
        self.faux.carnets["nb-1"].pop(0)
        r = self.n.etat_cours(105, verifier=True)
        d = r["documents"][0]
        self.assertEqual((d["etat"], d["coche"], bool(d["raison"])), ("retire", False, True))
        self.assertEqual(self.etats()["1"], "retire", "enregistré")
        self.faux.requetes.clear()
        self.assertEqual(self.envoyer("2")["etat"], "fini")
        self.assertEqual(self.envois(), 0)
        self.envoyer("1")                                   # coché à la main : on le renvoie
        self.assertEqual(self.faux.noms(), ["TD1.pdf", "Poly (2).pdf"])     # son titre reste pris dans le suivi
        self.assertEqual(self.fiche()["anciens"], [])

    def test_places_prises_par_des_documents_ajoutes_a_la_main(self):
        self.liste = [un_cours(*[element(i, f"d{i}") for i in range(1, 9)])]
        self.envoyer("1")
        for i in range(44):
            self.faux.deposer("nb-1", f"à moi {i}")
        r = self.n.etat_cours(105, verifier=True)
        self.assertEqual((r["occupees"], sum(d["coche"] for d in r["documents"])), (45, 5))
        self.assertEqual(self.n.etat_cours(105)["occupees"], 45, "retenu sans rappeler Google")
        self.assertNotIn("à moi", json.dumps(r, ensure_ascii=False), "leurs noms ne sont pas montrés")

    def test_google_ne_repond_pas(self):
        self.envoyer()
        self.faux.imposer("/v1/", 503)
        r = self.n.etat_cours(105, verifier=True)
        self.assertEqual(r["panne"]["code"], "indisponible")
        self.assertIn("indisponible", r["panne"]["message"])
        self.assertEqual([d["etat"] for d in r["documents"]], ["envoye", "envoye"])

    def test_verifier_pendant_un_envoi_ne_touche_a_rien(self):
        libere = self.retenir_un_envoi("1")
        self.faux.requetes.clear()
        self.n.etat_cours(105, verifier=True)
        self.assertEqual(self.faux.requetes, [])
        self.assertEqual(list(self.fiche()["attente"]), ["1"])
        libere.set()
        self.assertTrue(self.n.attendre(10))

    def test_une_liste_demandee_avant_un_envoi_est_ignoree(self):
        self.envoyer("1")
        arrivee, libere, demander = threading.Event(), threading.Event(), self.g.sources

        def lente(notebook):
            liste = demander(notebook)                  # sans le document 2, pas encore envoyé
            if threading.current_thread() is fil:
                arrivee.set()
                libere.wait(10)
            return liste
        fil = threading.Thread(target=lambda: self.n.etat_cours(105, verifier=True))
        with mock.patch.object(self.g, "sources", lente):
            fil.start()
            self.assertTrue(arrivee.wait(10))
            self.envoyer("2")
            libere.set()
            fil.join(10)
        self.assertEqual(self.fiche()["documents"]["2"]["etat"], "ACTIVE", "la vieille liste ne marque rien retiré")

    def test_deux_comptes_sur_le_meme_ordinateur(self):
        self.envoyer()
        premier = self.fiche()
        self.compte = "compte-b"
        self.assertEqual(self.etats(), {"1": "nouveau", "2": "nouveau"})
        self.n.envoyer(105, ["1"])
        self.assertTrue(self.n.attendre(10))
        self.assertEqual((self.fiche()["notebook"], self.faux.noms("nb-2")), ("notebooks/nb-2", ["Poly.pdf"]))
        self.assertEqual(self.suivi()["comptes"]["compte-a"]["105"], premier)

    def test_suivi_illisible_jamais_ecrase(self):
        os.makedirs(common.CACHE_DIR, exist_ok=True)
        chemin = os.path.join(common.CACHE_DIR, "notebooks.json")
        for contenu in ("{coupé", "[]", '{"comptes": 3}'):
            with self.subTest(contenu=contenu):
                with open(chemin, "w", encoding="utf-8") as f:
                    f.write(contenu)
                for appel in (lambda: self.n.etat_cours(105), lambda: self.n.auto(105, True),
                              lambda: self.n.envoyer(105, ["1"])):
                    with self.assertRaisesRegex(SourceError, "notebooks.json"):
                        appel()
                with open(chemin, encoding="utf-8") as f:
                    self.assertEqual(f.read(), contenu)
        self.assertEqual(self.faux.vers("/upload/"), [])

    def test_auto(self):
        self.n.auto(105, True)
        self.assertIs(self.n.etat_cours(105)["auto"], True)
        for mauvais in ("oui", 1, None):
            with self.assertRaises(SourceError):
                self.n.auto(105, mauvais)


# ── 4. Routes ────────────────────────────────────────────────
class RoutesTest(AvecNotebooks):
    def setUp(self):
        super().setUp()
        self.d = load_dashboard()
        self.srv = self.d.Serveur(("127.0.0.1", 0), self.d.Handler)
        self.port = self.srv.server_address[1]
        fil = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()
        self.addCleanup(lambda: (self.srv.shutdown(), fil.join(5), self.srv.server_close()))
        for nom, valeur in (("DEMO", False), ("google", self.g), ("notebooks", self.n), ("PORT_ACTUEL", [self.port])):
            p = mock.patch.object(self.d, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(self.d.SESSION, {"ok": True, "login": "eleve"})
        p.start()
        self.addCleanup(p.stop)

    def requete(self, methode, chemin, corps=None, origine=True):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        entetes = {"Content-Type": "application/json"}
        if origine and methode == "POST":
            entetes["Origin"] = f"http://localhost:{self.port}"
        c.request(methode, chemin, body=json.dumps(corps or {}).encode() if methode == "POST" else None, headers=entetes)
        r = c.getresponse()
        texte = r.read().decode("utf-8", "replace")
        c.close()
        return r.status, json.loads(texte) if texte.startswith("{") else texte

    POSTS = ("/api/notebook/envoyer", "/api/notebook/annuler", "/api/notebook/oublier", "/api/notebook/auto")

    def test_parcours(self):
        statut, r = self.requete("GET", "/api/notebook/cours?id=105")
        self.assertEqual((statut, r["connecte"], len(r["documents"])), (200, True, 2))
        self.assertEqual(self.requete("GET", "/api/notebook/envoi"), (200, {"envoi": None}))
        statut, r = self.requete("POST", "/api/notebook/envoyer", {"cours": 105, "cles": ["1", "2"]})
        self.assertEqual((statut, r["envoi"]["total"]), (200, 2))
        self.assertTrue(self.n.attendre(10))
        self.assertEqual(self.requete("GET", "/api/notebook/envoi")[1]["envoi"]["etat"], "fini")
        statut, r = self.requete("GET", "/api/notebook/cours?id=105&verifier=1")
        self.assertEqual((r["compte"]["envoyes"], r["lien"]), (2, "https://notebook.google.com/notebook/nb-1"))
        self.assertEqual(self.requete("POST", "/api/notebook/envoyer", {"cours": 105, "auto": True}), (200, {"envoi": None}))
        self.assertEqual(self.requete("POST", "/api/notebook/auto", {"cours": 105, "actif": True}), (200, {"ok": True}))
        self.assertEqual(self.requete("POST", "/api/notebook/annuler"), (200, {"ok": True}))
        self.assertEqual(self.requete("POST", "/api/notebook/oublier", {"cours": 105}), (200, {"ok": True}))
        self.assertIsNone(self.requete("GET", "/api/notebook/cours?id=105")[1]["lien"])

    def test_statuts_d_erreur(self):
        self.assertEqual(self.requete("GET", "/api/notebook/cours?id=999")[0], 404)
        self.assertEqual(self.requete("POST", "/api/notebook/envoyer", {"cours": 105, "cles": ["9"]})[0], 400)
        libere = self.retenir_un_envoi("1")
        self.assertEqual(self.requete("POST", "/api/notebook/envoyer", {"cours": 105, "cles": ["2"]})[0], 409)
        libere.set()
        self.assertTrue(self.n.attendre(10))
        self.g.deconnecter()
        statut, r = self.requete("POST", "/api/notebook/envoyer", {"cours": 105, "cles": ["2"]})
        self.assertEqual((statut, r["code"]), (401, "notebook_not_connected"))

    def test_session_et_origine_obligatoires(self):
        for chemin in self.POSTS:
            self.assertEqual(self.requete("POST", chemin, origine=False)[0], 403, chemin)
        self.d.SESSION["ok"] = False
        for methode, chemin in [("POST", c) for c in self.POSTS] + [("GET", "/api/notebook/envoi"),
                                                                    ("GET", "/api/notebook/cours?id=105")]:
            self.assertEqual(self.requete(methode, chemin)[0], 401, chemin)

    def test_rien_sans_identifiants_ni_en_demo_simple(self):
        def tout_refuse():
            for methode, chemin in [("POST", c) for c in self.POSTS] + [("GET", "/api/notebook/envoi"),
                                                                        ("GET", "/api/notebook/cours?id=105")]:
                self.assertEqual(self.requete(methode, chemin, {"cours": 105, "cles": ["1"]})[0], 404, chemin)
        with mock.patch.object(self.d, "DEMO", True):
            tout_refuse()
        common.delete_secret("google_client.json")
        tout_refuse()
        self.assertEqual(self.faux.requetes, [])

    def test_la_deconnexion_arrete_l_envoi(self):
        with mock.patch.object(self.n, "couper", wraps=self.n.couper) as couper:
            self.requete("POST", "/api/notebook/deconnexion")
            couper.assert_called_once_with("deconnecte")
            couper.reset_mock()
            self.d.api_logout()
            couper.assert_called_once_with("session")

    def test_le_suivi_survit_a_la_deconnexion_mais_pas_a_tout_effacer(self):
        self.envoyer()
        self.d.api_logout()
        self.assertIsNotNone(self.suivi())
        self.d._effacer_donnees(common.CACHE_DIR)
        self.assertIsNone(self.suivi())

    def test_l_empreinte_du_compte_n_est_pas_l_identifiant(self):
        self.d.SESSION["login"] = "prenom.nom"
        compte = self.d._compte()
        self.assertNotIn("prenom", compte)
        self.assertEqual(compte, self.d._reperes()["compte"])


class DemoNeToucheARienTest(AvecGoogle):
    """En démo, le dossier de données est le vrai : une déconnexion ne doit rien y effacer."""

    def test_la_deconnexion_en_demo_garde_les_vrais_jetons(self):
        self.connecter()
        d = load_dashboard()
        self.assertTrue(d.DEMO)
        common.save_secret("outlook_token.json", {"refresh_token": "faux"})
        d.api_logout()
        self.assertIsNotNone(load_secret("google_token.json"))
        self.assertIsNotNone(load_secret("outlook_token.json"))


# ── 5. Démo ──────────────────────────────────────────────────
class Demo(unittest.TestCase):
    OPTIONS = ("--demo", "--notebook")

    @classmethod
    def setUpClass(cls):
        cls.donnees = tempfile.mkdtemp(prefix="amphi-nb-demo-")
        fichier_client(os.path.join(cls.donnees, "client.json"))
        cls.prives = {"google_client.json": '{"client_id": "vrai", "client_secret": "vrai"}',
                      "google_token.json": '{"access_token": "vrai", "refresh_token": "vrai", "expires_at": 0}'}
        for nom, texte in cls.prives.items():
            with open(os.path.join(cls.donnees, nom), "w", encoding="utf-8") as f:
                f.write(texte)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            cls.port = s.getsockname()[1]
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as erreurs:
            cls.proc = subprocess.Popen([sys.executable, "dashboard.py", *cls.OPTIONS, "--no-browser", "--port", str(cls.port)],
                                        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=erreurs,
                                        env={**os.environ, "AMPHI_BUDDY_DATA": cls.donnees, "PYTHONIOENCODING": "utf-8"})
            attendre_serveur(cls.proc, cls.port, erreurs)

    @classmethod
    def tearDownClass(cls):
        cls.proc.kill()
        cls.proc.wait()

    requete = RoutesTest.requete

    def cours(self, court):
        ident = next(c["id"] for c in self.requete("GET", "/api/resources")[1]["courses"] if c["short"] == court)
        statut, r = self.requete("GET", f"/api/notebook/cours?id={ident}")
        self.assertEqual(statut, 200, r)
        return ident, r


class DemoNotebookTest(Demo):
    def test_parcours(self):
        self.assertEqual(self.requete("GET", "/api/me")[1]["notebook"], {"connecte": True, "commun": False})
        _, r = self.cours("R3.08")
        self.assertEqual(r["compte"], {"envoyes": 3, "nouveaux": 1, "modifies": 1})
        self.assertEqual((r["lien"], r["occupees"]), ("about:blank", 4))
        ident, r = self.cours("R3.06")
        self.assertEqual((r["lien"], r["compte"]["envoyes"]), (None, 0))
        cles = {d["titre"]: d["cle"] for d in r["documents"]}
        statut, r = self.requete("POST", "/api/notebook/envoyer",
                                 {"cours": ident, "cles": [cles["TD3 – Correction"], cles["CM3 – OSPF"]]})
        self.assertEqual(statut, 200, r)
        fin = time.monotonic() + 30
        while True:
            etat = self.requete("GET", "/api/notebook/envoi")[1]["envoi"]
            if etat["etat"] != "en_cours":
                break
            self.assertLess(time.monotonic(), fin)
            time.sleep(0.2)
        self.assertEqual(etat["etat"], "fini", etat)
        self.assertEqual({cle: d["etat"] for cle, d in etat["documents"].items()},
                         {cles["TD3 – Correction"]: "echec", cles["CM3 – OSPF"]: "envoye"})
        self.assertEqual(self.cours("R3.06")[1]["lien"], "about:blank")

    def test_connexion_et_deconnexion_sans_google(self):
        self.assertEqual(self.requete("POST", "/api/notebook/deconnexion"), (200, {"ok": True, "revoque": True}))
        url = self.requete("POST", "/api/notebook/connexion")[1]["url"]
        self.assertTrue(url.startswith(f"http://localhost:{self.port}/?code=demo&state=nb."), url)
        self.requete("GET", url[len(f"http://localhost:{self.port}"):])
        self.assertEqual(self.requete("GET", "/api/me")[1]["notebook"], {"connecte": True, "commun": False})
        self.assertEqual(self.requete("POST", "/api/logout")[0], 200)
        for nom, texte in self.prives.items():
            with open(os.path.join(self.donnees, nom), encoding="utf-8") as f:
                self.assertEqual(f.read(), texte, f"{nom} ne doit pas bouger")
        self.assertFalse(os.path.exists(os.path.join(self.donnees, "notebooks.json")))


    def test_supprimer_un_notebook_comme_chez_google(self):
        ident, r = self.cours("R3.08")
        self.assertIsNone(r["panne"])
        self.assertEqual(self.requete("GET", "/api/notebook/demo/supprimer")[0], 200)
        r = self.requete("GET", f"/api/notebook/cours?id={ident}&verifier=1")[1]
        self.assertEqual(r["panne"]["code"], "introuvable", r)


class DemoSimpleTest(Demo):
    OPTIONS = ("--demo",)

    def test_rien_de_plus(self):
        self.assertNotIn("notebook", self.requete("GET", "/api/me")[1])
        self.assertEqual(self.requete("GET", "/api/notebook/envoi")[0], 404)
        self.assertEqual(self.requete("POST", "/api/notebook/connexion")[0], 404)
        self.assertEqual(self.requete("GET", "/api/notebook/demo/supprimer")[0], 404)


class OptionTest(unittest.TestCase):
    def test_notebook_sans_demo_refuse(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "dashboard.py", "--notebook", "--no-browser"], cwd=ROOT, capture_output=True,
                               encoding="utf-8", errors="replace", timeout=60,
                               env={**os.environ, "AMPHI_BUDDY_DATA": d, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("--demo", r.stderr)


if __name__ == "__main__":
    unittest.main()
