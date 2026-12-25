#!/usr/bin/env python3
"""Amphi Buddy — serveur local.

Lancer :  double-clic sur lancer.bat (Windows), lancer.command (macOS) ou lancer.sh (Linux),
          ou  python3 dashboard.py
Tout se règle dans la page web : un assistant s'ouvre au premier lancement.
Essai  :  python3 dashboard.py --demo           (données fictives)
          python3 dashboard.py --demo --setup   (l'assistant de premier lancement, en démo)
          python3 dashboard.py --demo --panne notes      (un service en panne : notes, moodle, ade ou mail ;
                                                          notes:20 = la panne commence après 20 s)
          python3 dashboard.py --demo --interdit remise  (ce que Moodle refuse : envoi, brouillon ou remise)
          python3 dashboard.py --demo --notebook         (Gemini Notebook simulé, sans compte Google)
          python3 dashboard.py --demo --notebook --commun      (comme la version d'essai donnée aux amis)
Options : --port N, --no-browser, --verbose (journal détaillé), --raccourci (crée le raccourci du bureau et du menu),
          --check-moodle (affiche ce que Moodle autorise pour le dépôt, sans rien envoyer), --version,
          --client-google "CHEMIN" (enregistre l'identifiant de ton projet Google Cloud, pour Gemini Notebook),
          --google-commun "CHEMIN" (essaie l'identifiant commun de la version d'essai, sans rien copier).
Application (exe PyInstaller) : le même programme, sans console. Réglages, jetons et journal sont dans le dossier de
données de l'utilisateur (voir sources/chemins.py), pas à côté du code.
"""
import atexit
import datetime as dt
import hashlib
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import socketserver
import ssl
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if sys.version_info < (3, 8):
    sys.exit("Python 3.8 ou plus récent est nécessaire : https://www.python.org/downloads/")

from sources import __version__, alerte  # noqa: E402  (alerte : aucune dépendance, sert si le reste ne se charge pas)

DEMO = "--demo" in sys.argv
DEMO_SETUP = DEMO and "--setup" in sys.argv   # démo de l'assistant de premier lancement
MODE_NOTEBOOK = DEMO and "--notebook" in sys.argv   # Gemini Notebook simulé : voir sources/demo_notebook.py
MODE_COMMUN = MODE_NOTEBOOK and "--commun" in sys.argv   # ... comme dans la version d'essai
CHECK_MOODLE = "--check-moodle" in sys.argv    # affiche ce que Moodle autorise, puis s'arrête
LANCE_A_LA_MAIN = __name__ == "__main__"      # lancé comme programme (pas importé par les tests)

try:
    from sources import (appli, calendrier, chemins, common, demo, demo_notebook, diagnostic, etablissements,  # noqa: E402
                         journal, notebook_api, pannes, raccourci, revisions, settings)
    from sources.ade import ADE, MSG_CONSULTATION, MSG_PAS_EDT, NOT_SET as ADE_NOT_SET, sans_dates  # noqa: E402
    from sources.common import (ERREURS_RESEAU, UA, ServiceIndisponible, Session, SourceError,  # noqa: E402
                                TTLCache, delete_secret, load_secret, parse_multipart, raison_reseau, save_secret,
                                statut_en_panne)
    from sources.defaults import DEFAULTS  # noqa: E402
    from sources.journal import LOG  # noqa: E402
    from sources.moodle import DENIED, Moodle, verifier_envoi, verifier_remise  # noqa: E402
    from sources.notebook import Notebooks  # noqa: E402
    from sources.notebook_api import Expiree, Google, NonConnecte, RefusGoogle  # noqa: E402
    from sources.notes import Notes  # noqa: E402
    from sources.outlook import REFUS, Outlook, RefusOutlook, classer_refus  # noqa: E402
    from sources.pannes import PANNES, PANNES_DEMO, lire_pannes  # noqa: E402
    from sources.settings import opt  # noqa: E402
except Exception:  # noqa: BLE001 — sans console (exe, pythonw) une erreur ici ne se verrait nulle part
    if not LANCE_A_LA_MAIN:
        raise
    alerte.afficher("Amphi Buddy n'a pas pu charger ses fichiers. Réinstalle-le depuis la page Releases.",
                    traceback.format_exc())
    sys.exit(1)


def _fatal(message, details=""):
    """Erreur de démarrage : visible même sans console (page dans le navigateur), puis arrêt."""
    if CHECK_MOODLE and sys.stdout is not None:     # le journal est muet : le message seul, sans les détails (dossiers)
        print(f"\n{message}\n")
    alerte.afficher(message, details, journal=os.path.join(chemins.dossier_donnees(), journal.FICHIER) if not DEMO else "",
                    ouvrir="--no-browser" not in sys.argv)
    sys.exit(1)


def _demarrer_systeme():
    """Dossier de données (avec l'ancien .cache/ rapatrié), journal et gestion des erreurs. La démo n'écrit rien."""
    if CHECK_MOODLE:            # n'écrit rien, et n'affiche que le diagnostic : le journal cite des dossiers (donc ton nom)
        LOG.addHandler(logging.NullHandler())
        LOG.propagate = False
        return
    journal.installer_crochets()
    if DEMO:
        journal.configurer(None, niveau=logging.DEBUG if "--verbose" in sys.argv else logging.INFO)
        return
    try:
        dossier, deplaces, remarque = chemins.preparer()
    except OSError as e:
        journal.configurer(None)
        _fatal(f"Amphi Buddy ne peut pas écrire dans son dossier de données ({chemins.dossier_donnees()}) : {e}")
    journal.configurer(dossier, niveau=logging.DEBUG if "--verbose" in sys.argv else logging.INFO)
    LOG.info("Amphi Buddy %s, Python %s, %s, données : %s", __version__, sys.version.split()[0],
             "exe" if chemins.gelee() else "sources", dossier)
    if deplaces:
        LOG.info("Migration : l'ancien dossier .cache/ a été déplacé vers %s (%s).", dossier, ", ".join(deplaces))
    if remarque:
        LOG.warning("Migration : %s", remarque)


if LANCE_A_LA_MAIN:
    if "--version" in sys.argv:
        print(f"Amphi Buddy {__version__}")
        sys.exit(0)
    chemins.certificats_embarques()
    if "--verifier-certificats" in sys.argv:      # pour outils/verifier_exe.py : l'exe connaît-il au moins une autorité ?
        sys.exit(0 if ssl.create_default_context().get_ca_certs() else 1)
    _demarrer_systeme()

# La démo n'utilise ni config.py ni settings.json, et n'écrit rien : captures sans donnée personnelle.
try:
    settings.utiliser_config(None if DEMO else settings.charger_config())
    settings.charger(memoire_seule=DEMO)
except Exception:  # noqa: BLE001 — typiquement une erreur de syntaxe dans config.py
    if not LANCE_A_LA_MAIN:
        raise
    _fatal("Amphi Buddy n'a pas pu lire sa configuration (config.py ou réglages). Corrige ou supprime le fichier en cause.",
           traceback.format_exc())

WEB_DIR = chemins.ressource("web")
STATIC_TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png"}

# login, prénom (lu dans Moodle) et adresse mail proposée (profil Moodle, sinon identifiant@domaine de l'établissement)
SESSION = {"ok": False, "login": "", "prenom": "", "mail": ""}
DEMO_STATE = {"mail": not DEMO_SETUP}         # Outlook « connecté » en démo


def mail_address():
    """Adresse utilisée pour Outlook : celle des réglages, sinon celle trouvée à la connexion."""
    return opt("MAIL_ADRESSE") or SESSION["mail"]


