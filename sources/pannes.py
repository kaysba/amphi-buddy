"""Quand un service tombe : la page garde ses dernières données (en mémoire seulement). En démo, --panne le simule."""
import threading
import time

from .common import ServiceIndisponible
from .journal import LOG

NOMS = {"notes": "La passerelle de notes", "moodle": "Moodle", "ade": "ADE", "mail": "Outlook"}

PANNES = {}        # service -> message de la panne en cours
PANNES_DEMO = {}   # démo : service -> (secondes avant la panne, secondes avant le retour ou None)
_DEPART = time.time()

_ESSAIS = set()              # clés qu'un nouvel essai est en train de recharger
_VERROU = threading.Lock()
_OUBLIS = [0]                # avance à chaque oublier() : un essai commencé avant ne marque plus rien


def charger(cache, service, cle, ttl, producer, force=False, champ=None, secours=None):
    """Réponse pour la page : les données (sous `champ`, s'il est donné), plus « panne » quand elles datent d'avant une
    panne en cours. Sans rien à montrer, la panne remonte. Une session expirée ou un refus remontent toujours."""
    essaye = []

    def produire():
        essaye.append(True)
        simuler(service)
        return producer()

    def reponse(valeur, date=None, message=""):
        out = {champ: valeur} if champ else dict(valeur)
        if date:
            out["panne"] = {"depuis": date, "message": message}
        return out

    # Panne déjà constatée : un service muet met jusqu'à 30 s à répondre, la page n'attend pas. On rend les dernières
    # données et on réessaie à côté. Seuls la première détection et « Réessayer » attendent la vraie réponse.
    if not force and service in PANNES:
        gardees = secours() if secours else cache.dernier(cle)
        if gardees:
            message = PANNES[service]
            _retenter(cache, service, cle, ttl, produire)
            return reponse(gardees[1], gardees[0], message)

    try:
        valeur = cache.get(cle, ttl, produire, force)
    except ServiceIndisponible as e:
        PANNES[service] = str(e)
        gardees = secours() if secours else cache.dernier(cle)
        if not gardees:
            raise
        LOG.warning("[%s] %s", service, e)
        return reponse(gardees[1], gardees[0], str(e))
    if essaye:
        PANNES.pop(service, None)          # le service a répondu
    return reponse(valeur)


def _retenter(cache, service, cle, ttl, produire):
    """Recharge `cle` à côté de la requête en cours, un seul essai à la fois."""
    with _VERROU:
        if cle in _ESSAIS:
            return
        _ESSAIS.add(cle)
    oublis = _OUBLIS[0]

    def essai():
        try:
            cache.get(cle, ttl, produire, True)    # même une réponse encore fraîche : on veut savoir si ça répond
            PANNES.pop(service, None)
        except ServiceIndisponible as e:
            if oublis == _OUBLIS[0]:
                PANNES[service] = str(e)
        except Exception:  # noqa: BLE001 — session expirée, refus : la prochaine requête le dira à la page
            PANNES.pop(service, None)
        finally:
            _ESSAIS.discard(cle)
    threading.Thread(target=essai, daemon=True).start()


def oublier(*services):
    """Après une déconnexion ou un changement de réglage : plus de panne retenue (toutes, sans argument)."""
    _OUBLIS[0] += 1
    for service in services or tuple(PANNES):
        PANNES.pop(service, None)


def periode_gardee(cache, debut, fin):
    """(date, créneaux) tirés de la plus récente période ADE déjà chargée qui couvre celle demandée, ou None."""
    debut, fin = str(debut), str(fin)
    couvrantes = []
    for cle in cache.cles("ade:"):
        _, d, f = cle.split(":")
        gardees = cache.dernier(cle)
        if gardees and d <= debut and fin <= f:
            couvrantes.append(gardees)
    if not couvrantes:
        return None
    date, creneaux = max(couvrantes, key=lambda g: g[0])
    return date, [e for e in creneaux if debut <= e["start"][:10] <= fin]


# ── Démo ─────────────────────────────────────────────────────
def lire_pannes(argv):
    """--panne notes (dès le départ), notes:20 (à partir de 20 s), ade:5-40 (de 5 à 40 s) ; virgules permises."""
    out = {}
    for i, a in enumerate(argv):
        if a == "--panne":
            valeur = argv[i + 1] if i + 1 < len(argv) else ""
        elif a.startswith("--panne="):
            valeur = a.split("=", 1)[1]
        else:
            continue
        for morceau in valeur.split(","):
            service, _, periode = morceau.partition(":")
            debut, _, fin = periode.partition("-")
            if service not in NOMS:
                raise ValueError(f"service inconnu : {service!r}")
            out[service] = (int(debut or 0), int(fin) if fin else None)
    return out


def simuler(service):
    if service in PANNES_DEMO:
        debut, fin = PANNES_DEMO[service]
        ecoule = time.time() - _DEPART
        if ecoule >= debut and (fin is None or ecoule < fin):
            raise ServiceIndisponible(NOMS[service], "erreur 503")
