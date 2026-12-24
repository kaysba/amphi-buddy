"""Gemini Notebook : les documents de cours à proposer, leur suivi (notebooks.json) et l'envoi, un seul à la fois.
La page ne donne que des clés : les noms, les adresses et les titres viennent d'ici. Aucun nom de document n'est journalisé."""
import datetime as dt
import json
import logging
import os
import tempfile
import threading
import time
import unicodedata

from sources import common, revisions
from sources import notebook_api as nb
from sources.common import DocumentManquant, ServiceIndisponible, SourceError

LOG = logging.getLogger("amphi_buddy")

SUIVI_FILE = "notebooks.json"
APRES_COUPURE = 3                       # secondes avant de vérifier si le document est arrivé
INTERVALLE = 3                          # entre deux lectures pendant que Google prépare les documents
ATTENTE_PRETS = 180
ATTENTE_MAX = 60                        # quand Google demande d'attendre
ATTENTES = 3
PANNES_MAX = 3
TAILLE_MAX = 200 * 1048576
PLACES = 50                             # offre gratuite ; au-delà, on ne coche plus d'office
RETIRE = "RETIRE"                       # dans le suivi : absent du notebook, l'étudiant l'a enlevé
SANS_ENVOI = ("assign", "forum", "page", "quiz", "link")
ORDRE = ("Examen", "CM", "TD", "TP", "Autre")
TYPES = {                               # table fixe : mimetypes lirait le registre Windows
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "odt": "application/vnd.oasis.opendocument.text", "rtf": "application/rtf", "epub": "application/epub+zip",
    "txt": "text/plain", "md": "text/markdown", "csv": "text/csv",
}
RAISONS = {"retire": "Tu l'as retiré du notebook.", "echec": "Google n'a pas pu le lire."}
MESSAGES = {
    "annule": "Envoi annulé.",
    "plein": "Ton notebook est plein : retire des documents dans Gemini Notebook, puis recommence.",
    "limite": "Google demande de patienter. Réessaie dans quelques minutes.",
    "introuvable": "Ce notebook n'existe plus. Repars d'un nouveau pour renvoyer tes documents.",
    "deconnecte": "Google n'est plus connecté. Reconnecte-toi dans les Réglages.",
    "session": "Ta session Moodle a expiré. Reconnecte-toi, puis relance l'envoi.",
    "panne": "L'envoi s'est arrêté sur une erreur. Réessaie ; si ça continue, quitte puis relance Amphi Buddy.",
}
CREATION_REFUSEE = ("Google refuse de créer un notebook pour l'instant. Réessaie plus tard ; si tu en as déjà beaucoup, "
                    "tu as peut-être atteint le maximum.")


# ── Documents d'un cours ─────────────────────────────────────
def documents_du_cours(cours):
    """Une ligne par fichier à proposer. La clé vient de l'élément Moodle, jamais de l'adresse : elle change avec le fichier."""
    docs = []
    for section in cours.get("sections") or []:
        for it in section.get("items") or []:
            if it.get("kind") in SANS_ENVOI:
                continue
            fichiers = [f for f in it.get("files") or [] if f.get("fileurl")]
            dossier = it.get("kind") == "folder"
            for f in fichiers if dossier else fichiers[:1]:
                nom = str(f.get("name") or it.get("name") or "document")
                mime = TYPES.get(os.path.splitext(nom)[1][1:].lower(), "")
                taille = f.get("size") or 0
                raison = "Ce type de fichier n'est pas accepté." if not mime else \
                    "Il dépasse 200 Mo." if taille > TAILLE_MAX else ""
                docs.append({"cle": f"{it['id']}:{f.get('path') or '/'}{nom}" if dossier else str(it["id"]),
                             "titre": nom if dossier else it.get("name") or nom, "nom": nom,
                             "cat": it.get("category") if it.get("category") in ORDRE else "Autre", "taille": taille,
                             "modifie": f.get("modified") or it.get("modified") or 0, "mime": mime,
                             "url": f["fileurl"], "raison": raison})
    return docs


