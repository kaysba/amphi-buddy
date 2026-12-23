"""L'application comme programme : une seule instance, arrêt depuis l'interface, protections des routes sensibles."""
import hashlib
import http.client
import json
import os
import threading
import urllib.parse

from sources import __version__, chemins
from sources.chemins import NOM

PING = "/api/ping"
QUIT = "/api/quit"
DEPOT_EN_COURS = "depot_en_cours"
HOTES_LOCAUX = ("127.0.0.1", "localhost")


def calculer_empreinte(dossier=None):
    """Empreinte du code Python : la version, suivie en mode sources d'un condensé des fichiers. Ni config.py ni chemin
    dedans, et les fins de ligne ne comptent pas (git les change d'un ordinateur à l'autre)."""
    if chemins.gelee():
        return __version__
    dossier = dossier or chemins.racine()
    condense = hashlib.sha256()
    for nom in chemins.code_python(dossier):
        try:
            with open(os.path.join(dossier, nom), "rb") as f:
                code = f.read().replace(b"\r\n", b"\n")
        except OSError:
            code = b""
        condense.update(f"{nom}\0{len(code)}\0".encode("utf-8") + code)
    return f"{__version__}+{condense.hexdigest()[:16]}"


# Calculée une fois au démarrage : c'est le code chargé qui compte, pas celui qu'une mise à jour met ensuite sur le disque.
EMPREINTE = calculer_empreinte()


def ping():
    """Réponse de GET /api/ping : le nom, la version et l'empreinte du code, rien d'autre (route sans connexion)."""
    return {"app": NOM, "version": __version__, "empreinte": EMPREINTE}


def identifier(port, delai=1.5):
    """Le ping de l'instance d'Amphi Buddy qui occupe ce port ; {} si c'est un autre programme, None si personne ne répond.
    Connexion directe : ni proxy, ni redirection suivie (elle ferait passer un autre programme pour nous)."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=delai)
    try:
        c.request("GET", PING)
        r = c.getresponse()
        data = json.loads(r.read(4096).decode("utf-8")) if r.status == 200 else None
    except ConnectionRefusedError:
        return None
    except (OSError, ValueError, http.client.HTTPException):      # silence (délai dépassé), réponse qui n'est pas du JSON
        return {}
    finally:
        c.close()
    return data if isinstance(data, dict) and data.get("app") == NOM else {}


def sonder(port, delai=1.5):
    """Qui répond sur ce port ? "nous" (une instance d'Amphi Buddy), "autre" (un autre programme), None (personne)."""
    data = identifier(port, delai)
    return None if data is None else "nous" if data else "autre"


def demander_arret(port, delai=5):
    """Demande à une instance d'Amphi Buddy (déjà reconnue par identifier) de s'arrêter, comme le bouton Quitter.
    "ok" : elle s'arrête, ou n'a pas répondu à temps ; "depot" : un dépôt est en cours ; "refus" : autre réponse."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=delai)
    try:
        c.request("POST", QUIT, body=b"{}", headers={"Origin": f"http://localhost:{port}", "Content-Type": "application/json"})
        r = c.getresponse()
        corps = r.read(4096)
    except (OSError, http.client.HTTPException):
        return "ok"
    finally:
        c.close()
    if r.status == 200:
        return "ok"
    return "depot" if r.status == 409 and DEPOT_EN_COURS.encode() in corps else "refus"


class Garde:
    """Un dépôt de devoir en cours empêche l'arrêt ; un arrêt accepté empêche tout nouveau dépôt. Une par serveur."""

    def __init__(self):
        self._etat = threading.Condition()
        self._depots = 0
        self._arret = False

    def commencer_depot(self):
        with self._etat:
            if self._arret:
                return False
            self._depots += 1
            return True

    def finir_depot(self):
        with self._etat:
            self._depots -= 1
            self._etat.notify_all()

    def demander_arret(self):
        """Vrai si l'arrêt est accepté : aucun dépôt en cours, et plus aucun ne commencera."""
        with self._etat:
            if self._depots:
                return False
            self._arret = True
            return True

    def fermer(self, delai):
        """Refuse les nouveaux dépôts et attend `delai` secondes ceux en cours. Vrai s'il n'en reste aucun."""
        with self._etat:
            self._arret = True
            return self._etat.wait_for(lambda: not self._depots, delai)


def hote_local(en_tete_host):
    return (en_tete_host or "").split(":")[0] in HOTES_LOCAUX


def origine_locale(origin, port):
    """Origin présent, local et venant de la page même (http://localhost:<notre port>) : refuse l'absence d'Origin,
    « null » et tout autre site, y compris une autre page locale sur un autre port."""
    if not origin:
        return False
    try:
        u = urllib.parse.urlsplit(origin)
        return u.scheme == "http" and u.hostname in HOTES_LOCAUX and u.port == port
    except ValueError:
        return False