sso_session = Session()   # Moodle et Notes partagent les cookies du CAS
moodle = Moodle(sso_session)
notes = Notes(sso_session)
ade = ADE()
outlook = Outlook(mail_address)
cache = TTLCache()
# Gemini Notebook : la vraie API, ou en démo un faux client et son suivi en mémoire. Les fonctions sont lues à l'appel.
google, _suivi_demo = demo_notebook.preparer(MODE_COMMUN) if MODE_NOTEBOOK else (Google(), {})
notebooks = Notebooks(google, lambda: api_resources(None, False)["courses"],
                      lambda url: (demo.lire_fichier if DEMO else moodle.lire_fichier)(url), lambda: _compte(), **_suivi_demo)


REMEMBER_FILE = "remember.json"
SESSION_FILES = ("moodle_token.json", "outlook_token.json", notebook_api.TOKEN_FILE, REMEMBER_FILE,
                 "assign_status.json")


def logged_in():
    return (DEMO and not DEMO_SETUP) or SESSION["ok"]


def init_session():
    """Au démarrage : on ne reprend la session que si « Se souvenir de moi » avait été coché."""
    saved = load_secret(REMEMBER_FILE)
    if saved and (load_secret("moodle_token.json") or opt("MOODLE_TOKEN")):
        SESSION.update(ok=True, login=saved.get("login", ""), prenom=saved.get("prenom", ""),
                       mail=saved.get("mail", ""))
        moodle.set_credentials(SESSION["login"], "")
    else:
        for name in SESSION_FILES:
            delete_secret(name)  # reste d'une ancienne session : on repart à zéro


def forget_unless_remembered():
    if not load_secret(REMEMBER_FILE):
        for name in SESSION_FILES:
            delete_secret(name)


DECONNEXIONS = [0]      # une connexion encore en cours quand on se déconnecte ne doit rien retenir


def api_login(payload):
    """Connexion. Au premier lancement, l'assistant envoie aussi l'établissement choisi : il sert pour cette
    tentative, et n'est enregistré que si la connexion réussit (un échec ne laisse rien sur le disque)."""
    ident = payload.get("etablissement")
    if ident in (None, ""):
        return _login(payload)
    profil = etablissements.obtenir(ident)
    if profil is None:
        raise settings.ReglageInvalide("Établissement inconnu.")
    if settings.existe():     # déjà réglé : on ne change pas d'établissement à la volée
        if profil["id"] != settings.profil()["id"]:
            err = SourceError("Pour changer d'établissement, utilise Réglages > Changer d'établissement.")
            err.status = 409
            raise err
        return _login(payload)
    with settings.etablissement_provisoire(profil["id"]):
        result = _login(payload)
    settings.enregistrer({"ETABLISSEMENT": profil["id"]})
    return result


def _login(payload):
    login = (payload.get("login") or "").strip()
    pw = payload.get("password") or ""
    remember = bool(payload.get("remember"))
    profil = settings.profil()
    if not login:
        raise SourceError(f"Entre ton identifiant {profil['nom_court']}.")
    if DEMO:
        if not pw:
            raise SourceError("Entre ton mot de passe.")
        SESSION.update(ok=True, login=login, prenom="Camille",
                       mail=etablissements.adresse_mail(profil, "camille.martin"))
        settings.marquer()
        return {"ok": True}
    if not pw and not (opt("MOODLE_TOKEN") or load_secret("moodle_token.json")):
        raise SourceError("Entre ton mot de passe.")
    moodle.set_credentials(login, pw)
    if pw:
        delete_secret("moodle_token.json")
    deconnexions = DECONNEXIONS[0]
    if pw:
        notes.forget()      # la session d'avant ; les nouveaux identifiants ne sont retenus que si Moodle accepte
    try:
        moodle.token()
        site = moodle.site()
        prenom = str(site.get("firstname") or "").strip()
        mail = moodle.profile_mail()
        if DECONNEXIONS[0] != deconnexions:
            delete_secret("moodle_token.json")
            raise SourceError("Tu t'es déconnecté pendant la connexion.")
    except (OSError, SourceError) as e:
        moodle.set_credentials("", "")
        notes.forget()
        sso_session.jar.clear()
        if isinstance(e, OSError):
            raise SourceError(f"Moodle injoignable : {e}")
        raise
    if pw:      # les notes n'ouvrent leur session qu'à la première demande : leur panne ne retarde pas la connexion
        notes.retenir(login, pw)
    moodle.password = ""          # plus nécessaire en mémoire une fois le jeton obtenu
    SESSION.update(ok=True, login=login, prenom=prenom or opt("PRENOM"),
                   mail=mail or etablissements.adresse_mail(profil, login))
    if remember:
        save_secret(REMEMBER_FILE, {"login": login, "prenom": SESSION["prenom"], "mail": SESSION["mail"]})
    else:
        delete_secret(REMEMBER_FILE)
        delete_secret("moodle_token.json")   # le jeton reste seulement en mémoire
    settings.marquer()            # l'étape 1 de l'assistant est faite : il ne reviendra plus
    cache.clear()
    pannes.oublier()
    return {"ok": True}


def api_logout():
    """Ferme la session. Les réglages (settings.json : lien ADE, couleurs…) restent."""
    DECONNEXIONS[0] += 1
    SESSION.update(ok=False, login="", prenom="", mail="")
    moodle.set_credentials("", "")
    outlook.oublier_demandes()
    google.oublier_demandes()   # avant d'effacer les jetons : rien en cours ne les réécrit
    notebooks.couper("session")  # l'envoi s'arrête et n'écrit plus rien (le suivi, lui, reste)
    notes.forget()          # mot de passe et cookies de la passerelle
    sso_session.jar.clear()
    DEMO_STATE["mail"] = not DEMO_SETUP
    if not DEMO:            # en démo, le dossier de données est le vrai : ses jetons ne sont pas à elle
        for name in SESSION_FILES:
            delete_secret(name)
    cache.clear()           # y compris les dernières données gardées pour les pannes
    pannes.oublier()
    return {"ok": True}


def _effacer_donnees(dossier):
    """Vide le dossier de données (session, jetons, réglages). Restent le journal en cours (il est ouvert, et le masquage
    n'y laisse aucun secret), les icônes des raccourcis, le config.py de l'utilisateur et l'identifiant de son projet Google
    (Google ne remontre pas son code), qui ne sont pas des données de session. Le dossier est supprimé s'il ne reste rien."""
    gardes = (journal.FICHIER, chemins.SLUG + ".", "config.py", notebook_api.CLIENT_FILE)
    try:
        noms = os.listdir(dossier)
    except OSError:
        return
    for nom in noms:
        if nom.startswith(gardes):
            continue
        chemin = os.path.join(dossier, nom)
        if os.path.isdir(chemin) and not os.path.islink(chemin):
            shutil.rmtree(chemin, ignore_errors=True)
        else:
            try:
                os.remove(chemin)
            except OSError:
                pass
    try:
        os.rmdir(dossier)
    except OSError:
        pass


def api_reset(payload):
    """« Tout effacer de cet ordinateur » : session, jetons et réglages (tout le dossier de données)."""
    if payload.get("confirm") is not True:
        raise settings.ReglageInvalide("Confirmation manquante.")
    revisions.effacer(_dossier_revisions())     # en premier : s'il reste un document ouvert, on le dit et rien d'autre n'est effacé
    api_logout()
    if not DEMO:
        _effacer_donnees(common.CACHE_DIR)
        LOG.info("Données effacées à la demande de l'utilisateur.")
    settings.oublier()
    return {"ok": True}


