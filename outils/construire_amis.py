#!/usr/bin/env python3
"""Construit la version d'essai à donner aux amis, avec l'identifiant Google commun dedans. Depuis ton PC seulement :

  python outils/construire_amis.py --client "CHEMIN du client_secret….json de l'identifiant commun"

Cet identifiant n'entre ni dans le dépôt ni sur GitHub. Tout se passe dans un dossier temporaire, supprimé à la fin même
après une erreur ; il n'en reste que dist/Amphi-Buddy-<version>-essai-windows.zip, à donner directement.
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
from sources import __version__, notebook_api  # noqa: E402
from sources.common import SourceError  # noqa: E402

DIST = os.path.join(RACINE, "dist")
NOM = "amphi-buddy"


def pyinstaller_present():
    return importlib.util.find_spec("PyInstaller") is not None


def _dans_le_depot(chemin):
    reel, depot = (os.path.normcase(os.path.realpath(c)) for c in (chemin, RACINE))
    return reel == depot or reel.startswith(depot + os.sep)


def _verifier(chemin, env, plateforme):
    """L'identifiant à embarquer, ou la raison de ne rien construire. Aucune valeur n'est citée."""
    for variable in ("CI", "GITHUB_ACTIONS"):
        if variable in env:
            raise SourceError(f"La variable {variable} existe : cette version se construit sur ton PC, jamais en intégration continue.")
    if not plateforme.startswith("win"):
        raise SourceError("La version d'essai se construit sous Windows.")
    if _dans_le_depot(chemin):
        raise SourceError("Ce fichier est dans le dépôt : range-le ailleurs, il ne doit jamais partir sur GitHub.")
    client = notebook_api.lire_client(chemin, "--client")
    personnel = notebook_api.personnel()
    if personnel and personnel["client_id"] == client["client_id"]:
        raise SourceError("C'est ton identifiant personnel : en mode Personnel, Google refuserait tes amis. "
                          "Donne celui du projet commun.")
    if not pyinstaller_present():
        raise SourceError("PyInstaller n'est pas installé. Lance, depuis le dossier du projet :\n"
                          f'  & "{sys.executable}" -m pip install -r requirements-build.txt')
    return client


def _construire(client, temporaire, env):
    """Construit puis vérifie l'exe dans le dossier temporaire et rend le chemin du zip."""
    fichier = os.path.join(temporaire, notebook_api.COMMUN_FILE)     # PyInstaller garde ce nom dans l'exe
    with open(fichier, "w", encoding="utf-8") as f:
        json.dump(client, f)
    enfant = {**env, "AMPHI_GOOGLE_COMMUN": fichier}
    enfant.pop("AMPHI_UN_FICHIER", None)
    dist = os.path.join(temporaire, "dist")
    commande = [sys.executable, "-m", "PyInstaller", os.path.join(RACINE, "amphi-buddy.spec"), "--noconfirm",
                "--distpath", dist, "--workpath", os.path.join(temporaire, "build")]
    if subprocess.run(commande, cwd=RACINE, env=enfant).returncode:
        raise SourceError("PyInstaller a échoué : voir ses messages ci-dessus.")
    dossier = os.path.join(dist, NOM)
    if not any(notebook_api.COMMUN_FILE in noms for _, _, noms in os.walk(dossier)):
        raise SourceError("L'exe construit n'embarque pas l'identifiant : vérifie amphi-buddy.spec.")
    exe = os.path.join(dossier, NOM + ".exe")
    verification = [sys.executable, os.path.join(RACINE, "outils", "verifier_exe.py"), exe, "--version", __version__]
    if subprocess.run(verification, cwd=RACINE, env=env).returncode:
        raise SourceError("L'exe construit ne passe pas la vérification : rien n'est archivé.")
    os.makedirs(DIST, exist_ok=True)
    return shutil.make_archive(os.path.join(DIST, f"Amphi-Buddy-{__version__}-essai-windows"), "zip", dist, NOM)


def _supprimer(temporaire):
    """Les copies de l'identifiant d'abord : un antivirus peut retenir l'exe un instant, elles ne doivent pas rester avec lui."""
    for parent, _, noms in os.walk(temporaire):
        if notebook_api.COMMUN_FILE in noms:
            try:
                os.remove(os.path.join(parent, notebook_api.COMMUN_FILE))
            except OSError:
                print(f"À supprimer à la main : {os.path.join(parent, notebook_api.COMMUN_FILE)}", file=sys.stderr)
    shutil.rmtree(temporaire, ignore_errors=True)


def main(arguments=None, env=None, plateforme=None):
    for flux in (sys.stdout, sys.stderr):       # les accents, même dans une vieille console
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(errors="replace")
    env = os.environ if env is None else env
    analyse = argparse.ArgumentParser(description="Construit la version d'essai d'Amphi Buddy pour tes amis.")
    analyse.add_argument("--client", required=True, help="client_secret….json de l'identifiant commun, hors du dépôt")
    options = analyse.parse_args(arguments)
    try:
        client = _verifier(options.client, env, plateforme or sys.platform)
        temporaire = tempfile.mkdtemp(prefix="amphi-amis-")
        try:
            archive = _construire(client, temporaire, dict(env))
        finally:
            _supprimer(temporaire)
    except (SourceError, OSError) as e:
        print(f"\n{e}", file=sys.stderr)
        return 1
    print(f"\n{archive}\nNe le publie pas sur GitHub : donne-le directement.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
