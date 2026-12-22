"""Mails Outlook / Microsoft 365 en IMAP + OAuth2.

Microsoft a désactivé la connexion IMAP par mot de passe : il faut un jeton OAuth.
On se connecte une seule fois dans le navigateur ; le jeton se renouvelle ensuite tout seul.
"""
import base64
import email
import email.header
import email.utils
import hashlib
import html
import imaplib
import re
import secrets
import ssl
import time
import urllib.parse

from .common import (DELAI, ERREURS_RESEAU, ServiceIndisponible, SourceError, delete_secret, http_post_json,
                     load_secret, raison_reseau, save_secret)
from .defaults import DEFAULTS
from .journal import LOG
from .settings import opt

TOKEN_FILE = "outlook_token.json"
SCOPE = "https://outlook.office.com/IMAP.AccessAsUser.All offline_access"
IMAP_HOST = "outlook.office365.com"
DEMANDES_MAX = 5
# Réponses de Microsoft qui veulent dire « il faut se reconnecter » : les seules qui effacent le jeton.
SESSION_FINIE = ("invalid_grant", "interaction_required", "consent_required")      # connexions commencées et pas finies (deux clics ne s'annulent pas)

# Ce que la page affiche quand Microsoft ne donne pas l'accès. Textes fixes : l'adresse de retour est lisible et
# fabricable par n'importe qui, rien de ce qu'elle contient n'est réaffiché.
REFUS = {
    "annule": "Connexion annulée sur la page Microsoft. Recommence et accepte la demande. Si Microsoft parlait d'un "
              "administrateur, ton université bloque cet accès : utilise Outlook dans ton navigateur.",
    "admin": "Ton université demande l'accord d'un administrateur pour cet accès. Amphi Buddy ne peut pas lire tes mails : "
             "utilise Outlook dans ton navigateur.",
    "compte": "Ce compte Microsoft n'est pas accepté. Recommence et choisis ton adresse de l'université.",
    "expire": "Cette demande de connexion n'est plus valable. Clique à nouveau sur « Ouvrir la connexion Microsoft ».",
    "session": "Ta session Amphi Buddy avait expiré. Reconnecte-toi, puis recommence la connexion Outlook.",
    "echec": "La connexion Outlook n'a pas abouti. Recommence ; si ça échoue encore, ouvre « Ça n'a pas marché ? ».",
}


class RefusOutlook(SourceError):
    """Connexion Outlook non aboutie. `refus` est une clé de REFUS ; `code` le numéro AADSTS de Microsoft, s'il y en a un."""

    def __init__(self, refus, message=None, code=""):
        super().__init__(message or REFUS[refus] + (f" (code {code})" if code else ""))
        self.refus = refus


def code_microsoft(description):
    trouve = re.search(r"AADSTS\d+", str(description or ""))
    return trouve.group(0) if trouve else ""


def classer_refus(erreur, description):
    """Clé de REFUS d'après la réponse de Microsoft."""
    code = code_microsoft(description)
    if code == "AADSTS90094":                       # accord d'un administrateur exigé
        return "admin"
    if code == "AADSTS50020":                       # compte inconnu de cette université
        return "compte"
    if erreur in ("access_denied", "consent_required") or code in ("AADSTS65001", "AADSTS65004"):
        return "annule"
    return "echec"