# ── Réviser avec mon IA ─────────────────────────────────────
def _dossier_revisions():
    """Dans le dossier de données. En démo, un dossier temporaire supprimé à l'arrêt : la démo n'écrit jamais chez l'utilisateur."""
    if not DEMO:
        return os.path.join(common.CACHE_DIR, revisions.DOSSIER)
    if not DEMO_STATE.get("dossier"):
        DEMO_STATE["dossier"] = tempfile.mkdtemp(prefix="amphi-buddy-demo-")
        atexit.register(shutil.rmtree, DEMO_STATE["dossier"], True)
    return os.path.join(DEMO_STATE["dossier"], revisions.DOSSIER)


def api_reviser(payload):
    """Copie les documents choisis pour un DS dans son dossier. N'ouvre rien : la page copie d'abord la consigne, tant qu'elle
    est au premier plan (sinon le navigateur refuse)."""
    if DEMO:
        pannes.simuler("moodle")
    return revisions.preparer(_dossier_revisions(), payload.get("cours"), payload.get("debut"), payload.get("fichiers"),
                              demo.lire_fichier if DEMO else moodle.lire_fichier)


def api_reviser_ouvrir(payload):
    return revisions.ouvrir(_dossier_revisions(), payload.get("cours"), payload.get("debut"))


def api_raccourci():
    """Crée le raccourci du bureau et du menu (même chose que --raccourci)."""
    if DEMO:
        raise SourceError("Le raccourci n'est pas disponible en mode démo.")
    crees = raccourci.creer()
    LOG.info("Raccourci créé : %s", ", ".join(crees))
    return {"ok": True, "crees": crees}


# Quel cache vider quand un réglage change.
CACHE_OF = {"ADE_ICAL_URL": ("ade:",), "CACHE_PLANNING": ("ade:",), "COURS_MASQUES": ("res", "assign"),
            "CACHE_MOODLE": ("res", "assign"), "MAIL_ADRESSE": ("mail",), "CACHE_MAILS": ("mail",),
            "CACHE_NOTES": ("notes:",)}


def api_settings(payload):
    if "CALENDAR_KEY" in payload:   # la clé du .ics n'est créée que par le serveur (/api/calendar/key)
        raise settings.ReglageInvalide("Réglage inconnu : CALENDAR_KEY.")
    if "ETABLISSEMENT" in payload:  # le lien ADE et la session ne valent plus rien après un changement
        raise settings.ReglageInvalide("Pour changer d'établissement, utilise « Tout effacer de cet ordinateur » dans Réglages.")
    noms = settings.enregistrer(payload)
    prefixes = tuple(p for n in noms for p in CACHE_OF.get(n, ()))
    if prefixes:
        cache.clear(*prefixes)
        pannes.oublier("ade", "moodle", "mail", "notes")
    return {"ok": True, "me": api_me({})}


def api_settings_ade(payload):
    """Vérifie un lien ADE collé dans la page (téléchargement d'une semaine) puis l'enregistre."""
    url = str(payload.get("url") or "").strip()
    if not url:
        raise settings.ReglageInvalide("Colle le lien d'export ADE.")
    if "direct/index.jsp" in url:
        raise settings.ReglageInvalide(MSG_CONSULTATION)
    url = settings.valider_lien_ade("ADE_ICAL_URL", url)
    try:
        if DEMO:
            if "anonymous_cal" not in url:
                raise SourceError(MSG_PAS_EDT)
            lundi = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
            count = len(demo.events(lundi, lundi + dt.timedelta(days=6)))
        else:
            count = ade.tester(url)
    except ServiceIndisponible:
        raise                    # panne d'ADE : le lien n'est pas en cause
    except SourceError as e:
        e.status = 422
        raise
    settings.enregistrer({"ADE_ICAL_URL": url})
    cache.clear("ade:")
    pannes.oublier("ade")
    return {"ok": True, "count": count, "ade": settings.masquer_lien(url)}


# ── Export calendrier (.ics) ────────────────────────────────
CALENDAR_PATH = "/api/calendar.ics"


def _calendar_link():
    key = opt("CALENDAR_KEY")
    return f"{CALENDAR_PATH}?k={key}" if key else ""


def api_calendar_key(payload):
    """Crée la clé du lien .ics si elle n'existe pas ; {"nouvelle": true} la remplace (l'ancien lien ne marche plus)."""
    if payload.get("nouvelle") is True or not opt("CALENDAR_KEY"):
        settings.enregistrer({"CALENDAR_KEY": secrets.token_urlsafe(24)})   # 24 octets -> 32 caractères
    return {"ok": True, "lien": _calendar_link()}


def calendar_key_ok(k):
    key = opt("CALENDAR_KEY")
    return bool(key) and isinstance(k, str) and secrets.compare_digest(k.encode(), key.encode())


def calendar_ics():
    """Texte du .ics : DS des 60 prochains jours et devoirs non rendus. Une source en erreur lève SourceError :
    l'agenda abonné garde alors sa version précédente au lieu d'effacer les événements."""
    today = dt.date.today()
    end = today + dt.timedelta(days=calendrier.JOURS)
    if DEMO:
        return calendrier.calendrier(demo.events(today, end), demo.assignments())
    events = []
    if opt("ADE_ICAL_URL"):
        events = cache.get(f"ade:{today}:{end}", opt("CACHE_PLANNING"), lambda: ade.events(today, end))
    if not logged_in():
        raise SourceError("Connecte-toi au dashboard pour exporter les devoirs.")
    devoirs = cache.get("assign", opt("CACHE_MOODLE"), moodle.assignments)
    return calendrier.calendrier(events, devoirs)


HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")


def _subject_config():
    """MATIERES et COULEURS_SECOURS validés (un motif ou une couleur invalide de config.py est ignoré)."""
    matieres = []
    for i, m in enumerate(opt("MATIERES") or []):
        try:
            motif, nom, couleur = m["motif"], m.get("nom", ""), m["couleur"]
            re.compile(motif)
            if not HEX_COLOR.fullmatch(str(couleur)):
                raise ValueError(f"couleur {couleur!r} invalide (format #RRGGBB attendu)")
        except (re.error, ValueError, KeyError, TypeError, AttributeError) as e:
            LOG.warning("[config] MATIERES[%s] ignorée : %s", i, e)
            continue
        matieres.append({"motif": motif, "nom": str(nom), "couleur": couleur.upper()})
    secours = []
    for c in opt("COULEURS_SECOURS") or []:
        if isinstance(c, str) and HEX_COLOR.fullmatch(c):
            secours.append(c)
        else:
            LOG.warning("[config] COULEURS_SECOURS : %r ignorée (format #RRGGBB attendu)", c)
    return matieres, secours or list(DEFAULTS["COULEURS_SECOURS"])


def _prenom():
    if SESSION["prenom"]:
        return SESSION["prenom"]
    site = moodle._site   # déjà chargé : pas d'appel réseau ici
    return (site or {}).get("firstname") or opt("PRENOM") or ("Camille" if DEMO and not DEMO_SETUP else "")


def _origine(nom):
    if nom in settings.tout():
        return "page"
    cfg = settings.config_actuelle()
    return "config" if cfg is not None and hasattr(cfg, nom) else "defaut"


