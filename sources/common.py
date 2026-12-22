"""Outils partagés : client HTTP avec cookies, parseur de formulaires, cache."""
import http.client
import http.cookiejar
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from sources import chemins

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")

# Dossier de données de l'utilisateur (voir sources/chemins.py). Créé au démarrage par chemins.preparer(), pas à l'import :
# importer ce module (tests, outils) ne touche jamais au disque.
CACHE_DIR = chemins.dossier_donnees()


class SourceError(Exception):
    """Erreur lisible, affichée telle quelle dans le dashboard."""


# ── Pannes ───────────────────────────────────────────────────
DELAI = 25                                              # secondes d'attente d'une réponse
ERREURS_RESEAU = (OSError, http.client.HTTPException)   # délai dépassé, coupure, DNS, réponse tronquée
CERTIFICAT = "certificat de sécurité refusé"


class ServiceIndisponible(SourceError):
    """Panne d'un service : 5xx, délai dépassé, page inattendue. Elle ne dit rien de la session : on ne redemande rien,
    on n'efface rien. Le message ne reprend jamais l'adresse (elle peut contenir un jeton)."""
    status = 503

    def __init__(self, service, raison, conseil="Réessaie dans quelques minutes."):
        if raison == CERTIFICAT:         # attendre n'y change rien : c'est le réseau ou l'ordinateur
            super().__init__(f"{service} : {CERTIFICAT}. Amphi Buddy a coupé la connexion sans rien lui envoyer. Vérifie l'heure "
                             "de ton ordinateur et le réseau (Wi-Fi public, antivirus), puis réessaie.")
        else:
            super().__init__(f"{service} est indisponible ({raison}). {conseil}")


class DocumentManquant(SourceError):
    """Un document de cours qui n'a pas pu être récupéré, alors que le service répond. Le message complète « Il manque X : … »."""


def statut_en_panne(status):
    return status >= 500 or status == 429


def certificat_refuse(e):
    # urllib range l'erreur dans `reason` ; celle d'imaplib arrive telle quelle, avec un `reason` qui n'est qu'un texte
    return any(isinstance(x, ssl.SSLCertVerificationError) for x in (e, getattr(e, "reason", None)))


def raison_reseau(e):
    if certificat_refuse(e):
        return CERTIFICAT
    cause = getattr(e, "reason", e)
    return "délai dépassé" if isinstance(cause, TimeoutError) or "timed out" in str(cause) else "serveur injoignable"


# ── Stockage local (jetons) ─────────────────────────────────
def load_secret(name):
    path = os.path.join(CACHE_DIR, name)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def ecrire_prive(path, texte):
    """Écrit un fichier lisible par toi seul (chmod 600), sans jamais laisser de fichier à moitié écrit.
    Recrée le dossier de données s'il a été effacé."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texte)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def save_secret(name, data):
    ecrire_prive(os.path.join(CACHE_DIR, name), json.dumps(data))


def delete_secret(name):
    try:
        os.remove(os.path.join(CACHE_DIR, name))
    except OSError:
        pass


# ── HTTP ─────────────────────────────────────────────────────
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Session:
    """Petit équivalent de requests.Session, sans dépendance."""

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        cookies = urllib.request.HTTPCookieProcessor(self.jar)
        self.opener = urllib.request.build_opener(cookies)
        self.opener_noredirect = urllib.request.build_opener(cookies, _NoRedirect())

    def request(self, url, data=None, follow=True, timeout=None, headers=None):
        if isinstance(data, dict):
            data = urllib.parse.urlencode(data, doseq=True).encode()
        req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
        opener = self.opener if follow else self.opener_noredirect
        try:
            resp = opener.open(req, timeout=timeout or DELAI)
            return resp.status, resp.geturl(), dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            # Sans suivi de redirection, un 30x arrive ici : on le renvoie normalement. geturl() donne l'adresse
            # réellement atteinte (après redirections) : elle dit si l'on est arrivé au CAS.
            return e.code, e.geturl() or url, dict(e.headers or {}), e.read() if e.fp else b""


def http_get(url, timeout=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout or DELAI) as r:
        return r.read()


def http_post_json(url, data, timeout=None, service="Le serveur"):
    """JSON de la réponse, y compris pour un 4xx (Moodle et Microsoft y disent pourquoi ils refusent).
    Panne (5xx, 429, délai, page qui n'est pas du JSON) : ServiceIndisponible."""
    body = urllib.parse.urlencode(data, doseq=True).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
    try:
        try:
            with urllib.request.urlopen(req, timeout=timeout or DELAI) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read() if e.fp else b""
    except ERREURS_RESEAU as e:
        raise ServiceIndisponible(service, raison_reseau(e))
    if statut_en_panne(status):
        raise ServiceIndisponible(service, f"erreur {status}")
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError:
        if status >= 400:
            raise SourceError(f"HTTP {status} sur {url}")
        raise ServiceIndisponible(service, "page inattendue")


# ── multipart/form-data (sans dépendance) ───────────────────
def _quote_disp(value):
    """Valeur entre guillemets d'un en-tête Content-Disposition (RFC 7578 : %22, %0D, %0A)."""
    return str(value).replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")


def encode_multipart(fields, files):
    """fields : {nom: valeur} ; files : [(champ, nom_de_fichier, octets)]. Renvoie (corps, Content-Type)."""
    boundary = "----iutdash" + os.urandom(12).hex()
    out = []
    for name, value in fields.items():
        out.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{_quote_disp(name)}"\r\n\r\n'.encode("utf-8"))
        out.append(str(value).encode("utf-8") + b"\r\n")
    for field, filename, data in files:
        out.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{_quote_disp(field)}"; '
                    f'filename="{_quote_disp(filename)}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode("utf-8"))
        out.append(bytes(data) + b"\r\n")
    out.append(f"--{boundary}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


def parse_multipart(body, content_type):
    """Inverse d'encode_multipart. Renvoie (champs {nom: texte}, fichiers [(champ, nom, octets)])."""
    m = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not m:
        raise SourceError("Requête multipart invalide.")
    delim = b"--" + m.group(1).encode()
    fields, files = {}, []
    for part in body.split(delim)[1:]:
        if part.startswith(b"--"):
            break
        head, sep, data = part.lstrip(b"\r\n").partition(b"\r\n\r\n")
        if not sep:
            continue
        data = data[:-2] if data.endswith(b"\r\n") else data
        header = head.decode("utf-8", "replace")
        name = re.search(r'name="([^"]*)"', header)
        filename = re.search(r'filename="([^"]*)"', header)
        unq = lambda v: urllib.parse.unquote(v, errors="replace") if re.search(r"%(22|0D|0A)", v) else v  # noqa: E731
        if not name:
            continue
        if filename:
            files.append((unq(name.group(1)), unq(filename.group(1)), data))
        else:
            fields[unq(name.group(1))] = data.decode("utf-8", "replace")
    return fields, files


def http_post_multipart(url, fields, files, timeout=300):
    """Envoie un formulaire multipart à Moodle et renvoie le JSON de la réponse."""
    body, ctype = encode_multipart(fields, files)
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, "Content-Type": ctype})
    try:
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read() if e.fp else b""
    except ERREURS_RESEAU as e:
        raise ServiceIndisponible("Moodle", raison_reseau(e))
    if statut_en_panne(status):
        raise ServiceIndisponible("Moodle", f"erreur {status}")
    if status >= 400 and not raw.lstrip().startswith((b"{", b"[")):
        raise SourceError(f"HTTP {status} sur {url}")
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError:
        raise ServiceIndisponible("Moodle", "réponse illisible pendant l'envoi",
                                  "Vérifie la page Moodle du devoir avant de recommencer.")


