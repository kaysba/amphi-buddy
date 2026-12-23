"""Où sont les fichiers : ceux embarqués avec l'application, et ceux de l'utilisateur.

- Fichiers embarqués (web/, sources/profils/, assets/) : un seul point d'entrée, ressource(). Dans l'exe PyInstaller ils sont
  dans sys._MEIPASS, sinon à la racine du dépôt.
- Dossier de données (réglages, jetons, journal) : le même en mode sources et en mode exe, hors du dépôt et hors du dossier
  temporaire de l'exe, pour que rien ne se perde d'un lancement à l'autre :
    Windows  %APPDATA%\\Amphi Buddy
    macOS    ~/Library/Application Support/Amphi Buddy
    Linux    $XDG_DATA_HOME/amphi-buddy, sinon ~/.local/share/amphi-buddy
  La variable d'environnement AMPHI_BUDDY_DATA le remplace (développement, tests).
- config.py : à côté de dashboard.py en mode sources, dans le dossier de données en mode exe.

Ce module ne crée rien à l'import : le dossier est créé au démarrage (preparer), jamais pendant les tests.
"""
import atexit
import os
import shutil
import ssl
import sys
import tempfile

NOM = "Amphi Buddy"
SLUG = "amphi-buddy"
VARIABLE = "AMPHI_BUDDY_DATA"
ANCIEN_DOSSIER = ".cache"      # avant : à côté du code


def gelee():
    """Vrai dans l'exe construit par PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def racine():
    """Dossier qui contient web/, sources/profils/ et assets/."""
    if gelee():
        return getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ressource(*parties):
    """Chemin d'un fichier embarqué, ex. ressource("web", "index.html"). Seul endroit qui connaît le mode exe."""
    return os.path.join(racine(), *parties)


def code_python(dossier=None):
    """Les fichiers Python de l'application en mode sources (dashboard.py et sources/), en chemins relatifs, triés."""
    dossier = dossier or racine()
    noms = ["dashboard.py"]
    for parent, _, fichiers in os.walk(os.path.join(dossier, "sources")):
        noms += [os.path.relpath(os.path.join(parent, f), dossier).replace(os.sep, "/") for f in fichiers if f.endswith(".py")]
    return sorted(noms)


def certificats_embarques(plateforme=None):
    """Au démarrage, avant toute connexion : donne à l'exe une liste d'autorités s'il n'en trouve pas.

    Sous macOS, Python ne lit pas le trousseau du système et cherche un fichier là où il a été compilé, absent d'un Mac
    ordinaire : toute connexion sécurisée serait refusée. L'exe embarque celui de certifi (amphi-buddy.spec). Windows a son
    propre magasin. SSL_CERT_FILE est lu par ssl.create_default_context(), donc par urllib comme par imaplib."""
    plateforme = plateforme or sys.platform
    if not gelee() or plateforme.startswith("win"):
        return
    connus = ssl.get_default_verify_paths()
    if connus.cafile or (connus.capath and plateforme != "darwin"):     # sous macOS ce dossier existe parfois, mais vide
        return
    pem = ressource("certifi", "cacert.pem")
    if os.path.isfile(pem):
        os.environ["SSL_CERT_FILE"] = pem


def dossier_donnees(plateforme=None, env=None, home=None):
    """Dossier de données de l'utilisateur. Les paramètres servent aux tests (système et environnement simulés)."""
    env = os.environ if env is None else env
    plateforme = plateforme or sys.platform
    voulu = env.get(VARIABLE)
    if voulu:
        return os.path.abspath(os.path.expanduser(voulu))
    home = home or os.path.expanduser("~")
    if plateforme.startswith("win"):
        return os.path.join(env.get("APPDATA") or os.path.join(home, "AppData", "Roaming"), NOM)
    if plateforme == "darwin":
        return os.path.join(home, "Library", "Application Support", NOM)
    base = env.get("XDG_DATA_HOME")
    if not base or not os.path.isabs(base):     # la spécification XDG ignore une valeur relative
        base = os.path.join(home, ".local", "share")
    return os.path.join(base, SLUG)


def dossier_config():
    """Où chercher config.py."""
    return dossier_donnees() if gelee() else racine()


def ancien_dossier():
    """L'ancien .cache/ à côté du code (mode sources seulement : un exe n'en a jamais eu)."""
    return None if gelee() else os.path.join(racine(), ANCIEN_DOSSIER)


def migrer(ancien, nouveau):
    """Déplace le contenu de l'ancien dossier vers le nouveau, une seule fois et sans rien écraser.

    Le contenu est déplacé (pas copié) : il ne reste pas de jetons à deux endroits. Si le nouveau dossier contient déjà
    quelque chose, on n'y touche pas. Retourne (fichiers déplacés, remarque ou "")."""
    if not ancien or not os.path.isdir(ancien) or os.path.abspath(ancien) == os.path.abspath(nouveau):
        return [], ""
    if os.path.isdir(nouveau) and os.listdir(nouveau):
        return [], f"ancien dossier {ancien} laissé tel quel : le dossier de données contient déjà des fichiers"
    os.makedirs(nouveau, exist_ok=True)
    deplaces = []
    for nom in sorted(os.listdir(ancien)):
        source, cible = os.path.join(ancien, nom), os.path.join(nouveau, nom)
        if os.path.lexists(cible):
            continue
        shutil.move(source, cible)
        deplaces.append(nom)
    try:
        os.rmdir(ancien)
    except OSError:
        pass
    return deplaces, ""


def preparer():
    """Au démarrage : crée le dossier de données (droits restreints) et y rapatrie l'ancien .cache/.
    Retourne (dossier, fichiers migrés, remarque)."""
    dossier = dossier_donnees()
    deplaces, remarque = migrer(ancien_dossier(), dossier)
    os.makedirs(dossier, exist_ok=True)
    try:
        os.chmod(dossier, 0o700)
    except OSError:
        pass
    return dossier, deplaces, remarque


def _isoler_les_tests():
    """Sous unittest ou pytest, sans dossier choisi, on travaille dans un dossier temporaire : jamais dans celui de
    l'utilisateur. La variable est exportée, donc les processus lancés par les tests la reçoivent aussi."""
    if gelee() or VARIABLE in os.environ or not ("unittest" in sys.modules or "pytest" in sys.modules):
        return
    tmp = tempfile.mkdtemp(prefix="amphi-buddy-tests-")
    os.environ[VARIABLE] = tmp
    atexit.register(shutil.rmtree, tmp, True)


_isoler_les_tests()