def _settings_publics():
    """Réglages affichés dans la page. Le lien ADE n'y est jamais en entier (il contient un jeton)."""
    login = SESSION["login"]
    return {
        "ade": settings.masquer_lien(opt("ADE_ICAL_URL")),
        "mail": opt("MAIL_ADRESSE"),
        "mailSuggestion": SESSION["mail"] or etablissements.adresse_mail(settings.profil(), login),
        "outlook": DEMO_STATE["mail"] if DEMO else outlook.connected(),
        "coursMasques": opt("COURS_MASQUES"),
        "theme": opt("THEME"),
        "cache": {n: opt(n) for n in ("CACHE_PLANNING", "CACHE_MOODLE", "CACHE_MAILS", "CACHE_NOTES")},
        "port": opt("PORT"),
        "portActuel": PORT_ACTUEL[0],
        "origine": {n: _origine(n) for n in ("ADE_ICAL_URL", "MAIL_ADRESSE", "MATIERES", "COURS_MASQUES", "PORT",
                                              "ETABLISSEMENT")},
        "configPy": settings.config_actuelle() is not None,
        "calendrier": _calendar_link(),
    }


PORT_ACTUEL = [None]


def api_etablissements(_q):
    """Établissements proposés par l'assistant, par université (route publique : informations publiques seulement)."""
    return {"actif": settings.profil()["id"],
            "universites": [{"id": u["id"], "nom": u["nom"],
                             "composantes": [etablissements.public(p) for p in u["composantes"]]}
                            for u in etablissements.universites()]}


def api_me(_q):
    matieres, secours = _subject_config()
    me = {
        "etablissement": etablissements.public(settings.profil()),
        "autresEtablissements": len(etablissements.PROFILS) > 1,
        "matieres": matieres, "couleursSecours": secours, "theme": opt("THEME"),
        "prenom": _prenom(), "demo": DEMO, "loggedIn": logged_in(),
        # Assistant de premier lancement : rien n'est configuré (ni réglages de la page, ni config.py).
        "setup": not logged_in() and not settings.existe() and (DEMO or settings.config_actuelle() is None),
        "login": SESSION["login"] or opt("UNICA_LOGIN"), "moodleUrl": opt("MOODLE_URL"),
        "sources": {
            "moodle": logged_in(),
            "ade": (DEMO and not DEMO_SETUP) or bool(opt("ADE_ICAL_URL")),
            "mail": DEMO_STATE["mail"] if DEMO else outlook.connected(),
            "notes": DEMO or notes.has_password(),
        },
        "mail": mail_address(),
        "mailConnexion": {"direct": DEMO or outlook.loopback_possible(), "thunderbird": outlook.client_est_thunderbird()},
        "application": {"version": __version__, "exe": chemins.gelee(), "raccourci": raccourci.disponible()},
    }
    if logged_in():
        me["settings"] = _settings_publics()
        me["reperes"] = _reperes()
        if _notebook_actif():         # sans identifiant Google, la page ne voit rien
            me["notebook"] = {"connecte": google.connecte(), "commun": google.commun(),     # jamais l'identifiant
                              **({"expire": True} if google.expire() else {})}
    return me


def _empreinte(*morceaux):
    return hashlib.sha256("\0".join(morceaux).encode()).hexdigest()[:16]


def _reperes():
    """De qui et de quoi vient l'état gardé dans le navigateur (« Depuis ta dernière visite ») : des empreintes, jamais
    l'identifiant ni le lien ADE. Si l'une change, la page repart d'une première visite."""
    if DEMO:
        return demo.reperes(DEMO_SETUP)
    login = (SESSION["login"] or opt("UNICA_LOGIN") or "").strip().lower()
    return {"compte": _empreinte(settings.profil()["id"], login),
            "ade": _empreinte(sans_dates(opt("ADE_ICAL_URL") or "")),
            "filtre": _empreinte(*sorted(opt("COURS_MASQUES") or []))}


def _date(q, key, default):
    try:
        return dt.date.fromisoformat(q.get(key, [""])[0])
    except ValueError:
        return default


def api_planning(q, force):
    today = dt.date.today()
    start = _date(q, "start", today)
    end = _date(q, "end", start + dt.timedelta(days=6))
    if (end - start).days > 62:
        raise SourceError("Période trop longue (2 mois maximum).")
    if DEMO_SETUP and not opt("ADE_ICAL_URL"):
        raise SourceError(ADE_NOT_SET)
    source = demo if DEMO else ade
    return pannes.charger(cache, "ade", f"ade:{start}:{end}", opt("CACHE_PLANNING"),
                          lambda: source.events(start, end), force, "events",
                          lambda: pannes.periode_gardee(cache, start, end))


def api_resources(_q, force):
    return pannes.charger(cache, "moodle", "res", opt("CACHE_MOODLE"),
                          demo.resources if DEMO else moodle.resources, force, "courses")


def api_assignments(_q, force):
    return pannes.charger(cache, "moodle", "assign", opt("CACHE_MOODLE"),
                          demo.assignments if DEMO else moodle.assignments, force, "assignments")


def api_mails(_q, force):
    if DEMO and not DEMO_STATE["mail"]:
        raise SourceError("NOT_CONNECTED")
    return pannes.charger(cache, "mail", "mail", opt("CACHE_MAILS"),
                          demo.mails if DEMO else outlook.messages, force)


def api_notes(q, force):
    sid = q.get("semestre", [""])[0]
    if sid and not sid.isdigit():
        raise SourceError("Semestre invalide.")
    sid = int(sid) if sid else None
    return pannes.charger(cache, "notes", f"notes:{sid}", opt("CACHE_NOTES"),
                          lambda: demo.notes(sid) if DEMO else notes.donnees(sid), force)


def api_notes_login(payload):
    """Après une relance avec « Se souvenir de moi », il n'y a plus de mot de passe en mémoire."""
    pw = payload.get("password") or ""
    if not pw:
        raise SourceError("Entre ton mot de passe.")
    notes.login(SESSION["login"], pw)
    cache.expirer("notes:")
    pannes.oublier("notes")
    return {"ok": True}


def api_mail_auth_url(q, _force):
    """Adresse à ouvrir. ?collage=1 : la méthode de secours, où l'on recopie l'adresse à la main."""
    port = None if q.get("collage", [""])[0] == "1" else PORT_ACTUEL[0]
    if DEMO:   # jamais de vraie page Microsoft en démo : le « retour » revient directement à l'appli
        if not port:
            return {"url": "about:blank"}
        DEMO_STATE["oauth"] = secrets.token_urlsafe(12)
        return {"url": f"http://localhost:{port}/?code=demo&state={DEMO_STATE['oauth']}"}
    return {"url": outlook.auth_url(port)}


def retour_outlook(adresse):
    """Microsoft renvoie vers « / » avec code et state. Renvoie « ok » ou une clé de outlook.REFUS."""
    if not logged_in():
        return "session"
    try:
        if DEMO:
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(adresse).query))
            if not DEMO_STATE.get("oauth") or q.get("state") != DEMO_STATE["oauth"]:
                return "expire"
            DEMO_STATE["oauth"] = None
            if "error" in q:
                return classer_refus(q["error"], q.get("error_description"))
            DEMO_STATE["mail"] = True
        else:
            outlook.finish_auth(adresse)
    except RefusOutlook as e:
        return e.refus
    except Exception as e:  # noqa: BLE001 — réseau coupé, disque plein… : la page le dit, le journal garde le détail
        LOG.warning("[outlook] connexion impossible : %s", e)
        return "echec"
    cache.clear("mail")
    pannes.oublier("mail")
    return "ok"


def api_mail_finish(payload):
    url = str(payload.get("url") or "")
    if DEMO:
        if "code=" not in url:
            raise SourceError("Adresse collée incorrecte : copie toute l'adresse de l'onglet (https://localhost/?code=…)")
        DEMO_STATE["mail"] = True
    else:
        outlook.finish_auth(url)
    cache.clear("mail")
    pannes.oublier("mail")
    return {"ok": True}


def api_mail_disconnect(_payload):
    if DEMO:
        DEMO_STATE["mail"] = False
    else:
        outlook.disconnect()
    cache.clear("mail")
    pannes.oublier("mail")
    return {"ok": True}


