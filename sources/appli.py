"""L'application comme programme : une seule instance, arrêt depuis l'interface, protections des routes sensibles."""
import json
import urllib.error
import urllib.parse
import urllib.request

from sources import __version__
from sources.chemins import NOM

PING = "/api/ping"
HOTES_LOCAUX = ("127.0.0.1", "localhost")


def ping():
    """Réponse de GET /api/ping : le nom et la version, rien d'autre (route sans connexion)."""
    return {"app": NOM, "version": __version__}


def sonder(port, delai=1.5):
    """Qui répond sur ce port ? "nous" (une instance d'Amphi Buddy), "autre" (un autre programme), None (personne)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # jamais par un proxy : c'est local
    try:
        with opener.open(f"http://127.0.0.1:{port}{PING}", timeout=delai) as r:
            data = json.loads(r.read(4096).decode("utf-8"))
    except urllib.error.HTTPError:
        return "autre"                                  # un serveur répond, mais ce n'est pas nous
    except urllib.error.URLError as e:
        return None if isinstance(e.reason, ConnectionRefusedError) else "autre"
    except (OSError, ValueError):                       # silence (délai dépassé), réponse qui n'est pas du JSON
        return "autre"
    return "nous" if isinstance(data, dict) and data.get("app") == NOM else "autre"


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
