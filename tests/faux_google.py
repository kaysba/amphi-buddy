"""Faux serveur Google local : connexion OAuth (PKCE vérifié), jetons, et les routes de l'API Gemini Notebook utilisées.

Rien ici ne vient d'un vrai compte. Les valeurs ressemblant à des secrets sont assemblées, pour qu'aucun analyseur de dépôt
ne les prenne pour de vraies."""
import base64
import hashlib
import json
import socketserver
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DROIT = "https://www.googleapis.com/auth/notebook"
CLIENT_ID = "123-faux.apps.googleusercontent.com"
CODE_CLIENT = "GOCSPX" + "-faux"
TEXTE_DE_GOOGLE = "Message de Google citant Carnet privé 7"


def fichier_client(chemin, cle="installed", **remplace):
    """Le JSON téléchargé depuis Google Cloud."""
    valeurs = {"client_id": CLIENT_ID, "client_secret": CODE_CLIENT, "project_id": "projet-fictif",
               "redirect_uris": ["http://localhost"], **remplace}
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump({cle: valeurs}, f)
    return chemin


class FauxGoogle(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Reponses)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.requetes = []          # {methode, chemin, params, entetes, corps, taille, empreinte}
        self.imposees = []          # (début du chemin, statut, corps JSON, en-têtes) : servies une fois, dans l'ordre
        self.scope, self.expires_in = DROIT, 3600
        self.acces, self.renouvellements, self.codes = set(), set(), {}
        self.clients = {CLIENT_ID: CODE_CLIENT}     # les identifiants que Google connaît
        self.carnets = {"nb-1": []}  # identifiant de notebook -> documents ; les clés « _… » ne sont pas montrées
        self.crees = self.envois = 0
        self.tours = 0              # listes pendant lesquelles un document reste PROCESSING
        self.echecs = set()         # noms qui finiront FAILED
        self.retard = 0             # listes pendant lesquelles un document reçu n'apparaît pas encore
        self.attentes = {}          # début du chemin -> (arrivée, libération) : retient la réponse
        self.numero = 0
        fil = threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()

    def server_bind(self):          # sans la recherche DNS de HTTPServer, qui peut bloquer sous macOS
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def fermer(self):
        for _, libere in self.attentes.values():
            libere.set()
        self.shutdown()
        self.server_close()

    def handle_error(self, request, client_address):   # coupure voulue par un test
        pass

    # ── Ce que fait la personne dans son navigateur ──
    def autoriser(self, adresse_de_connexion, **remplace):
        """Accepte la demande : rend l'adresse de retour que Google ouvrirait."""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(adresse_de_connexion).query))
        self.numero += 1
        code = f"code-{self.numero}"
        self.codes[code] = (q.get("code_challenge"), q.get("redirect_uri"))
        retour = {"code": code, "state": q.get("state"), "scope": self.scope, **remplace}
        return "/?" + urllib.parse.urlencode({k: v for k, v in retour.items() if v is not None})

    def retenir(self, debut):
        self.attentes[debut] = (threading.Event(), threading.Event())
        return self.attentes[debut]

    def imposer(self, debut, statut, corps=None, entetes=None):
        self.imposees.append((debut, statut, corps if corps is not None else erreur(statut), entetes or {}))

    def vers(self, debut, methode=None):
        return [r for r in self.requetes if r["chemin"].startswith(debut) and methode in (None, r["methode"])]

    def deposer(self, carnet, nom, etat="ACTIVE"):
        """Un document ajouté à la main dans le notebook."""
        self.envois += 1
        source = {"name": f"notebooks/{carnet}/sources/s{self.envois}", "displayName": nom, "state": etat}
        self.carnets.setdefault(carnet, []).append(source)
        return source

    def noms(self, carnet="nb-1"):
        return [s["displayName"] for s in self.carnets[carnet]]

    def jeton(self):
        self.numero += 1
        acces = "ya29" + f".faux-{self.numero}"
        self.acces.add(acces)
        return acces


def erreur(statut, raison=None, retry=None):
    details = []
    if raison:
        details.append({"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": raison})
    if retry:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry})
    return {"error": {"code": statut, "message": TEXTE_DE_GOOGLE, "status": "ERREUR", "details": details}}


def _lire_envoi(genre, corps):
    """(nom, empreinte du document) d'un envoi multipart. Un corps trop gros pour être gardé n'est pas relu."""
    try:
        limite = genre.split("boundary=")[1].encode()
        _, meta, contenu, _ = corps.split(b"--" + limite)
        nom = json.loads(meta.split(b"\r\n\r\n", 1)[1])["source"]["displayName"]
        return nom, hashlib.sha256(contenu.split(b"\r\n\r\n", 1)[1][:-2]).hexdigest()
    except (IndexError, ValueError, KeyError):
        return "", ""