# ── Gemini Notebook ─────────────────────────────────────────
def _google_disponible():
    """Jamais en démo : elle ne contacte personne, même si tu as un identifiant Google."""
    return not DEMO and google.disponible()


def _notebook_actif():
    """Identifiant Google enregistré, ou le faux client de la démo."""
    return MODE_NOTEBOOK or _google_disponible()


def _exiger_google():
    if not _notebook_actif():
        err = SourceError("Gemini Notebook n'est pas configuré.")
        err.status = 404
        raise err


def retour_notebook(adresse):
    """Google renvoie vers « / » avec un state qui commence par « nb. ». Renvoie « ok » ou une clé de notebook_api.REFUS."""
    if not logged_in():
        return "session"
    try:
        _exiger_google()
        google.finir(adresse)
    except RefusGoogle as e:
        return e.refus
    except Exception as e:  # noqa: BLE001 — réseau coupé, disque plein… : la page le dit, le journal garde le détail
        LOG.warning("[notebook] connexion impossible : %s", e)
        return "echec"
    return "ok"


def api_notebook_connexion(_payload):
    _exiger_google()
    return {"url": google.auth_url(PORT_ACTUEL[0])}


def api_notebook_deconnexion(_payload):
    _exiger_google()
    notebooks.couper("deconnecte")
    return {"ok": True, "revoque": google.deconnecter()}


def _compte():
    """Empreinte du compte connecté : le suivi des notebooks est rangé par compte."""
    return _reperes()["compte"]


def _cours_demande(valeur):
    """Identifiant de cours venu de la page ; None (cours inconnu) si ce n'en est pas un."""
    if isinstance(valeur, str) and valeur.isascii() and valeur.isdigit():
        return int(valeur)
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) else None


def api_notebook_cours(q, _force):
    _exiger_google()
    return notebooks.etat_cours(_cours_demande(q.get("id", [""])[0]), q.get("verifier", ["0"])[0] == "1")


def api_notebook_matieres(_q, _force):
    _exiger_google()
    return notebooks.matieres()


def api_notebook_envoi(_q, _force):
    _exiger_google()
    return {"envoi": notebooks.envoi()}


def api_notebook_envoyer(payload):
    """`auto` : l'envoi automatique, dont le serveur choisit les documents (envoi null s'il n'y a rien à faire)."""
    _exiger_google()
    cours = _cours_demande(payload.get("cours"))
    if payload.get("auto") is True:
        return {"envoi": notebooks.envoyer_auto(cours)}
    return {"envoi": notebooks.envoyer(cours, payload.get("cles"))}


def api_notebook_annuler(_payload):
    _exiger_google()
    notebooks.annuler()
    return {"ok": True}


def api_notebook_oublier(payload):
    _exiger_google()
    notebooks.oublier(_cours_demande(payload.get("cours")))
    return {"ok": True}


def api_notebook_auto(payload):
    _exiger_google()
    notebooks.auto(_cours_demande(payload.get("cours")), payload.get("actif"))
    return {"ok": True}


def api_notebook_demo_expirer(_q, _force):
    """--commun seulement, à ouvrir à la main : la connexion à Google tombe, comme quand Google retire l'accès."""
    google.expirer()
    return {"ok": True}


def api_notebook_demo_supprimer(_q, _force):
    """Démo seulement, à ouvrir à la main : voir ce que fait l'appli quand un notebook a disparu."""
    google.supprimer_tout()
    return {"message": "Notebooks de démo supprimés. Reviens sur l'onglet d'Amphi Buddy."}


# POST qui exigent une session connectée (en plus des contrôles Host et Origin).
POST_ROUTES = {
    "/api/notes/login": lambda p: api_notes_login(p),
    "/api/mail/finish": api_mail_finish,
    "/api/mail/disconnect": api_mail_disconnect,
    "/api/settings": api_settings,
    "/api/settings/ade": api_settings_ade,
    "/api/reset": api_reset,
    "/api/calendar/key": api_calendar_key,
    "/api/reviser": api_reviser,
    "/api/reviser/ouvrir": api_reviser_ouvrir,
    "/api/notebook/connexion": api_notebook_connexion,
    "/api/notebook/deconnexion": api_notebook_deconnexion,
    "/api/notebook/envoyer": api_notebook_envoyer,
    "/api/notebook/annuler": api_notebook_annuler,
    "/api/notebook/oublier": api_notebook_oublier,
    "/api/notebook/auto": api_notebook_auto,
}

ROUTES = {
    "/api/mail/auth-url": api_mail_auth_url,
    "/api/notes": api_notes,
    "/api/planning": api_planning,
    "/api/resources": api_resources,
    "/api/assignments": api_assignments,
    "/api/mails": api_mails,
    "/api/notebook/cours": api_notebook_cours,
    "/api/notebook/matieres": api_notebook_matieres,
    "/api/notebook/envoi": api_notebook_envoi,
}
if MODE_NOTEBOOK:
    ROUTES["/api/notebook/demo/supprimer"] = api_notebook_demo_supprimer
if MODE_COMMUN:
    ROUTES["/api/notebook/demo/expirer"] = api_notebook_demo_expirer


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    # Windows : SO_REUSEADDR y laisse deux serveurs écouter le même port (le second reçoit des connexions de l'autre).
    # Sans lui, un second lancement échoue proprement et détecte l'instance déjà là. Linux et macOS en ont besoin
    # pour relancer tout de suite après un arrêt.
    allow_reuse_address = os.name != "nt"

    def __init__(self, *args, **kwargs):
        self.garde = appli.Garde()
        super().__init__(*args, **kwargs)

    def server_bind(self):
        # HTTPServer.server_bind appelle socket.getfqdn() (DNS inverse) avant d'écouter : sous macOS il peut bloquer le
        # démarrage des dizaines de secondes. Le nom ne nous sert à rien, on garde l'adresse.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        LOG.error("Erreur pendant une requête", exc_info=True)


# POST réservés à la page elle-même : l'en-tête Origin est obligatoire (voir do_POST).
POST_ORIGINE_OBLIGATOIRE = ("/api/quit", "/api/raccourci")
# Même exigence, plus la session et un corps JSON : ces routes écrivent des fichiers, ouvrent un dossier ou touchent au
# compte Google.
POST_ORIGINE_ET_SESSION = ("/api/reviser", "/api/reviser/ouvrir", "/api/notebook/connexion", "/api/notebook/deconnexion",
                           "/api/notebook/envoyer", "/api/notebook/annuler", "/api/notebook/oublier", "/api/notebook/auto")


class NavigateurParti(BaseException):
    """Le navigateur a coupé pendant qu'on lui répondait. BaseException : les « except Exception » des routes ne la
    prennent ni pour une panne (journal) ni pour une erreur à lui renvoyer."""


class VersNavigateur:
    """Le flux de réponse : seules ses coupures à lui deviennent NavigateurParti, pas celles de Moodle ou des notes."""

    def __init__(self, flux):
        self._flux = flux

    def write(self, octets):
        try:
            return self._flux.write(octets)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError) as e:
            raise NavigateurParti() from e

    def __getattr__(self, nom):
        return getattr(self._flux, nom)