def etat_de(doc, fiche):
    if doc["raison"]:
        return "refuse"
    suivi = fiche["documents"].get(doc["cle"])
    if not suivi:
        return "nouveau"
    if suivi["etat"] == RETIRE:         # avant « modifié » : sinon un document enlevé serait recoché
        return "retire"
    if (suivi["modifie"], suivi["taille"]) != (doc["modifie"], doc["taille"]):
        return "modifie"
    return {"ACTIVE": "envoye", "FAILED": "echec"}.get(suivi["etat"], "traitement")


def coches(docs, occupees):
    """Clés cochées d'office : les nouveaux et modifiés, par type puis les plus récents, tant qu'il reste de la place."""
    choix = sorted((d for d in docs if d["etat"] in ("nouveau", "modifie")),
                   key=lambda d: (ORDRE.index(d["cat"]), -d["modifie"]))
    return {d["cle"] for d in choix[:max(0, PLACES - occupees)]}


# ── Suivi ────────────────────────────────────────────────────
def lire_suivi():
    """Fichier absent : suivi vide. Illisible : une erreur, sans l'écraser (tout serait renvoyé en double)."""
    try:
        with open(os.path.join(common.CACHE_DIR, SUIVI_FILE), encoding="utf-8") as f:
            suivi = json.load(f)
    except FileNotFoundError:
        return {"version": 1, "comptes": {}}
    except (OSError, ValueError):
        suivi = None
    if not isinstance(suivi, dict) or not isinstance(suivi.get("comptes"), dict):
        raise SourceError(f"Le fichier {SUIVI_FILE} est illisible. Répare-le ou supprime-le dans le dossier de données.")
    return suivi


def ecrire_suivi(suivi):
    common.save_secret(SUIVI_FILE, suivi)


def _completer(fiche):
    return {"notebook": "", "auto": False, "documents": {}, "attente": {}, "anciens": [], **(fiche or {})}


def _cle_titre(titre):
    """Deux titres qui se confondent à l'écran sont le même."""
    return unicodedata.normalize("NFC", str(titre or "").strip()).casefold()


def _promouvoir(fiche, cle, entree, source):
    """Le document est chez Google. La version qu'il remplace, si elle est encore dans le notebook, passe dans les anciens."""
    ancien = fiche["documents"].get(cle)
    if ancien and ancien["etat"] != RETIRE and ancien["source"] != source["name"]:
        fiche["anciens"].append({"titre": ancien["titre"], "source": ancien["source"]})
    fiche["documents"][cle] = {"titre": entree["titre"], "source": source["name"],
                               "etat": source.get("state") or "PROCESSING",
                               "modifie": entree["modifie"], "taille": entree["taille"]}


def rapprocher(fiche, sources, garder=()):
    """Accorde la fiche avec les documents du notebook. `garder` : envois peut-être reçus, à laisser en attente."""
    presentes = {s.get("name"): s for s in sources if s.get("state") != "DELETING"}
    connues = {d["source"] for d in [*fiche["documents"].values(), *fiche["anciens"]]}
    libres = {}
    for nom, source in presentes.items():
        if nom not in connues:
            libres.setdefault(_cle_titre(source.get("displayName")), []).append(source)
    attente = {}
    for cle, entree in fiche["attente"].items():
        trouvees = libres.get(_cle_titre(entree["titre"]))
        if trouvees:
            _promouvoir(fiche, cle, entree, trouvees.pop(0))
        elif cle in garder:
            attente[cle] = entree
    fiche["attente"] = attente
    for suivi in fiche["documents"].values():
        source = presentes.get(suivi["source"])
        suivi["etat"] = (source.get("state") or suivi["etat"]) if source else RETIRE
    fiche["anciens"] = [a for a in fiche["anciens"] if a["source"] in presentes]


def _titre(doc, etat, pris):
    """Nom du fichier nettoyé, daté pour une nouvelle version, numéroté s'il est déjà pris."""
    base, ext = os.path.splitext(revisions.nom_sur(doc["nom"]))
    if etat == "modifie":
        base += f" (version du {dt.datetime.fromtimestamp(doc['modifie']):%d-%m-%Y})"
    titre, n = base + ext, 2
    while _cle_titre(titre) in pris:
        titre, n = f"{base} ({n}){ext}", n + 1
    return titre


