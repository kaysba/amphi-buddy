"""« Réviser avec mon IA » : les documents choisis pour un DS, copiés dans un dossier que l'étudiant glisse dans son IA.

Un sous-dossier par DS. La page n'envoie que le DS (cours et heure) et des adresses de fichiers Moodle : les noms sont nettoyés et
le chemin est recalculé ici, jamais reçu. On ouvre ce dossier, jamais un document.
"""
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from . import chemins
from .common import DocumentManquant, ServiceIndisponible, SourceError
from .journal import LOG

DOSSIER = "revisions"
NB_MAX = 20
TAILLE_MAX = 200 * 1048576      # pour tous les documents d'une préparation
PAUSE = 0.15                    # entre deux essais : sous Windows, l'antivirus tient parfois un fichier un instant

_VERROU = threading.Lock()      # une préparation ou un effacement à la fois
_GENERATION = [0]               # avance à chaque effacement : un téléchargement commencé avant s'arrête sans rien écrire


def generation():
    return _GENERATION[0]


def annule(depart):
    return depart != _GENERATION[0]


def _refus(message, status):
    err = SourceError(message)
    err.status = status
    return err


# ── Noms ─────────────────────────────────────────────────────
_RESERVE = re.compile(r"(?i)(con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])\s*(\.|$)")
# Lus par l'explorateur Windows dès que le dossier s'affiche, même sans clic (icône prise sur un autre serveur…).
_LU_PAR_L_EXPLORATEUR = re.compile(r"(?i)(^desktop\.ini|\.(lnk|scf|url|library-ms|searchconnector-ms))$")


def nom_sur(nom, defaut="document"):
    """Nom de fichier sans chemin, valable sous Windows, macOS et Linux."""
    nom = re.split(r"[\\/]", unicodedata.normalize("NFC", str(nom or "")))[-1]
    nom = "".join(" " if c.isspace() else c for c in nom if c.isspace() or unicodedata.category(c)[0] != "C")
    nom = re.sub(r" {2,}", " ", re.sub(r'[<>:"|?*]', "_", nom)).strip(" .")
    if _LU_PAR_L_EXPLORATEUR.search(nom):
        nom += ".txt"
    if _RESERVE.match(nom):
        nom = "_" + nom
    racine, ext = os.path.splitext(nom)
    if len(ext) > 12:
        racine, ext = nom, ""
    while len(racine + ext) > 100 or len((racine + ext).encode("utf-8")) > 200:
        racine = racine[:-1]
    return racine.rstrip(" .") + ext or defaut


def noms_uniques(noms):
    """Noms nettoyés, sans doublon même là où majuscules et minuscules se confondent (Windows, macOS)."""
    pris, out = set(), []
    for brut in noms:
        essai = nom = nom_sur(brut)
        racine, ext = os.path.splitext(nom)
        n = 1
        while essai.casefold() in pris:
            n += 1
            essai = f"{racine} ({n}){ext}"
        pris.add(essai.casefold())
        out.append(essai)
    return out


def nom_dossier(cours, debut):
    """Dossier d'un DS, toujours terminé par sa date : « R3.08 DS 2026-12-23 08h00 »."""
    try:
        quand = dt.datetime.strptime(str(debut or ""), "%Y-%m-%dT%H:%M")
    except ValueError:
        raise _refus("DS inconnu : recharge la page.", 400)
    cours = re.sub(r"\.{2,}", ".", re.sub(r"[^\w .-]", "_", nom_sur(cours, "Cours")))[:60].strip(" .-") or "Cours"
    return f"{cours} DS {quand:%Y-%m-%d %Hh%M}"


# ── Préparation ──────────────────────────────────────────────
def preparer(base, cours, debut, fichiers, lire):
    """Télécharge `fichiers` ([{"nom", "url"}]) dans le dossier du DS et remplace ce qu'il contenait. lire(url) donne les morceaux d'un
    document. -> {"fichiers": [{"nom": demandé, "final": nom dans le dossier ou "", "raison": pourquoi il manque}]}.
    Moodle en panne : rien n'est remplacé, l'erreur remonte."""
    dossier = nom_dossier(cours, debut)
    if not isinstance(fichiers, list) or not fichiers or not all(
            isinstance(f, dict) and isinstance(f.get("url"), str) and isinstance(f.get("nom"), str) for f in fichiers):
        raise _refus("Choisis au moins un document.", 400)
    if len(fichiers) > NB_MAX:
        raise _refus(f"{NB_MAX} fichiers au maximum : décoche-en quelques-uns.", 400)
    noms, depart = noms_uniques([f["nom"] for f in fichiers]), generation()
    with _VERROU:
        os.makedirs(base, mode=0o700, exist_ok=True)
        tampon = tempfile.mkdtemp(prefix=".partiel-", dir=base)
        try:
            raisons = _telecharger(tampon, noms, [f["url"] for f in fichiers], lire, depart)
            if annule(depart):
                raise _refus("Préparation annulée.", 409)
            recus = [n for n, raison in zip(noms, raisons) if not raison]
            if recus:
                _remplacer(tampon, os.path.join(base, dossier), recus)
        finally:
            shutil.rmtree(tampon, ignore_errors=True)
    LOG.info("Révision : %s fichier(s) préparé(s), %s manquant(s).", len(recus), len(noms) - len(recus))
    return {"fichiers": [{"nom": f["nom"], "final": "" if raison else nom, "raison": raison}
                         for f, nom, raison in zip(fichiers, noms, raisons)]}