# ── Parseur de formulaires HTML ─────────────────────────────
class FormParser(HTMLParser):
    """Récupère les <form>, leurs <input> et les liens <a href>."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms = []
        self.links = []
        self._form = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self._form = {"action": a.get("action") or "", "method": (a.get("method") or "get").lower(),
                          "id": a.get("id") or "", "inputs": []}
            self.forms.append(self._form)
        elif tag in ("input", "button") and self._form is not None:
            self._form["inputs"].append({
                "name": a.get("name"), "value": a.get("value") or "",
                "type": (a.get("type") or ("submit" if tag == "button" else "text")).lower(),
            })
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "form":
            self._form = None


def parse_html(html_bytes):
    p = FormParser()
    p.feed(html_bytes.decode("utf-8", errors="replace"))
    return p


# ── Cache mémoire avec durée de vie ─────────────────────────
class TTLCache:
    """Tout reste en mémoire. get() laisse passer les erreurs ; dernier() rend le dernier chargement réussi, pour
    l'afficher quand le service est en panne. clear() l'efface, expirer() le garde mais demande un rechargement."""

    def __init__(self):
        self._data = {}         # clé -> (date du chargement, valeur, à recharger)
        self._lock = threading.Lock()
        self._generation = 0    # avance à chaque vidage : un chargement commencé avant n'est pas gardé

    def get(self, key, ttl, producer, force=False):
        now = time.time()
        with self._lock:
            hit, generation = self._data.get(key), self._generation
        if hit and not force and not hit[2] and now - hit[0] < ttl:
            return hit[1]
        try:
            value = producer()
        except Exception:
            self._perimer(lambda k: k == key)    # après un échec, l'ancien chargement ne compte plus comme à jour
            raise
        with self._lock:
            if generation == self._generation:   # déconnexion pendant le chargement : on ne garde rien
                self._data[key] = (now, value, False)
        return value

    def dernier(self, key):
        """(date, valeur) du dernier chargement réussi, ou None."""
        with self._lock:
            hit = self._data.get(key)
        return hit[:2] if hit else None

    def cles(self, prefix):
        with self._lock:
            return [k for k in self._data if k.startswith(prefix)]

    def _perimer(self, choisi):
        with self._lock:
            for k, (date, value, _) in list(self._data.items()):
                if choisi(k):
                    self._data[k] = (date, value, True)

    def expirer(self, *prefixes):
        """À recharger (après un dépôt, par exemple), sans perdre de quoi afficher si le service tombe."""
        with self._lock:
            self._generation += 1
        self._perimer(lambda k: not prefixes or k.startswith(prefixes))

    def clear(self, *prefixes):
        """Efface tout le cache, ou seulement les clés qui commencent par l'un des préfixes."""
        with self._lock:
            self._generation += 1
            if not prefixes:
                self._data.clear()
                return
            for key in [k for k in self._data if k.startswith(prefixes)]:
                del self._data[key]
