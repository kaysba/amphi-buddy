"""Gemini Notebook par l'API de Google : connexion OAuth et requêtes. Aucune notion de cours ici.

Trois identifiants possibles, dans cet ordre : --google-commun (essai avec les sources, gardé en mémoire), celui que l'exe de
la version d'essai embarque, puis le personnel (--client-google, dans le dossier de données). Un jeton retient celui qui l'a
obtenu et n'est jamais envoyé avec un autre. Aucune valeur n'est journalisée. Aucune redirection n'est suivie : le jeton partirait ailleurs. Aucun texte de Google n'est repris : il peut citer un notebook ou le projet.
La liste des notebooks n'est jamais demandée : un notebook se retrouve par son identifiant.
"""
import base64
import hashlib
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import chemins
from .common import (DELAI, ERREURS_RESEAU, ServiceIndisponible, SourceError, _NoRedirect, delete_secret, load_secret,
                     raison_reseau, save_secret)
from .journal import LOG

API = "https://notebook.googleapis.com"
AUTORISATION = "https://accounts.google.com/o/oauth2/v2/auth"
JETON = "https://oauth2.googleapis.com/token"
REVOCATION = "https://oauth2.googleapis.com/revoke"
DROIT = "https://www.googleapis.com/auth/notebook"

CLIENT_FILE = "google_client.json"
COMMUN_FILE = "google_commun.json"      # dans l'exe seulement : ajouté par outils/construire_amis.py
_essai = None                           # --google-commun : pour ce lancement, rien n'est copié
TOKEN_FILE = "google_token.json"
PREFIXE_STATE = "nb."          # le point n'existe jamais dans les state d'Outlook : c'est ce qui les distingue
DEMANDES_MAX = 5               # connexions commencées et pas finies (deux clics ne s'annulent pas)
MARGE = 120                    # secondes : on renouvelle avant la fin du jeton
DELAI_ENVOI = 120
SERVICE = "Gemini Notebook"
NOTEBOOK_RE = re.compile(r"notebooks/[A-Za-z0-9_-]+")
OUVREUR = urllib.request.build_opener(_NoRedirect())

# Textes fixes : l'adresse de retour est lisible et fabricable par n'importe qui.
REFUS = {
    "annule": "Connexion annulée sur la page Google. Recommence et accepte la demande.",
    "droit": "Google n'a pas donné l'accès à Gemini Notebook. Recommence et laisse la case cochée.",
    "expire": "Cette demande de connexion n'est plus valable. Clique à nouveau sur « Connecter ».",
    "session": "Ta session Amphi Buddy avait expiré. Reconnecte-toi, puis recommence la connexion à Google.",
    "echec": "La connexion à Google n'a pas abouti. Recommence.",
}


class NonConnecte(SourceError):
    def __init__(self, message="Gemini Notebook n'est pas connecté."):
        super().__init__(message)


class Expiree(NonConnecte):
    """Google a retiré l'accès (retiré par le compte, ou resté trop longtemps sans usage) : ce n'est pas une déconnexion voulue."""

    def __init__(self):
        super().__init__("Ta connexion à Google a expiré.")


class Introuvable(SourceError):
    status = 404

    def __init__(self):
        super().__init__("Ce notebook n'existe plus, ou ton compte n'y a plus accès.")


class LimiteAtteinte(SourceError):
    """`delai` : secondes à attendre d'après Google, ou None."""
    status = 429

    def __init__(self, delai=None):
        super().__init__("Limite atteinte chez Google. Réessaie dans un moment.")
        self.delai = delai


class ActionRequise(SourceError):
    """Refus qui demande une action ailleurs : `aide` dit à la page laquelle proposer (les adresses sont chez elle)."""
    aide = ""


class JamaisOuvert(ActionRequise):
    aide = "ouvrir"

    def __init__(self):
        super().__init__("Ouvre une fois Gemini Notebook, puis réessaie.")