class Handler(BaseHTTPRequestHandler):
    server_version = "amphi-buddy"

    def setup(self):
        super().setup()
        self.wfile = VersNavigateur(self.wfile)

    def handle(self):
        try:
            super().handle()
        except NavigateurParti:
            self.close_connection = True

    def log_message(self, fmt, *args):
        if "--verbose" in sys.argv:
            LOG.info("%s %s", self.address_string(), fmt % args)   # masquer() retire clés et jetons des adresses

    # Le serveur n'accepte que les requêtes venant de ta machine.
    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _json(self, data, status=200, fermer=False):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if fermer:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def _error(self, e):
        msg = str(e)
        if msg == "SESSION_EXPIRED":
            SESSION["ok"] = False
            return self._json({"error": "Ta session a expiré. Reconnecte-toi.", "code": "login_required"}, 401)
        if msg == DENIED:
            return self._json({"error": msg, "code": "depot_refuse"}, 403)
        if msg == "NOTES_LOGIN_REQUIRED":
            return self._json({"error": "Entre ton mot de passe pour afficher tes notes.", "code": "notes_login_required"}, 401)
        if msg == ADE_NOT_SET:
            return self._json({"error": "Emploi du temps pas encore configuré.", "code": "ade_not_set"}, 409)
        if msg == "NOT_CONNECTED":
            return self._json({"error": "Outlook n'est pas connecté.", "code": "mail_not_connected"}, 401)
        if isinstance(e, NonConnecte):
            return self._json({"error": msg, "code": "notebook_expired" if isinstance(e, Expiree) else "notebook_not_connected"}, 401)
        if isinstance(e, ServiceIndisponible):
            LOG.warning("%s", msg)
            return self._json({"error": msg, "code": "service_indisponible"}, e.status)
        if not isinstance(e, SourceError):
            LOG.error("Erreur inattendue dans %s", urllib.parse.urlsplit(self.path).path, exc_info=e)
            msg = f"Erreur inattendue. Actualise la page ; si ça continue, quitte puis relance Amphi Buddy. (détail : {e})"
        self._json({"error": msg}, getattr(e, "status", 502))

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        url = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(url.query)
        force = q.get("refresh", ["0"])[0] == "1"
        if url.path == appli.PING:      # publique : la deuxième instance s'en sert pour savoir qui occupe le port
            return self._json(appli.ping())
        if url.path == CALENDAR_PATH:   # lu par un agenda, sans session : la clé suffit
            return self._calendar(q)
        if url.path == "/" and "state" in q and ("code" in q or "error" in q):   # retour de Google ou de Microsoft
            if q["state"][0].startswith(notebook_api.PREFIXE_STATE):
                return self._rediriger(f"/?notebook={retour_notebook(self.path)}#/reglages")
            return self._rediriger(f"/?outlook={retour_outlook(self.path)}#/mails")
        if url.path == "/api/mail/retour":   # publique : textes fixes, lisibles même si la session a expiré
            return self._json({"message": REFUS.get(q.get("code", [""])[0], REFUS["echec"])})
        if url.path == "/api/notebook/retour":   # idem
            textes = notebook_api.REFUS
            return self._json({"message": textes.get(q.get("code", [""])[0], textes["echec"])})
        depot_get = re.fullmatch(r"/api/assignments/(\d+)/depot", url.path)
        if (url.path in ROUTES or depot_get or url.path in ("/api/file", "/api/notes/pdf")) and not logged_in():
            return self._json({"error": "Connecte-toi d'abord.", "code": "login_required"}, 401)
        try:
            if url.path == "/api/me":
                return self._json(api_me(q))
            if url.path == "/api/etablissements":   # publique : l'assistant la lit avant toute connexion
                return self._json(api_etablissements(q))
            if url.path in ROUTES:
                return self._json(ROUTES[url.path](q, force))
            if depot_get:
                aid = int(depot_get.group(1))
                if DEMO:
                    pannes.simuler("moodle")
                return self._json(demo.depot_state(aid) if DEMO else moodle.depot_state(aid))
            if url.path == "/api/file":
                return self._file(q.get("u", [""])[0])
            if url.path == "/api/notes/pdf":
                return self._notes_pdf(q.get("semestre", [""])[0])
        except Exception as e:  # noqa: BLE001
            return self._error(e)
        return self._static(url.path)

    def _refuser(self):
        """403 après avoir vidé le corps reçu : sinon Windows coupe la connexion avant que la page ait lu la réponse."""
        try:
            self._read_body(65536)
        except Exception:  # noqa: BLE001
            self.close_connection = True
        self.send_error(403)

    def do_POST(self):
        if not self._host_ok():
            return self._refuser()
        origin = self.headers.get("Origin", "")
        if origin and urllib.parse.urlsplit(origin).hostname not in ("127.0.0.1", "localhost"):
            return self._refuser()
        if self.path in POST_ORIGINE_OBLIGATOIRE:
            return self._post_page_seule()
        if self.path in POST_ORIGINE_ET_SESSION and not appli.origine_locale(origin, self.server.server_address[1]):
            return self._refuser()
        depot_post = re.fullmatch(r"/api/assignments/(\d+)/(draft|submit|delete-file)", self.path)
        if depot_post:
            return self._depot_post(int(depot_post.group(1)), depot_post.group(2))
        try:
            try:
                payload = json.loads(self._read_body(1048576) or b"{}")
            except ValueError:
                raise settings.ReglageInvalide("JSON illisible.")
            if not isinstance(payload, dict):
                raise settings.ReglageInvalide("Objet JSON attendu.")
            if self.path == "/api/login":
                return self._json(api_login(payload))
            if self.path == "/api/logout":
                return self._json(api_logout())
            if self.path not in POST_ROUTES:
                return self.send_error(404)
            if not logged_in():
                return self._json({"error": "Connecte-toi d'abord.", "code": "login_required"}, 401)
            return self._json(POST_ROUTES[self.path](payload))
        except Exception as e:  # noqa: BLE001
            return self._error(e)

    def _post_page_seule(self):
        """Arrêter l'appli ou créer un raccourci : réservé à la page d'Amphi Buddy. Contrairement aux autres POST, une
        requête sans Origin est refusée (un script ou un autre site ne doit pas pouvoir arrêter l'appli), et l'Origin doit
        être celle de notre page (hôte local ET notre port). Pas de connexion exigée : on peut quitter depuis l'écran de
        connexion."""
        if not appli.origine_locale(self.headers.get("Origin", ""), self.server.server_address[1]):
            return self._refuser()
        try:
            self._read_body(65536)               # corps vidé : la réponse part proprement avant l'arrêt
            if self.path == "/api/raccourci":
                return self._json(api_raccourci())
            if not self.server.garde.demander_arret():
                LOG.info("Arrêt refusé : un dépôt de devoir est en cours.")
                return self._json({"error": "Un dépôt de devoir est en cours : attends qu'il soit fini pour quitter Amphi Buddy.",
                                   "code": appli.DEPOT_EN_COURS}, 409)
            LOG.info("Arrêt demandé.")
            try:
                self._json({"ok": True}, fermer=True)
            finally:       # même si la réponse ne part pas : l'arrêt est décidé, les dépôts sont déjà refusés
                threading.Timer(0.3, self.server.shutdown).start()   # shutdown() attend la fin de la boucle : jamais dans ce fil
        except Exception as e:  # noqa: BLE001
            return self._error(e)

    def _read_body(self, limit):
        """Lit le corps en flux, en mémoire (jamais sur le disque), sans dépasser la limite annoncée."""
        length = int(self.headers.get("Content-Length") or 0)
        if length > limit:
            # Vide le corps reçu (sans le garder) pour que le navigateur lise la réponse au lieu d'une coupure.
            cap = opt("UPLOAD_MAX") + 1048576
            if length <= cap:
                left = length
                while left > 0:
                    chunk = self.rfile.read(min(65536, left))
                    if not chunk:
                        break
                    left -= len(chunk)
            else:
                self.close_connection = True
            err = SourceError(f"Envoi trop gros ({length // 1048576} Mo) : la limite est de {max(1, limit // 1048576)} Mo.")
            err.status = 413
            raise err
        chunks, left = [], length
        while left > 0:
            chunk = self.rfile.read(min(65536, left))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
            if DEMO:
                time.sleep(0.01)   # démo : laisse voir la barre de progression
        return b"".join(chunks)

    def _depot_post(self, aid, action):
        """Un dépôt compte comme « en cours » de la lecture du corps à la réponse : l'instance ne s'arrête pas entre les deux."""
        if not self.server.garde.commencer_depot():
            try:
                self._read_body(65536)           # corps vidé, sinon Windows coupe avant que la page ait lu la réponse
            except Exception:  # noqa: BLE001
                self.close_connection = True
            return self._json({"error": "Amphi Buddy est en train de s'arrêter : rien n'a été envoyé. Relance-le, puis recommence."}, 503)
        try:
            return self._traiter_depot(aid, action)
        finally:
            self.server.garde.finir_depot()

    def _traiter_depot(self, aid, action):
        envoi = False       # vrai dès qu'une écriture sur Moodle a commencé
        try:
            if not logged_in():
                return self._json({"error": "Connecte-toi d'abord.", "code": "login_required"}, 401)
            upload_max = opt("UPLOAD_MAX")
            if DEMO:
                pannes.simuler("moodle")
            if action == "draft":
                state = demo.depot_state(aid) if DEMO else moodle.depot_state(aid)
                depot = state["depot"]
                limit = upload_max
                if depot["taille_max"]:
                    limit = min(limit, depot["taille_max"] * max(1, depot["max_fichiers"]) + 65536)
                fields, files = parse_multipart(self._read_body(limit), self.headers.get("Content-Type", ""))
                fichiers = [(nom, data) for _, nom, data in files]
                garder = fields.get("garder_existants", "1") != "0"
                verifier_envoi(depot, [(n, len(d)) for n, d in fichiers], garder, upload_max)
                if not depot["remise_requise"]:   # le dépôt vaut remise : même exigences que « submit »
                    if fields.get("verifie") != "1":
                        raise SourceError("Confirmation manquante : coche « J'ai vérifié les fichiers que je rends ».")
                    if depot["declaration"] and fields.get("declaration") != "1":
                        raise SourceError("Tu dois accepter la déclaration du devoir pour le rendre.")
                envoi = True
                if DEMO:
                    result = demo.save_draft(aid, fichiers, garder, upload_max, state)
                else:
                    result = moodle.save_draft(aid, fichiers, garder, upload_max, state)
            else:
                payload = json.loads(self._read_body(65536) or b"{}")
                if action == "submit":
                    if payload.get("verifie") is not True:
                        raise SourceError("Confirmation manquante : coche « J'ai vérifié les fichiers que je rends ».")
                    decl = payload.get("declaration") is True
                    envoi = True
                    result = demo.submit(aid, decl) if DEMO else moodle.submit(aid, decl)
                else:
                    nom = str(payload.get("nom") or "")
                    envoi = True
                    result = demo.delete_file(aid, nom) if DEMO else moodle.delete_file(aid, nom)
            cache.expirer("assign", "res")
            return self._json(result)
        except ServiceIndisponible as e:
            if envoi:       # on ne sait pas ce que Moodle a reçu
                conseil = "Vérifie la page Moodle du devoir avant de recommencer."
                if conseil not in str(e):
                    e.args = (f"{e} {conseil}",)
                cache.expirer("assign", "res")
            return self._error(e)
        except Exception as e:  # noqa: BLE001
            return self._error(e)

    def _rediriger(self, adresse):
        self.send_response(303)
        self.send_header("Location", adresse)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _calendar(self, q):
        if not calendar_key_ok(q.get("k", [""])[0]):
            return self.send_error(404)
        try:
            body = calendar_ics().encode("utf-8")
        except Exception as e:  # noqa: BLE001
            if not isinstance(e, SourceError):
                LOG.error("Erreur inattendue dans le calendrier .ics", exc_info=e)
            return self.send_error(503, "Calendrier indisponible")
        self.send_response(200)
        self.send_header("Content-Type", "text/calendar; charset=utf-8")
        mode = "attachment" if q.get("download", [""])[0] == "1" else "inline"
        self.send_header("Content-Disposition", f'{mode}; filename="amphi-buddy.ics"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _notes_pdf(self, sid):
        if DEMO:
            raise SourceError("Le relevé PDF officiel n'est pas disponible en mode démo.")
        if not sid.isdigit():
            raise SourceError("Semestre invalide.")
        body = notes.pdf(int(sid))
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Disposition", f'attachment; filename="releve-notes-{sid}.pdf"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, fileurl):
        if DEMO and fileurl.startswith("demo://"):
            body, ctype = demo.file_bytes(fileurl)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        url = moodle.file_url(fileurl)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            reponse = urllib.request.urlopen(req, timeout=60)
        except urllib.error.HTTPError as e:
            if statut_en_panne(e.code):
                raise ServiceIndisponible("Moodle", f"erreur {e.code}")
            raise
        except ERREURS_RESEAU as e:
            raise ServiceIndisponible("Moodle", raison_reseau(e))
        with reponse as r:
            self.send_response(200)
            for h in ("Content-Type", "Content-Length", "Content-Disposition"):
                if r.headers.get(h):
                    self.send_header(h, r.headers[h])
            self.end_headers()
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.normpath(os.path.join(WEB_DIR, path.lstrip("/")))
        if os.path.commonpath([full, WEB_DIR]) != WEB_DIR or not os.path.isfile(full):
            return self.send_error(404)
        # Types fixés ici : le registre de Windows associe parfois .js à text/plain, et un navigateur
        # refuse alors de charger les modules ES (web/js/**).
        ext = os.path.splitext(full)[1].lower()
        ctype = STATIC_TYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


def _port_argument():
    """--port 9000 (ou --port=9000) : passe avant le réglage, pour ce lancement seulement."""
    for i, a in enumerate(sys.argv):
        v = a.split("=", 1)[1] if a.startswith("--port=") else sys.argv[i + 1] if a == "--port" and i + 1 < len(sys.argv) else None
        if v is not None:
            if not v.isdigit() or not 1024 <= int(v) <= 65535:
                _fatal("--port : un nombre entre 1024 et 65535 est attendu.")
            return int(v)
    return None


def _port_occupe(port, detail=None):
    """Le port est pris par un autre programme (pas par une instance d'Amphi Buddy) : on le dit, sans console non plus."""
    _fatal(f"Le port {port} est utilisé par un autre programme, Amphi Buddy ne peut pas s'y installer.\n"
           f"Ferme ce programme, ou choisis un autre port : lance Amphi Buddy avec l'option --port 9000, "
           f"ou écris PORT = 9000 dans le fichier config.py (dossier : {chemins.dossier_config()}).",
           str(detail or ""))


def _ouvrir_instance_existante(port):
    """Une autre instance d'Amphi Buddy tourne déjà sur ce port : on ouvre sa page et on s'arrête proprement."""
    url = f"http://localhost:{port}/"
    LOG.info("Amphi Buddy tourne déjà sur le port %s : ouverture de %s.", port, url)
    print(f"\n  Amphi Buddy tourne déjà : {url}\n")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)