class Outlook:
    """address_fn() donne l'adresse mail à utiliser (réglage de la page, sinon celle lue dans Moodle)."""

    def __init__(self, address_fn=lambda: opt("MAIL_ADRESSE")):
        self._address_fn = address_fn
        self._pending = {}    # state -> (verifier, redirect_uri)

    @property
    def address(self):
        return self._address_fn()

    @property
    def count(self):
        return opt("MAIL_NOMBRE")

    @property
    def client_id(self):
        return opt("MS_CLIENT_ID")

    @property
    def redirect_uri(self):
        return opt("MS_REDIRECT_URI")

    @property
    def authority(self):
        return f"https://login.microsoftonline.com/{opt('MS_TENANT')}/oauth2/v2.0"

    def connected(self):
        return bool(load_secret(TOKEN_FILE))

    def client_est_thunderbird(self):
        """L'identifiant par défaut est celui de Thunderbird : Microsoft affiche ce nom à la connexion."""
        return self.client_id == DEFAULTS["MS_CLIENT_ID"]

    def loopback_possible(self):
        """Microsoft peut-il renvoyer directement vers l'appli ? Vérifié pour l'identifiant et l'adresse de retour par
        défaut seulement ; une application personnelle (config.py) garde l'adresse qu'elle a déclarée."""
        return self.client_est_thunderbird() and self.redirect_uri == DEFAULTS["MS_REDIRECT_URI"]

    # ── Connexion (une fois) ────────────────────────────────
    def auth_url(self, port=None):
        """Page de connexion Microsoft. Avec `port`, Microsoft renvoie vers l'appli elle-même (racine seulement : un
        sous-chemin est refusé) ; sans, vers une adresse à recopier à la main."""
        redirection = f"http://localhost:{port}/" if port and self.loopback_possible() else self.redirect_uri
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(16)
        self._pending[state] = (verifier, redirection)
        while len(self._pending) > DEMANDES_MAX:
            self._pending.pop(next(iter(self._pending)))
        q = {
            "client_id": self.client_id, "response_type": "code", "redirect_uri": redirection,
            "response_mode": "query", "scope": SCOPE, "state": state, "login_hint": self.address,
            "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account",
        }
        return f"{self.authority}/authorize?{urllib.parse.urlencode(q)}"

    def finish_auth(self, adresse):
        """Adresse de retour (reçue par le serveur, ou collée) : échange le code contre un jeton."""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(adresse.strip()).query))
        if "state" not in q or not ("code" in q or "error" in q):
            raise RefusOutlook("expire", "Adresse collée incorrecte : copie toute l'adresse de l'onglet "
                                         "(https://localhost/?code=…)")
        demande = self._pending.pop(q["state"], None)   # un state ne sert qu'une fois ; un state inconnu ne touche à rien
        if demande is None:
            raise RefusOutlook("expire")
        if "error" in q:
            raise self._refus(q["error"], q.get("error_description"))
        tok = http_post_json(f"{self.authority}/token", {
            "client_id": self.client_id, "grant_type": "authorization_code", "code": q["code"],
            "redirect_uri": demande[1], "code_verifier": demande[0], "scope": SCOPE,
        }, service="Outlook")
        if "access_token" not in tok:
            # ici une erreur « access_denied » n'a pas de sens : on ne garde que le numéro, jamais le texte
            raise self._refus(tok.get("error"), tok.get("error_description"))
        self._store(tok)

    def _refus(self, erreur, description):
        refus, code = classer_refus(erreur, description), code_microsoft(description)
        LOG.warning("[outlook] connexion refusée : %s %s", refus, code)   # jamais la description : elle peut citer l'adresse
        return RefusOutlook(refus, code=code if refus == "echec" else "")

    def disconnect(self):
        self.oublier_demandes()
        delete_secret(TOKEN_FILE)

    def oublier_demandes(self):
        self._pending.clear()

    def _store(self, tok):
        old = load_secret(TOKEN_FILE) or {}
        save_secret(TOKEN_FILE, {
            "access_token": tok["access_token"],
            "refresh_token": tok.get("refresh_token") or old.get("refresh_token"),
            "expires_at": time.time() + int(tok.get("expires_in", 3600)) - 120,
        })

    def _access_token(self):
        t = load_secret(TOKEN_FILE)
        if not t:
            raise SourceError("NOT_CONNECTED")
        if time.time() < t["expires_at"]:
            return t["access_token"]
        tok = http_post_json(f"{self.authority}/token", {
            "client_id": self.client_id, "grant_type": "refresh_token",
            "refresh_token": t["refresh_token"], "scope": SCOPE,
        }, service="Outlook")                       # panne : ServiceIndisponible, le jeton reste
        if "access_token" not in tok:
            erreur = str(tok.get("error") or "")
            if erreur in SESSION_FINIE:
                delete_secret(TOKEN_FILE)
                raise SourceError("NOT_CONNECTED")
            if erreur in ("temporarily_unavailable", "server_error"):
                raise ServiceIndisponible("Outlook", "service Microsoft")
            code = code_microsoft(tok.get("error_description")) or erreur or "réponse inconnue"
            raise SourceError(f"Microsoft refuse de renouveler la connexion Outlook ({code}). Déconnecte puis "
                              "reconnecte Outlook dans Réglages.")
        self._store(tok)
        return tok["access_token"]

    # ── Lecture des mails ───────────────────────────────────
    def messages(self):
        token = self._access_token()
        auth = f"user={self.address}\x01auth=Bearer {token}\x01\x01".encode()
        try:
            # Sans contexte, imaplib ne vérifie ni le certificat ni le nom : le jeton partirait vers n'importe quel serveur.
            imap = imaplib.IMAP4_SSL(IMAP_HOST, 993, ssl_context=ssl.create_default_context(), timeout=DELAI)
        except (imaplib.IMAP4.error, *ERREURS_RESEAU) as e:
            raise ServiceIndisponible("Outlook", raison_reseau(e))
        try:
            try:
                imap.authenticate("XOAUTH2", lambda _: auth)
            except imaplib.IMAP4.abort:                     # sous-classe de IMAP4.error : le serveur a raccroché
                raise ServiceIndisponible("Outlook", "connexion coupée")
            except imaplib.IMAP4.error as e:
                if "UNAVAILABLE" in str(e).upper():
                    raise ServiceIndisponible("Outlook", "service Microsoft")
                raise SourceError("Outlook a refusé la connexion. Vérifie ton adresse dans Réglages > Mails, ou "
                                  f"déconnecte puis reconnecte Outlook. (détail : {e})")
            imap.select("INBOX", readonly=True)
            _, data = imap.uid("search", None, "ALL")
            uids = data[0].split()[-self.count:]
            _, unseen = imap.uid("search", None, "UNSEEN")
            unread_total = len(unseen[0].split()) if unseen and unseen[0] else 0
            out = []
            if uids:
                _, rows = imap.uid("fetch", b",".join(uids), "(FLAGS BODY.PEEK[]<0.60000>)")
                for i in range(0, len(rows)):
                    row = rows[i]
                    if not isinstance(row, tuple):
                        continue
                    meta, raw = row
                    out.append(_shape(meta, raw))
            out.sort(key=lambda m: m["date"], reverse=True)
            return {"unread": unread_total, "messages": out,
                    "webmail": "https://outlook.office.com/mail/inbox"}
        except (imaplib.IMAP4.error, *ERREURS_RESEAU) as e:  # après la connexion : ce n'est plus un refus
            raise ServiceIndisponible("Outlook", raison_reseau(e))
        finally:
            try:
                imap.logout()
            except Exception:
                pass