class ApiDesactivee(ActionRequise):
    aide = "activer"

    def __init__(self, commun=False):
        super().__init__("Gemini Notebook n'est pas disponible pour l'instant. Préviens la personne qui t'a donné l'appli." if commun
                         else "Active l'API Gemini Notebook dans ton projet Google Cloud.")
        if commun:
            self.aide = ""      # l'étudiant n'a pas la main sur le projet : aucun lien vers Google Cloud


class RefusGoogle(SourceError):
    """Connexion non aboutie. `refus` est une clé de REFUS."""

    def __init__(self, refus):
        super().__init__(REFUS[refus])
        self.refus = refus


# ── Identifiant du projet ───────────────────────────────────
def _valeurs(c):
    """Les deux valeurs utiles d'un identifiant, ou None s'il en manque une."""
    ident, code = (c.get("client_id"), c.get("client_secret")) if isinstance(c, dict) else (None, None)
    return {"client_id": ident, "client_secret": code} if isinstance(ident, str) and isinstance(code, str) and ident and code else None


def lire_client(chemin, option="--client-google"):
    """Les deux valeurs du client_secret….json téléchargé depuis Google Cloud. Rien n'est affiché."""
    if not chemin or chemin.startswith("--"):
        raise SourceError(f'Indique le fichier : python dashboard.py {option} "CHEMIN du client_secret….json"')
    try:
        with open(chemin, encoding="utf-8-sig") as f:
            donnees = json.load(f)
    except OSError:
        raise SourceError("Fichier introuvable ou illisible : vérifie le chemin du client_secret….json.") from None
    except ValueError:
        raise SourceError("Ce n'est pas un JSON : prends le client_secret….json téléchargé depuis Google Cloud.") from None
    if isinstance(donnees, dict) and "web" in donnees:
        raise SourceError("Cet identifiant est de type « Application Web ». Crée-en un de type « Application de bureau » "
                          "et télécharge son client_secret….json.")
    client = _valeurs(donnees.get("installed") if isinstance(donnees, dict) else None)
    if not client or not client["client_id"].endswith(".apps.googleusercontent.com"):
        raise SourceError("Ce client_secret….json n'est pas celui d'une « Application de bureau » Google.")
    return client


def enregistrer_client(chemin):
    """--client-google : garde l'identifiant personnel dans le dossier de données."""
    save_secret(CLIENT_FILE, lire_client(chemin))


def utiliser_commun(chemin):
    """--google-commun : essayer l'identifiant commun avec les sources."""
    global _essai
    _essai = lire_client(chemin, "--google-commun")


def personnel():
    return _valeurs(load_secret(CLIENT_FILE))


def _embarque():
    """Celui de la version d'essai. Jamais à la racine du dépôt : dans l'exe seulement."""
    if not chemins.gelee():
        return None
    try:
        with open(chemins.ressource(COMMUN_FILE), encoding="utf-8") as f:
            return _valeurs(json.load(f))
    except (OSError, ValueError):
        return None


def _actif():
    """(identifiant à utiliser ou None, est-ce le commun)."""
    commun = _essai or _embarque()
    return (commun, True) if commun else (personnel(), False)


def _client():
    return _actif()[0]


def _jetons(client):
    """Ce que garde google_token.json, seulement si cet identifiant l'a obtenu. Sans « client_id » : un jeton d'avant,
    obtenu avec l'identifiant personnel."""
    garde = load_secret(TOKEN_FILE)
    if not client or not isinstance(garde, dict):
        return None
    proprietaire = garde.get("client_id") or (personnel() or {}).get("client_id")
    return garde if proprietaire == client["client_id"] else None


# ── HTTP ────────────────────────────────────────────────────
def _http(requete, delai):
    """(statut, corps). Panne (5xx, délai, coupure) : ServiceIndisponible."""
    try:
        try:
            with OUVREUR.open(requete, timeout=delai) as r:
                statut, brut = r.status, r.read()
        except urllib.error.HTTPError as e:
            statut, brut = e.code, e.read() if e.fp else b""
    except ERREURS_RESEAU as e:
        raise ServiceIndisponible(SERVICE, raison_reseau(e))
    if statut >= 500 or statut == 408:
        raise ServiceIndisponible(SERVICE, f"erreur {statut}")
    return statut, brut


