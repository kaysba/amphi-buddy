"""--check-moodle : ce que Moodle autorise pour le dépôt, affiché dans le terminal.

Lecture seule : une seule question à Moodle (core_webservice_get_site_info), précédée d'une connexion s'il n'y a pas de
session enregistrée. Rien n'est envoyé, et rien n'est écrit ni effacé sur l'ordinateur.

La sortie est faite pour être copiée dans un chat. Elle ne contient que des phrases écrites ici ou dans les connecteurs, et
le nom du serveur Moodle : jamais un message reçu de Moodle (il peut citer quelqu'un), ni un nom, un identifiant, un mot de
passe ou un jeton. C'est aussi pour ça que l'identifiant se tape sans s'afficher.
"""
import getpass
import re
import sys
import urllib.parse
import warnings

from .common import ServiceIndisponible, SourceError, load_secret
from .moodle import AUTORISE, INCONNU, INTERDIT, Moodle
from .settings import opt

LIGNES = (("envoi", "Envoyer des fichiers", "uploadfiles"),
          ("brouillon", "Enregistrer un brouillon", "mod_assign_save_submission"),
          ("remise", "Rendre définitivement", "mod_assign_submit_for_grading"))
REPONSES = {AUTORISE: "oui", INTERDIT: "non", INCONNU: "inconnu"}


class SaisieImpossible(Exception):
    """Ce terminal ne sait pas cacher ce qu'on tape."""


def saisir(question):
    """getpass, mais sans son repli : il préviendrait puis laisserait le mot de passe s'afficher."""
    if sys.stdin is None or not sys.stdin.isatty():
        raise SaisieImpossible("Il faut un vrai terminal pour taper ton mot de passe sans l'afficher : relance la commande dans "
                               "PowerShell (Windows) ou dans le Terminal (macOS, Linux).")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(question)
        except getpass.GetPassWarning:
            raise SaisieImpossible("Ce terminal ne sait pas cacher ce que tu tapes : relance la commande dans un autre.") from None


def lancer(demo=None, demander=saisir):
    """Affiche le diagnostic et renvoie le code de sortie (0 : Moodle a répondu). `demo` : capacités fictives à afficher."""
    if demo:
        print(rapport(demo, "démo, valeurs fictives"))
        return 0
    moodle = Moodle(garder_jeton=False)
    try:
        capacites = _lire(moodle, demander)
    except (KeyboardInterrupt, EOFError):
        return _echec("annulé")
    except (SaisieImpossible, SourceError) as e:
        return _echec("impossible", _raison(e))
    except Exception as e:  # noqa: BLE001 — le détail peut contenir des données : seulement le type
        return _echec("impossible", f"Erreur inattendue ({type(e).__name__}).")
    print(rapport(capacites, urllib.parse.urlsplit(moodle.base).hostname))
    return 0


def _lire(moodle, demander):
    """Avec la session enregistrée ; sans elle, ou si Moodle n'en veut plus, avec le mot de passe (un seul essai)."""
    moodle.reprendre_jeton()
    try:
        return moodle.capacites()
    except SourceError as e:
        if str(e) != "SESSION_EXPIRED":
            raise
    souvenir = (load_secret("remember.json") or {}).get("login")
    print(f"\nPas de session enregistrée{' valable' if souvenir else ''} : connecte-toi à Moodle.\n"
          "Rien ne s'affiche pendant que tu tapes, et rien n'est gardé sur l'ordinateur.\n")
    login = souvenir or demander("Identifiant : ").strip()
    password = demander("Mot de passe : ") if login else ""
    if not password:
        raise EOFError
    moodle.set_credentials(login, password)
    return moodle.capacites()


def _raison(e):
    code = getattr(e, "code", None)
    if code == "invalidtoken" and opt("MOODLE_TOKEN"):
        return "Moodle refuse le jeton MOODLE_TOKEN de config.py. Remplace-le, ou retire-le pour te connecter avec ton mot de passe."
    if code is not None:            # réponse de Moodle : on garde le code d'erreur, pas le message
        return "Moodle ne veut pas dire ce qu'il autorise" + (f" (code {code})." if re.fullmatch(r"[a-z_]{1,40}", str(code)) else ".")
    if str(e).startswith("HTTP "):  # l'adresse suit
        return "Moodle a répondu par une erreur. Vérifie l'adresse de Moodle (MOODLE_URL)."
    return str(e)


def _echec(etat, raison=""):
    print(f"\nDiagnostic Moodle {etat}.{' ' + raison if raison else ''}\n")
    return 1


def rapport(capacites, ou):
    lignes = "\n".join(f"  {nom:<26}{REPONSES[capacites[cle]]:<10}{technique}" for cle, nom, technique in LIGNES)
    return (f"\nCe que Moodle autorise depuis Amphi Buddy ({ou})\n\n{lignes}\n\n{conclusion(capacites)}\n\n"
            "C'est ce que Moodle annonce : un devoir peut avoir ses propres règles.\n"
            "Lecture seule : rien n'a été déposé ni modifié. Ce texte ne contient ni nom, ni identifiant,\n"
            "ni mot de passe, ni jeton : tu peux le copier.\n")


def conclusion(capacites):
    if INTERDIT in (capacites["envoi"], capacites["brouillon"]):
        return "Résultat : pas de dépôt depuis Amphi Buddy. Il se fait sur Moodle, avec le lien affiché sur chaque devoir."
    if INCONNU in capacites.values():
        return ("Résultat : Moodle ne dit pas tout. Amphi Buddy garde « Déposer », et te renvoie vers Moodle si l'envoi est "
                "refusé.")
    if capacites["remise"] == INTERDIT:
        return "Résultat : tu peux enregistrer ton brouillon depuis Amphi Buddy, puis le rendre définitivement sur Moodle."
    return "Résultat : tu peux tout faire depuis Amphi Buddy, du brouillon à la remise définitive."