def _decode(value):
    if not value:
        return ""
    parts = []
    for text, enc in email.header.decode_header(value):
        if isinstance(text, bytes):
            parts.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(text)
    return "".join(parts).strip()


def _snippet(msg):
    plain, htm = None, None
    for part in msg.walk():
        ctype = part.get_content_type()
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if ctype == "text/plain" and plain is None:
            plain = text
        elif ctype == "text/html" and htm is None:
            htm = text
    text = plain
    if not text and htm:
        text = re.sub(r"(?is)<(style|script).*?</\1>", " ", htm)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text or "").strip()
    return text[:220]


def _body(msg):
    """Texte complet du mail (sans HTML), avec les retours à la ligne."""
    plain, htm = None, None
    for part in msg.walk():
        ctype = part.get_content_type()
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if ctype == "text/plain" and plain is None:
            plain = text
        elif ctype == "text/html" and htm is None:
            htm = text
    text = plain
    if not text and htm:
        text = re.sub(r"(?is)<(style|script|head).*?</\1>", " ", htm)
        text = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = (text or "").replace("\r", "").replace("\xa0", " ")
    text = "\n".join(re.sub(r"[ \t]+", " ", l).strip() for l in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:20000]


def _shape(meta, raw):
    msg = email.message_from_bytes(raw)
    name, addr = email.utils.parseaddr(_decode(msg.get("From")))
    try:
        date = email.utils.parsedate_to_datetime(msg.get("Date")).timestamp()
    except Exception:
        date = 0
    has_attach = any(p.get_filename() for p in msg.walk())
    return {
        "from": name or addr, "fromAddr": addr,
        "subject": _decode(msg.get("Subject")) or "(sans objet)",
        "date": date,
        "unread": b"\\Seen" not in meta,
        "snippet": _snippet(msg),
        "body": _body(msg),
        "attachment": has_attach,
    }