def _s(n):
    return "s" if n > 1 else ""


# ── Envoi ────────────────────────────────────────────────────
class _Fin(Exception):
    """L'envoi s'arrête ; `etat` dit pourquoi."""

    def __init__(self, etat, message=""):
        super().__init__(etat)
        self.etat, self.message = etat, message or MESSAGES[etat]


class _Envoi:
    def __init__(self, ident, titre, compte, docs, cles, generation):
        self.ident, self.titre, self.compte, self.generation = ident, titre, compte, generation
        self.docs, self.cles = docs, cles
        self.documents = {cle: {"etat": "en_attente", "raison": ""} for cle in cles}
        self.etat, self.message, self.visible = "en_cours", "", True
        self.arret, self.cause = threading.Event(), "annule"
        self.envoyes, self.incertains, self.pannes = set(), set(), 0

    def verifier_arret(self):
        if self.arret.is_set():
            raise _Fin(self.cause)

    def attendre(self, secondes):
        if self.arret.wait(secondes):
            raise _Fin(self.cause)


class Notebooks:
    """`client` : notebook_api.Google (ou celui de la démo) ; `cours()`, `lire(url)` et `compte()` viennent de l'appli."""

    def __init__(self, client, cours, lire, compte, charger=lire_suivi, ecrire=ecrire_suivi):
        self._client, self._cours, self._lire, self._compte = client, cours, lire, compte
        self._charger, self._ecrire = charger, ecrire
        self._verrou = threading.RLock()        # suivi et envoi en cours ; jamais tenu pendant un appel réseau
        self._generation = self._lancements = 0
        self._job = self._fil = None
        self._en_plus = {}                      # (compte, cours) -> documents du notebook hors suivi, à la dernière lecture

    # ── Lecture ──────────────────────────────────────────────
    def _trouver(self, ident):
        cours = next((c for c in self._cours() if c["id"] == ident), None)
        if cours is None:
            erreur = SourceError("Cours inconnu : recharge la page.")
            erreur.status = 404
            raise erreur
        if cours.get("error"):
            raise SourceError(cours["error"])
        return cours

    def _fiche(self, compte, ident):
        with self._verrou:
            return _completer(self._charger()["comptes"].get(compte, {}).get(str(ident)))

    def _modifier(self, compte, ident, changer, job=None):
        """Seul chemin d'écriture : relire, changer une fiche, écrire. Un envoi coupé n'écrit plus rien."""
        with self._verrou:
            if job and job.generation != self._generation:
                raise _Fin(job.cause)
            suivi = self._charger()
            fiches = suivi["comptes"].setdefault(compte, {})
            fiche = fiches[str(ident)] = _completer(fiches.get(str(ident)))
            changer(fiche)
            self._ecrire(suivi)
            return fiche

    def _noter(self, job, changer):
        return self._modifier(job.compte, job.ident, changer, job)

    def _occupe(self):
        return self._fil is not None and self._job.etat == "en_cours"

    def etat_cours(self, ident, verifier=False):
        cours = self._trouver(ident)
        compte = self._compte()
        panne = self._verifier(compte, ident) if verifier else None
        fiche = self._fiche(compte, ident)
        docs = documents_du_cours(cours)
        for d in docs:
            d["etat"] = etat_de(d, fiche)
        suivis = sum(e["etat"] != RETIRE for e in fiche["documents"].values()) + len(fiche["anciens"])
        occupees = suivis + self._en_plus.get((compte, ident), 0)
        choisis = coches(docs, occupees)
        etats = [d["etat"] for d in docs]
        return {
            "connecte": self._client.connecte(), "titre": f"{cours['name']} (Amphi Buddy)",
            "lien": self._client.lien(fiche["notebook"]), "auto": fiche["auto"],
            "documents": [{**{k: d[k] for k in ("cle", "titre", "nom", "cat", "taille", "etat")},
                           "raison": d["raison"] or RAISONS.get(d["etat"], ""), "coche": d["cle"] in choisis} for d in docs],
            "anciens": [a["titre"] for a in fiche["anciens"]], "occupees": occupees,
            "compte": {"envoyes": etats.count("envoye"), "nouveaux": etats.count("nouveau"),
                       "modifies": etats.count("modifie")},
            "panne": panne, "envoi": self.envoi(),
        }

    def _verifier(self, compte, ident):
        """Relit le notebook. Rien pendant un envoi : sa liste viderait l'attente en cours. Renvoie la panne, ou None."""
        with self._verrou:
            notebook = self._fiche(compte, ident)["notebook"]
            if not notebook or self._occupe() or not self._client.connecte():
                return None
            avant = self._lancements, self._generation
        try:
            sources = self._client.sources(notebook)
        except nb.NonConnecte as e:
            return {"code": "deconnecte", "message": str(e)}
        except nb.Introuvable as e:
            return {"code": "introuvable", "message": str(e)}
        except SourceError as e:
            return {"code": "indisponible", "message": str(e)}
        with self._verrou:
            if self._occupe() or avant != (self._lancements, self._generation):
                return None             # un envoi est parti entre-temps : cette liste est déjà vieille

            def accorder(fiche):
                if fiche["notebook"] != notebook:
                    return
                # Une vérification adopte, sans jamais abandonner : un envoi coupé peut n'apparaître que plus tard.
                rapprocher(fiche, sources, garder=set(fiche["attente"]))
                suivies = {e["source"] for e in [*fiche["documents"].values(), *fiche["anciens"]]}
                self._en_plus[(compte, ident)] = sum(s.get("state") != "DELETING" and s.get("name") not in suivies
                                                     for s in sources)
            self._modifier(compte, ident, accorder)
        return None

    # ── Réglages du cours ────────────────────────────────────
    def auto(self, ident, actif):
        if not isinstance(actif, bool):
            erreur = SourceError("Demande invalide.")
            erreur.status = 400
            raise erreur
        self._trouver(ident)
        self._modifier(self._compte(), ident, lambda f: f.update(auto=actif))

    def oublier(self, ident):
        """Le prochain envoi partira dans un nouveau notebook."""
        self._trouver(ident)
        compte = self._compte()
        with self._verrou:
            if self._occupe() and self._job.ident == ident:
                raise _deja()
            self._modifier(compte, ident, lambda f: f.update(notebook="", documents={}, attente={}, anciens=[]))
            self._en_plus.pop((compte, ident), None)

    # ── Pilotage ─────────────────────────────────────────────
    def envoyer(self, ident, cles):
        if not self._client.connecte():
            raise nb.NonConnecte()
        cours = self._trouver(ident)
        docs = {d["cle"]: d for d in documents_du_cours(cours)}
        if not (isinstance(cles, list) and cles
                and all(isinstance(c, str) and c in docs and not docs[c]["raison"] for c in cles)):
            erreur = SourceError("Ces documents ne peuvent pas être envoyés : recharge la page.")
            erreur.status = 400
            raise erreur
        compte = self._compte()
        with self._verrou:
            if self._occupe():
                raise _deja()
            self._fiche(compte, ident)          # suivi illisible : on le dit avant de rien lancer
            self._job = _Envoi(ident, f"{cours['name']} (Amphi Buddy)", compte, docs, list(dict.fromkeys(cles)),
                               self._generation)
            self._lancements += 1
            self._fil = threading.Thread(target=self._lancer, args=(self._job,), daemon=True)
            self._fil.start()
        return self.envoi()

    def envoi(self):
        job = self._job
        if not job or not job.visible:
            return None
        documents = {cle: dict(d) for cle, d in job.documents.items()}
        return {"cours": job.ident, "etat": job.etat, "total": len(job.cles), "message": job.message,
                "faits": sum(d["etat"] not in ("en_attente", "en_cours") for d in documents.values()),
                "documents": documents}

    def annuler(self):
        with self._verrou:
            if self._occupe():
                self._job.arret.set()

    def couper(self, motif):
        """« session » (déconnexion, Tout effacer) ou « deconnecte » (Google), avant d'effacer quoi que ce soit : plus rien
        n'est écrit ensuite."""
        with self._verrou:
            self._generation += 1
            if self._occupe():
                self._job.cause = motif
                self._job.arret.set()
            if motif == "session":
                self._en_plus.clear()
                if self._job:
                    self._job.visible = False

    def attendre(self, delai=None):
        """Attend la fin de l'envoi ; dit s'il est fini. Sert aux tests."""
        if self._fil:
            self._fil.join(delai)
        return not (self._fil and self._fil.is_alive())

    # ── Le fil ───────────────────────────────────────────────
    def _lancer(self, job):
        try:
            self._executer(job)
            etat, message = "fini", self._bilan(job)
        except _Fin as fin:
            etat, message = fin.etat, fin.message
        except nb.NonConnecte:
            etat, message = "deconnecte", MESSAGES["deconnecte"]
        except nb.Introuvable:
            etat, message = "introuvable", MESSAGES["introuvable"]
        except SourceError as e:
            expiree = str(e) == "SESSION_EXPIRED"
            etat, message = ("session", MESSAGES["session"]) if expiree else ("panne", str(e))
        except Exception:  # noqa: BLE001 — disque plein, bogue : le journal garde le détail
            LOG.exception("[notebook] envoi interrompu")
            etat, message = "panne", MESSAGES["panne"]
        for cle, d in job.documents.items():
            if d["etat"] == "en_cours":
                job.documents[cle] = {"etat": "en_attente", "raison": ""}
        with self._verrou:
            job.message, job.etat = message, etat

    def _bilan(self, job):
        etats = [d["etat"] for d in job.documents.values()]
        envoyes = sum(job.documents[c]["etat"] != "echec" for c in job.envoyes)
        echecs, encore = etats.count("echec"), etats.count("traitement")
        phrases = [f"{envoyes} document{_s(envoyes)} envoyé{_s(envoyes)}." if envoyes else
                   "Aucun document envoyé." if echecs else "Rien de nouveau à envoyer."]
        if echecs:
            phrases.append(f"{echecs} en échec.")
        if encore:
            phrases.append(f"Google prépare encore {encore} document{_s(encore)}.")
        return " ".join(phrases)

    def _google(self, job, appel, *args, sans_delai=("limite",)):
        """Un appel à Google, en attendant quand il le demande. `sans_delai` : la fin si Google ne dit pas combien."""
        for essai in range(ATTENTES + 1):
            job.verifier_arret()
            try:
                return appel(*args)
            except nb.LimiteAtteinte as e:
                if e.delai is None:
                    raise _Fin(*sans_delai)
                if essai == ATTENTES:
                    raise _Fin("limite")
                job.attendre(min(e.delai, ATTENTE_MAX))

    def _executer(self, job):
        notebook = self._fiche(job.compte, job.ident)["notebook"]
        if not notebook:
            notebook = self._google(job, self._client.creer, job.titre, sans_delai=("limite", CREATION_REFUSEE))
            self._noter(job, lambda f: f.update(notebook=notebook))
        sources = self._google(job, self._client.sources, notebook)
        self._noter(job, lambda f: rapprocher(f, sources))
        pris = {_cle_titre(s.get("displayName")) for s in sources}
        for cle in job.cles:
            job.verifier_arret()
            self._document(job, notebook, pris, cle)
        self._suivre(job, notebook)

    def _document(self, job, notebook, pris, cle):
        doc = job.docs[cle]
        fiche = self._fiche(job.compte, job.ident)
        etat = etat_de(doc, fiche)
        if etat in ("envoye", "traitement"):
            job.documents[cle] = {"etat": etat, "raison": ""}
            return
        job.documents[cle] = {"etat": "en_cours", "raison": ""}
        suivis = [*fiche["documents"].values(), *fiche["attente"].values(), *fiche["anciens"]]
        titre = _titre(doc, etat, pris | {_cle_titre(e["titre"]) for e in suivis})
        entree = {"titre": titre, "modifie": doc["modifie"], "taille": doc["taille"]}   # ceux de Moodle, pas du reçu
        with tempfile.TemporaryFile() as fichier:
            try:
                taille = self._telecharger(job, doc["url"], fichier)
            except ServiceIndisponible as e:
                return self._echec(job, cle, str(e), panne=True)
            except SourceError as e:
                if str(e) == "SESSION_EXPIRED":
                    raise _Fin("session")
                return self._echec(job, cle, str(e))
            try:
                source = self._televerser(job, notebook, cle, entree, doc["mime"], fichier, taille)
            except (nb.NonConnecte, nb.Introuvable):
                raise
            except ServiceIndisponible as e:        # coupure : reçu ou non, seule la liste le dit
                pris.add(_cle_titre(titre))
                if not self._retrouver(job, notebook, cle):
                    return self._echec(job, cle, str(e), panne=True)
            except SourceError as e:
                return self._echec(job, cle, str(e))
            else:
                self._noter(job, lambda f: _promouvoir(f, cle, f["attente"].pop(cle, entree), source))
        pris.add(_cle_titre(titre))
        job.pannes = 0
        job.envoyes.add(cle)
        self._relever(job, cle)

    def _telecharger(self, job, url, fichier):
        taille = 0
        for morceau in self._lire(url):
            job.verifier_arret()
            taille += len(morceau)
            if taille > TAILLE_MAX:
                raise DocumentManquant("il dépasse 200 Mo")
            fichier.write(morceau)
        job.verifier_arret()
        if not taille:
            raise DocumentManquant("le fichier est vide")
        return taille

    def _televerser(self, job, notebook, cle, entree, mime, fichier, taille):
        def essayer():
            # Noté AVANT l'envoi : après une coupure ou une fermeture, c'est ce qui évite de l'envoyer deux fois.
            self._noter(job, lambda f: f["attente"].update({cle: entree}))
            fichier.seek(0)
            try:
                return self._client.envoyer(notebook, entree["titre"], mime, fichier, taille)
            except nb.LimiteAtteinte:           # refusé, donc pas reçu
                self._noter(job, lambda f: f["attente"].pop(cle, None))
                raise
        return self._google(job, essayer, sans_delai=("plein",))     # à l'envoi seulement : le notebook est plein

    def _retrouver(self, job, notebook, cle):
        job.incertains.add(cle)
        job.attendre(APRES_COUPURE)
        try:
            sources = self._client.sources(notebook)
        except (ServiceIndisponible, nb.LimiteAtteinte):
            return False
        return cle not in self._noter(job, lambda f: rapprocher(f, sources, garder=job.incertains))["attente"]

    def _echec(self, job, cle, raison, panne=False):
        job.documents[cle] = {"etat": "echec", "raison": raison}
        if panne:
            job.pannes += 1
            if job.pannes >= PANNES_MAX:
                raise _Fin("panne", raison)

    def _relever(self, job, cle):
        """État affiché d'un document, d'après le suivi."""
        fiche = self._fiche(job.compte, job.ident)
        if cle in fiche["attente"] or cle not in fiche["documents"]:
            return
        etat = {"ACTIVE": "envoye", "FAILED": "echec", RETIRE: "retire"}.get(fiche["documents"][cle]["etat"], "traitement")
        job.documents[cle] = {"etat": etat, "raison": RAISONS.get(etat, "")}

    def _suivre(self, job, notebook):
        """Attend que Google ait fini de préparer les documents."""
        fin = time.monotonic() + ATTENTE_PRETS
        while any(d["etat"] == "traitement" for d in job.documents.values()) and time.monotonic() < fin:
            job.attendre(INTERVALLE)
            try:
                sources = self._client.sources(notebook)
            except (ServiceIndisponible, nb.LimiteAtteinte):
                continue
            self._noter(job, lambda f: rapprocher(f, sources, garder=job.incertains))
            fiche = self._fiche(job.compte, job.ident)
            retrouves = job.incertains - set(fiche["attente"])      # coupés plus tôt, apparus depuis
            job.envoyes |= retrouves
            job.incertains -= retrouves
            for cle in job.cles:
                if job.documents[cle]["etat"] == "traitement" or cle in retrouves:
                    self._relever(job, cle)


def _deja():
    erreur = SourceError("Un envoi est déjà en cours.")
    erreur.status = 409
    return erreur