def _objet(brut):
    try:
        d = json.loads(brut.decode("utf-8"))
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _demander_jetons(client, champs):
    """(statut, réponse) du point des jetons."""
    corps = urllib.parse.urlencode({**client, **champs}).encode()
    statut, brut = _http(urllib.request.Request(JETON, data=corps), DELAI)
    reponse = _objet(brut)
    if statut == 429 or reponse is None:
        raise ServiceIndisponible(SERVICE, f"erreur {statut}" if statut != 200 else "réponse inattendue")
    return statut, reponse


def _erreur(statut, brut, sur_un_notebook, commun=False):
    """L'exception qui correspond à un refus de l'API."""
    erreur = (_objet(brut) or {}).get("error")
    details = erreur.get("details") if isinstance(erreur, dict) else None
    details = [d for d in details or [] if isinstance(d, dict)]
    if statut == 429:
        delais = (re.fullmatch(r"(\d+(?:\.\d+)?)s", str(d.get("retryDelay"))) for d in details)
        return LimiteAtteinte(next((float(m[1]) for m in delais if m), None))
    if statut == 403:
        raisons = [d.get("reason") for d in details]
        if "SERVICE_DISABLED" in raisons:
            return ApiDesactivee(commun)
        if "WORKSPACE_ACCOUNT_NOT_SUPPORTED" in raisons:
            return SourceError("Il faut un compte Google personnel.")
        if "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in raisons:
            return NonConnecte()
    if statut in (403, 404) and sur_un_notebook:
        return Introuvable()
    if statut == 404:                  # à la création : compte qui n'a jamais ouvert Gemini Notebook
        return JamaisOuvert()
    return SourceError(f"Gemini Notebook a refusé la demande (erreur {statut}).")


def _notebook(nom):
    """Seul un identifiant complet entre dans une adresse : jamais la liste des notebooks."""
    if not NOTEBOOK_RE.fullmatch(str(nom or "")):
        raise Introuvable()
    return nom


class _Corps:
    """multipart/related lu au fil de l'eau : le document n'est jamais chargé en mémoire."""

    def __init__(self, avant, fichier, taille, apres):
        self.avant, self.fichier, self.taille, self.apres = avant, fichier, taille, apres
        self.depart = fichier.tell()
        self.recommencer()

    def __len__(self):
        return len(self.avant) + self.taille + len(self.apres)

    def recommencer(self):
        self.fichier.seek(self.depart)
        self.tete, self.reste, self.queue = self.avant, self.taille, self.apres

    def read(self, n):
        if self.tete:
            bloc, self.tete = self.tete[:n], self.tete[n:]
        elif self.reste:
            bloc = self.fichier.read(min(n, self.reste, 65536))
            if not bloc:
                raise SourceError("Le document a changé pendant l'envoi. Recommence.")
            self.reste -= len(bloc)
        else:
            bloc, self.queue = self.queue[:n], self.queue[n:]
        return bloc