def _telecharger(tampon, noms, urls, lire, depart):
    """Raison de l'échec de chaque document ("" s'il est arrivé). Panne de Moodle sans aucun document reçu : elle remonte."""
    verrou, total, pannes, recus = threading.Lock(), [0], [], []

    def un(nom, url):
        if annule(depart):
            return "annulé"
        if len(pannes) >= 3 and not recus:      # Moodle ne répond pas : on n'attend pas le délai de chaque document
            return str(pannes[0])
        ecrits = 0
        try:
            with open(os.path.join(tampon, nom), "xb") as f:
                for morceau in lire(url):
                    if annule(depart):
                        return "annulé"
                    with verrou:
                        if total[0] + len(morceau) > TAILLE_MAX:
                            raise DocumentManquant(f"trop gros : {TAILLE_MAX // 1048576} Mo au maximum pour l'ensemble")
                        total[0] += len(morceau)
                        ecrits += len(morceau)
                    f.write(morceau)
            recus.append(nom)
            return ""
        except (DocumentManquant, ServiceIndisponible) as e:
            if isinstance(e, ServiceIndisponible):
                pannes.append(e)
            with verrou:
                total[0] -= ecrits               # la place revient aux autres
            return str(e)
        except SourceError:
            raise                                # session expirée : elle concerne tous les documents
        except OSError as e:
            LOG.warning("Révision : écriture impossible (%s).", type(e).__name__)
            return "impossible de l'enregistrer : disque plein ou protégé"
        except Exception:  # noqa: BLE001 — un document ne doit pas faire perdre les autres ; le détail reste dans le journal
            LOG.error("Révision : document illisible", exc_info=True)
            return "erreur inattendue"

    with ThreadPoolExecutor(max_workers=4) as pool:
        raisons = list(pool.map(un, noms, urls))
    if pannes and not recus:
        raise pannes[0]
    return raisons


def _insister(action, *args):
    for essai in range(4):
        try:
            return action(*args)
        except PermissionError:
            if essai == 3:
                raise
            time.sleep(PAUSE)


def _occupes(noms):
    return _refus(f"Ferme « {noms[0]} », encore ouvert dans un autre programme, puis recommence.", 409)


def _remplacer(tampon, cible, noms):
    """Vide le dossier du DS, puis y met les nouveaux fichiers."""
    os.makedirs(cible, mode=0o700, exist_ok=True)
    occupes = []
    for ancien in os.listdir(cible):
        chemin = os.path.join(cible, ancien)
        try:
            if os.path.isdir(chemin) and not os.path.islink(chemin):
                shutil.rmtree(chemin)
            else:
                _insister(os.remove, chemin)
        except OSError:
            occupes.append(ancien)
    if occupes:
        raise _occupes(occupes)
    for nom in noms:
        _insister(os.replace, os.path.join(tampon, nom), os.path.join(cible, nom))


def effacer(base):
    """« Tout effacer de cet ordinateur ». Un document encore ouvert ailleurs est nommé : il ne doit pas rester en silence."""
    _GENERATION[0] += 1
    with _VERROU:
        for _ in range(4):
            if not os.path.lexists(base):
                return
            shutil.rmtree(base, ignore_errors=True)
            if os.path.lexists(base):
                time.sleep(PAUSE)
        restes = [nom for _, _, noms in os.walk(base) for nom in noms]
        if restes:
            raise _occupes(restes)


# ── Ouverture du dossier ─────────────────────────────────────
def ouvrir(base, cours, debut):
    """Ouvre le dossier préparé pour ce DS. Le chemin n'est donné que si le système n'a pas su l'ouvrir."""
    chemin = os.path.join(base, nom_dossier(cours, debut))
    if os.path.islink(chemin) or not os.path.isdir(chemin):
        raise _refus("Ce dossier n'existe plus : prépare à nouveau les documents.", 404)
    chemin = os.path.realpath(chemin)    # Python du Microsoft Store : %APPDATA% y est un dossier privé, inconnu de l'explorateur
    ouvert = ouvrir_dossier(chemin)
    return {"ouvert": ouvert, "chemin": "" if ouvert else chemin}


def ouvrir_dossier(chemin):
    """Explorateur de fichiers du système. Faux s'il n'a pas pu s'ouvrir (serveur sans bureau, commande absente)."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(chemin + os.sep)
            return True
        p = subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", chemin], env=_env_systeme(), start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            return p.wait(timeout=3) == 0
        except subprocess.TimeoutExpired:
            return True                  # sur certains bureaux, l'explorateur tourne dans cette commande
    except OSError:
        return False


def _env_systeme():
    """L'exe Linux met ses propres bibliothèques en tête : un programme du système ne doit pas les recevoir."""
    env = dict(os.environ)
    if chemins.gelee():
        avant = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if avant:
            env["LD_LIBRARY_PATH"] = avant
    return env
