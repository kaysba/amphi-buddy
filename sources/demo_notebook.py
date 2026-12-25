"""Gemini Notebook en démo (--demo --notebook) : un faux client en mémoire, aux mêmes méthodes, et un suivi de départ.
Rien ne sort de l'ordinateur et rien ne s'écrit : tout recommence au prochain lancement."""
import copy
import time

from sources import demo, notebook
from sources import notebook_api as nb

DELAI = 0.6                             # secondes par envoi, pour voir la progression


class Client:
    def __init__(self):
        self._connecte = True
        self._carnets = {}              # « notebooks/… » -> documents
        self._numero = 0

    def disponible(self):
        return True

    def connecte(self):
        return self._connecte

    def auth_url(self, port):
        return f"http://localhost:{port}/?code=demo&state={nb.PREFIXE_STATE}demo"

    def finir(self, _adresse):
        self._connecte = True

    def oublier_demandes(self):
        pass

    def deconnecter(self):
        self._connecte = False
        return True

    def supprimer_tout(self):
        """Comme si les notebooks avaient été supprimés depuis le site de Google."""
        self._carnets.clear()

    def lien(self, carnet):
        return "about:blank" if carnet else None

    def creer(self, _titre):
        self._verifier()
        self._numero += 1
        nom = f"notebooks/demo-{self._numero}"
        self._carnets[nom] = []
        return nom

    def sources(self, carnet):
        self._verifier()
        if carnet not in self._carnets:
            raise nb.Introuvable()
        for source in self._carnets[carnet]:
            source["state"] = "ACTIVE"
        return copy.deepcopy(self._carnets[carnet])

    def envoyer(self, carnet, titre, _mime, _fichier, _taille):
        self._verifier()
        time.sleep(DELAI)
        return self.deposer(carnet, titre, "PROCESSING")

    def deposer(self, carnet, titre, etat="ACTIVE"):
        self._numero += 1
        source = {"name": f"{carnet}/sources/s{self._numero}", "displayName": titre, "state": etat}
        self._carnets[carnet].append(source)
        return dict(source)

    def _verifier(self):
        if not self._connecte:
            raise nb.NonConnecte()


def _suivi_de_depart(client):
    """R3.08 a déjà un notebook : trois documents à jour, un que le prof a remplacé depuis, un jamais envoyé."""
    cours = next(c for c in demo.resources() if c["short"] == "R3.08")
    carnet = client.creer("")
    documents = {}
    for i, d in enumerate(notebook.documents_du_cours(cours)[:4]):
        source = client.deposer(carnet, d["nom"])
        documents[d["cle"]] = {"titre": d["nom"], "source": source["name"], "etat": "ACTIVE",
                               "modifie": d["modifie"] - (7 * 86400 if i == 3 else 0), "taille": d["taille"]}
    fiche = {"notebook": carnet, "auto": False, "documents": documents, "attente": {}, "anciens": []}
    return {"version": 1, "comptes": {demo.reperes()["compte"]: {str(cours["id"]): fiche}}}


def preparer():
    """(client, {charger, ecrire}) à donner à notebook.Notebooks."""
    client = Client()
    garde = [_suivi_de_depart(client)]

    def ecrire(suivi):
        garde[0] = copy.deepcopy(suivi)

    return client, {"charger": lambda: copy.deepcopy(garde[0]), "ecrire": ecrire}