ATTENTE_ARRET = 10      # secondes laissées à une ancienne instance pour rendre le port


def _remplacer_instance(port, delai=ATTENTE_ARRET):
    """Une instance d'Amphi Buddy lancée avec un autre code occupe le port : on lui demande de s'arrêter, puis on prend sa
    place. Jamais d'arrêt forcé. Retourne le serveur, ou None si un autre lancement a pris la place entre-temps."""
    fin = time.monotonic() + delai
    LOG.info("Une autre version d'Amphi Buddy tourne sur le port %s : on lui demande de s'arrêter.", port)
    print("\n  Une autre version d'Amphi Buddy tourne déjà : elle s'arrête et celle-ci la remplace.")
    reponse = appli.demander_arret(port, min(5, delai))
    if reponse == "depot":
        _fatal("Un dépôt de devoir est en cours dans l'Amphi Buddy déjà ouvert : il n'a pas été interrompu.\n"
               "Attends qu'il soit fini, puis relance Amphi Buddy.")
    prochain = time.monotonic() + 1
    while reponse == "ok":
        try:
            return Serveur(("127.0.0.1", port), Handler)      # essayer de prendre le port est le seul test sûr et rapide
        except OSError:
            if time.monotonic() >= fin:
                break
        if time.monotonic() >= prochain:                      # deux relances à la fois : l'autre a peut-être déjà la place
            if (appli.identifier(port, 0.5) or {}).get("empreinte") == appli.EMPREINTE:
                _ouvrir_instance_existante(port)
                return None
            prochain = time.monotonic() + 1
        time.sleep(0.1)
    _fatal(f"Une autre version d'Amphi Buddy tourne encore sur le port {port} et ne s'est pas arrêtée.\n"
           f"Ouvre http://localhost:{port}/#/reglages, clique sur « Quitter Amphi Buddy » dans les Réglages, puis relance Amphi Buddy.")