class Google:
    def __init__(self):
        self._pending = {}          # state -> (verifier, adresse de retour, identifiant)
        self._generation = 0        # avance à chaque déconnexion : ce qui a commencé avant n'enregistre rien
        self._verrou = threading.Lock()

    def disponible(self):
        return bool(_client())

    def commun(self):
        return _actif()[1]

    def connecte(self):
        return bool((_jetons(_client()) or {}).get("refresh_token"))

    def expire(self):
        return bool((_jetons(_client()) or {}).get("expire"))

    # ── Connexion ───────────────────────────────────────────
    def auth_url(self, port):
        client = _client()
        if not client:
            raise SourceError("Gemini Notebook n'est pas configuré.")
        verifier = secrets.token_urlsafe(64)
        defi = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = PREFIXE_STATE + secrets.token_urlsafe(16)
        retour = f"http://localhost:{port}/"      # pas 127.0.0.1 : la page y perdrait son localStorage
        with self._verrou:
            self._pending[state] = (verifier, retour, client)
            while len(self._pending) > DEMANDES_MAX:
                self._pending.pop(next(iter(self._pending)))
        return AUTORISATION + "?" + urllib.parse.urlencode({
            "client_id": client["client_id"], "redirect_uri": retour, "response_type": "code", "scope": DROIT,
            "state": state, "code_challenge": defi, "code_challenge_method": "S256", "prompt": "select_account consent",
        })

    def finir(self, adresse):
        """Adresse de retour reçue par le serveur : échange le code contre les jetons."""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(adresse).query))
        with self._verrou:
            demande = self._pending.pop(q.get("state", ""), None)    # un state ne sert qu'une fois
            generation = self._generation
        if demande is None or not _client() or not ("code" in q or "error" in q):
            raise RefusGoogle("expire")
        if "error" in q:
            raise self._refus("annule" if q["error"] == "access_denied" else "echec")
        client = demande[2]     # celui qui a ouvert la page de Google
        statut, reponse = _demander_jetons(client, {"grant_type": "authorization_code", "code": q["code"],
                                                    "code_verifier": demande[0], "redirect_uri": demande[1]})
        if "access_token" not in reponse:
            raise self._refus("echec", statut)
        if DROIT not in str(reponse.get("scope", "")).split():
            raise self._refus("droit")
        if not self._garder(generation, reponse, None, client):
            raise RefusGoogle("expire")

    def _refus(self, refus, statut=""):
        LOG.warning("[notebook] connexion refusée : %s %s", refus, statut)
        return RefusGoogle(refus)

    def oublier_demandes(self):
        """Fermeture de session : les connexions commencées ne valent plus rien, et rien en cours n'écrira de jeton."""
        with self._verrou:
            self._generation += 1
            self._pending.clear()

    def deconnecter(self):
        """Révoque chez Google, puis efface même si la révocation échoue. Renvoie si elle a réussi."""
        jetons = _jetons(_client())             # celui d'un autre identifiant est oublié sans être envoyé
        revoque = self._revoquer(jetons) if jetons and jetons.get("refresh_token") else True
        with self._verrou:
            self._generation += 1
            self._pending.clear()
            delete_secret(TOKEN_FILE)
        return revoque

    def _revoquer(self, jetons):
        # Le jeton long d'abord : le court a pu expirer, et Google refuserait alors de le révoquer.
        for jeton in filter(None, (jetons.get("refresh_token"), jetons.get("access_token"))):
            corps = urllib.parse.urlencode({"token": jeton}).encode()
            try:
                if _http(urllib.request.Request(REVOCATION, data=corps), DELAI)[0] == 200:
                    return True
            except ServiceIndisponible:
                pass
        return False

    def _garder(self, generation, reponse, ancien, client):
        with self._verrou:
            if generation != self._generation:
                return False
            save_secret(TOKEN_FILE, {
                "client_id": client["client_id"],
                "access_token": reponse["access_token"],
                "refresh_token": reponse.get("refresh_token") or ancien,
                "expires_at": time.time() + int(reponse.get("expires_in", 3600)) - MARGE,
            })
            return True

    def _acces(self, forcer=False):
        """Jeton d'accès valable. `forcer` : Google vient de refuser le précédent."""
        with self._verrou:
            generation = self._generation
        client = _client()
        jetons = _jetons(client) or {}
        if jetons.get("expire"):
            raise Expiree()
        if not jetons.get("refresh_token"):
            raise NonConnecte()
        if not forcer and time.time() < jetons.get("expires_at", 0):
            return jetons["access_token"]
        statut, reponse = _demander_jetons(client, {"grant_type": "refresh_token",             # panne : le jeton reste
                                                    "refresh_token": jetons["refresh_token"]})
        if "access_token" not in reponse:
            if reponse.get("error") == "invalid_grant":
                with self._verrou:
                    if generation == self._generation:      # plus aucun jeton : juste de quoi dire pourquoi
                        save_secret(TOKEN_FILE, {"client_id": client["client_id"], "expire": True})
                raise Expiree()
            raise SourceError(f"Google refuse de renouveler la connexion à Gemini Notebook (erreur {statut}).")
        if not self._garder(generation, reponse, jetons["refresh_token"], client):
            raise NonConnecte()
        return reponse["access_token"]

    # ── API ─────────────────────────────────────────────────
    def _appel(self, methode, chemin, corps=None, entetes=None, delai=None, sur_un_notebook=True):
        acces = self._acces()
        for essai in (1, 2):
            requete = urllib.request.Request(API + chemin, data=corps, method=methode,
                                             headers={**(entetes or {}), "Accept": "application/json",
                                                      "Authorization": f"Bearer {acces}"})
            statut, brut = _http(requete, delai or DELAI)
            if statut != 401:
                break
            if essai == 2:
                raise NonConnecte()
            acces = self._acces(forcer=True)
            if isinstance(corps, _Corps):
                corps.recommencer()
        if statut != 200:
            raise _erreur(statut, brut, sur_un_notebook, self.commun())
        reponse = _objet(brut)
        if reponse is None:
            raise ServiceIndisponible(SERVICE, "réponse inattendue")
        return reponse

    def lien(self, notebook):
        """Adresse du notebook sur le site, construite seulement à partir d'un identifiant vérifié."""
        if not NOTEBOOK_RE.fullmatch(str(notebook or "")):
            return None
        return f"https://notebook.google.com/notebook/{notebook.split('/')[1]}"

    def creer(self, titre):
        """Crée un notebook et renvoie son identifiant (« notebooks/… »)."""
        nom = self._appel("POST", "/v1/notebooks", json.dumps({"displayName": titre}).encode(),
                          {"Content-Type": "application/json"}, sur_un_notebook=False).get("name")
        if not NOTEBOOK_RE.fullmatch(str(nom)):
            raise ServiceIndisponible(SERVICE, "réponse inattendue")
        return nom

    def sources(self, notebook):
        """Les documents du notebook, toutes pages comprises."""
        chemin, trouvees, suite = f"/v1/{_notebook(notebook)}/sources", [], ""
        for _ in range(100):
            params = {"pageSize": 100, **({"pageToken": suite} if suite else {})}
            reponse = self._appel("GET", f"{chemin}?{urllib.parse.urlencode(params)}")
            trouvees += [s for s in reponse.get("sources") or [] if isinstance(s, dict)]
            suite = reponse.get("nextPageToken")
            if not suite:
                return trouvees
        raise ServiceIndisponible(SERVICE, "liste sans fin")

    def envoyer(self, notebook, titre, mime, fichier, taille):
        """Envoie `taille` octets du fichier sous le nom `titre`. Renvoie le document créé par Google."""
        # multipart : l'envoi simple (uploadType=media) nommerait tout « Untitled »
        chemin = f"/upload/v1/{_notebook(notebook)}/sources:upload?uploadType=multipart"
        limite = "amphi" + secrets.token_hex(16)
        avant = (f"--{limite}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
                 f"{json.dumps({'source': {'displayName': titre}})}\r\n"
                 f"--{limite}\r\nContent-Type: {mime}\r\n\r\n").encode()
        corps = _Corps(avant, fichier, taille, f"\r\n--{limite}--\r\n".encode())
        source = self._appel("POST", chemin, corps, {"Content-Type": f"multipart/related; boundary={limite}",
                                                     "Content-Length": str(len(corps))}, DELAI_ENVOI).get("source")
        if not isinstance(source, dict) or not source.get("name"):
            raise ServiceIndisponible(SERVICE, "réponse inattendue")
        return source