class _Reponses(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _lire(self):
        """Tout le corps avant de répondre (sinon Windows coupe la connexion). Un gros corps n'est pas gardé."""
        reste = int(self.headers.get("Content-Length") or 0)
        empreinte, gardes, taille = hashlib.sha256(), [], 0
        while reste:
            bloc = self.rfile.read(min(65536, reste))
            if not bloc:
                break
            reste -= len(bloc)
            taille += len(bloc)
            empreinte.update(bloc)
            if taille <= 1048576:
                gardes.append(bloc)
        return b"".join(gardes), taille, empreinte.hexdigest()

    def _rendre(self, statut, corps, entetes=None):
        if getattr(self, "muet", False):
            self.close_connection = True
            return
        brut = corps if isinstance(corps, bytes) else json.dumps(corps).encode()
        self.send_response(statut)
        for nom, valeur in {"Content-Type": "application/json", "Content-Length": str(len(brut)), **(entetes or {})}.items():
            self.send_header(nom, valeur)
        self.end_headers()
        self.wfile.write(brut)

    def _traiter(self):
        g, url = self.server, urllib.parse.urlsplit(self.path)
        params = dict(urllib.parse.parse_qsl(url.query))
        corps, taille, empreinte = self._lire()
        g.requetes.append({"methode": self.command, "chemin": url.path, "params": params, "entetes": dict(self.headers),
                           "corps": corps, "taille": taille, "empreinte": empreinte})
        for debut, (arrivee, libere) in list(g.attentes.items()):
            if url.path.startswith(debut):
                del g.attentes[debut]
                arrivee.set()
                libere.wait(10)
        self.muet = False
        for i, (debut, statut, reponse, entetes) in enumerate(g.imposees):
            if url.path.startswith(debut):
                del g.imposees[i]
                if statut == "recu_puis_coupe":     # Google fait la demande, mais la réponse se perd
                    self.muet = True
                    break
                if statut == "coupure":
                    self.close_connection = True
                    return
                if statut == "attente":
                    time.sleep(reponse)
                    return
                return self._rendre(statut, reponse, entetes)
        if url.path == "/token":
            return self._jetons(dict(urllib.parse.parse_qsl(corps.decode())))
        if url.path == "/revoke":
            jeton = dict(urllib.parse.parse_qsl(corps.decode())).get("token")
            connu = jeton in g.acces or jeton in g.renouvellements
            g.acces.discard(jeton)
            g.renouvellements.discard(jeton)
            return self._rendre(200, {}) if connu else self._rendre(400, {"error": "invalid_token"})
        if self.headers.get("Authorization", "")[len("Bearer "):] not in g.acces:
            return self._rendre(401, erreur(401))
        return self._api(url.path, params, corps)

    def _jetons(self, champs):
        g = self.server
        if g.clients.get(champs.get("client_id"), "") != champs.get("client_secret"):
            return self._rendre(401, {"error": "invalid_client"})
        if champs.get("grant_type") == "authorization_code":
            defi, retour = g.codes.pop(champs.get("code"), (None, None))
            calcule = base64.urlsafe_b64encode(hashlib.sha256(champs.get("code_verifier", "").encode()).digest())
            if defi is None or calcule.rstrip(b"=").decode() != defi or champs.get("redirect_uri") != retour:
                return self._rendre(400, {"error": "invalid_grant"})
            g.numero += 1
            renouvellement = "1//" + f"faux-renouvellement-{g.numero:012d}"
            g.renouvellements.add(renouvellement)
            return self._rendre(200, {"access_token": g.jeton(), "refresh_token": renouvellement,
                                      "expires_in": g.expires_in, "scope": g.scope, "token_type": "Bearer"})
        if champs.get("refresh_token") not in g.renouvellements:
            return self._rendre(400, {"error": "invalid_grant"})
        return self._rendre(200, {"access_token": g.jeton(), "expires_in": g.expires_in, "scope": g.scope})

    def _api(self, chemin, params, corps):
        g = self.server
        if self.command == "POST" and chemin == "/v1/notebooks":
            g.crees += 1
            g.carnets.setdefault(f"nb-{g.crees}", [])
            return self._rendre(200, {"name": f"notebooks/nb-{g.crees}", "displayName": json.loads(corps)["displayName"]})
        morceaux = chemin.split("/")
        carnet = morceaux[-2]
        if carnet not in g.carnets:
            return self._rendre(404, erreur(404))
        if self.command == "GET" and chemin.startswith("/v1/notebooks/") and chemin.endswith("/sources"):
            visibles = []
            for s in g.carnets[carnet]:
                if s.get("_cache"):
                    s["_cache"] -= 1
                    continue
                if s.get("_tours") is not None:
                    if s["_tours"]:
                        s["_tours"] -= 1
                    else:
                        s["state"], s["_tours"] = ("FAILED" if s["displayName"] in g.echecs else "ACTIVE"), None
                visibles.append({k: v for k, v in s.items() if not k.startswith("_")})
            debut, taille = int(params.get("pageToken") or 0), min(int(params.get("pageSize") or 10), 100)
            page = {"sources": visibles[debut:debut + taille]}
            if debut + taille < len(visibles):
                page["nextPageToken"] = str(debut + taille)
            return self._rendre(200, page)
        if self.command == "POST" and chemin.startswith("/upload/") and chemin.endswith("/sources:upload"):
            nom, empreinte = _lire_envoi(self.headers.get("Content-Type", ""), corps)
            source = g.deposer(carnet, nom, "PROCESSING")
            source.update(_tours=g.tours, _cache=g.retard, _empreinte=empreinte)
            return self._rendre(200, {"source": {"name": source["name"], "displayName": nom, "state": "PROCESSING"}})
        return self._rendre(404, erreur(404))

    do_GET = do_POST = do_PATCH = do_DELETE = _traiter