def _prendre_le_port(port):
    """Une seule instance. Retourne le serveur, ou None si une instance du même code tourne déjà (sa page est ouverte).
    On essaie d'abord de prendre le port (réponse immédiate, sans ping qui, sous Windows, met ~2 s à constater qu'un port est
    libre). S'il est pris, /api/ping dit si c'est une instance d'Amphi Buddy (même code : on l'ouvre ; autre code : on la
    remplace) ou un autre programme (on n'y touche pas)."""
    fin = None
    while True:
        try:
            return Serveur(("127.0.0.1", port), Handler)
        except OSError as e:
            if fin is not None and time.monotonic() >= fin:
                _port_occupe(port, e)
        existante = appli.identifier(port, delai=3)
        if existante:
            break
        fin = fin or time.monotonic() + 1      # une instance qui se ferme tient encore le port un instant sans répondre
        time.sleep(0.2)
    if DEMO:
        _fatal(f"Amphi Buddy tourne déjà sur le port {port} : lance la démo sur un autre port (--demo --port 8790).")
    if existante.get("empreinte") == appli.EMPREINTE:
        if "--google-commun" in sys.argv:       # sinon l'option serait ignorée sans rien dire
            _fatal("Amphi Buddy tourne déjà : quitte-le, puis relance avec --google-commun.")
        _ouvrir_instance_existante(port)
        return None
    return _remplacer_instance(port)


def _attendre_les_depots(garde):
    """Ctrl+C : un dépôt en cours va au bout avant l'arrêt (attente par petits bouts : Windows n'interrompt pas les longues)."""
    dit = False
    while True:
        try:
            if garde.fermer(0.2):
                return
            if not dit:
                dit = True
                LOG.info("Arrêt demandé pendant un dépôt : on attend sa fin.")
                print("\n  Un dépôt de devoir est en cours : Amphi Buddy s'arrêtera dès qu'il sera fini.")
        except KeyboardInterrupt:
            dit = False


def _fermer(httpd):
    """Rend le port en dernier : une nouvelle instance l'attend peut-être, et la session doit déjà être oubliée (ou gardée)
    quand elle démarre, sinon on effacerait la sienne."""
    if not DEMO:
        forget_unless_remembered()
        atexit.unregister(forget_unless_remembered)
    httpd.server_close()


def main():
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    mimetypes.add_type("font/woff2", ".woff2")
    try:
        demo.INTERDITS.update(demo.lire_interdits(sys.argv))
    except ValueError:
        _fatal("--interdit : envoi, brouillon ou remise ; par exemple --demo --interdit remise.")
    if demo.INTERDITS and not DEMO:
        _fatal("--interdit ne sert qu'avec --demo.")
    if "--notebook" in sys.argv and not DEMO:
        _fatal("--notebook ne sert qu'avec --demo.")
    if "--commun" in sys.argv and not MODE_COMMUN:
        _fatal("--commun ne sert qu'avec --demo --notebook.")
    if "--google-commun" in sys.argv:       # gardé en mémoire ; ni le chemin ni les valeurs ne sont journalisés
        if DEMO:
            _fatal("--google-commun ne marche pas en démo : elle ne contacte jamais Google.")
        suite = sys.argv[sys.argv.index("--google-commun") + 1:]
        try:
            notebook_api.utiliser_commun(suite[0] if suite else "")
        except SourceError as e:
            _fatal(str(e))
    if CHECK_MOODLE:
        if sys.stdout is None:
            _fatal("--check-moodle s'affiche dans un terminal : lance-le avec les sources (python3 dashboard.py --check-moodle).")
        sys.exit(diagnostic.lancer(demo.capacites() if DEMO else None))
    if "--client-google" in sys.argv:
        if DEMO:
            _fatal("--client-google ne marche pas en démo : la démo n'écrit rien chez toi.")
        suite = sys.argv[sys.argv.index("--client-google") + 1:]
        try:
            notebook_api.enregistrer_client(suite[0] if suite else "")
        except SourceError as e:
            _fatal(str(e))
        LOG.info("Identifiant du projet Google enregistré.")
        print("\n  Identifiant enregistré. Tu peux supprimer le fichier téléchargé.\n")
        return
    if "--raccourci" in sys.argv:
        try:
            crees = raccourci.creer()
        except SourceError as e:
            _fatal(f"Raccourci impossible : {e}")
        LOG.info("Raccourci créé : %s", ", ".join(crees))
        print("\n  Raccourci créé :\n  " + "\n  ".join(crees) + "\n")
        return
    if settings.config_actuelle() is not None:
        LOG.warning("[config] config.py lu : ses options servent quand la page ne les règle pas.")
    port = _port_argument() or opt("PORT")
    try:
        demandees = lire_pannes(sys.argv)
    except ValueError:
        _fatal("--panne : un service parmi notes, moodle, ade, mail ; par exemple --panne notes ou --panne notes:20.")
    if demandees and not DEMO:
        _fatal("--panne ne sert qu'avec --demo.")
    PANNES_DEMO.update(demandees)
    # Avant init_session(), qui efface des fichiers de session : un deuxième lancement ne doit jamais y toucher chez
    # l'instance qui tourne.
    httpd = _prendre_le_port(port)
    if httpd is None:
        return
    if not DEMO:
        init_session()
        atexit.register(forget_unless_remembered)
    PORT_ACTUEL[0] = port
    url = f"http://localhost:{port}/"
    LOG.info("Serveur démarré sur %s%s", url, " (démo)" if DEMO else "")
    print(f"\n  Amphi Buddy {'(mode démo) ' if DEMO else ''}: {url}")
    print("  Laisse cette fenêtre ouverte pendant que tu utilises le dashboard. Ctrl+C pour arrêter.\n")
    if opt("OUVRIR_NAVIGATEUR") and "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        _attendre_les_depots(httpd.garde)
    finally:
        _fermer(httpd)
    LOG.info("Arrêté.")
    print("\n  Arrêté.")


if LANCE_A_LA_MAIN:
    try:
        main()
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 — jamais « rien ne se passe » : l'erreur est dite, même sans console
        _fatal("Amphi Buddy s'est arrêté à cause d'une erreur inattendue.", traceback.format_exc())
