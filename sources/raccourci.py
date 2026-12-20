"""Raccourci sur le bureau et dans le menu des applications (option --raccourci, bouton de Réglages).

  Windows  deux .lnk créés par PowerShell (WScript.Shell) : bureau et menu Démarrer. Mode sources : pythonw dashboard.py
           (pas de console) ; mode exe : l'exe.
  Linux    un .desktop dans ~/.local/share/applications, et sur le bureau s'il existe.
  macOS    mode exe : liens vers l'.app produite par PyInstaller, dans ~/Applications et sur le bureau.
           Mode sources : rien. lancer.command se double-clique déjà, et fabriquer une .app à la main pour un mode réservé
           aux développeurs, sans pouvoir la tester ici, ajouterait du code fragile pour un gain nul.

L'icône est copiée dans le dossier de données : dans un exe « un seul fichier », les fichiers embarqués vivent dans un dossier
temporaire qui disparaît à la fermeture, et un raccourci ne doit pas pointer dessus.
"""
import base64
import json
import os
import shutil
import subprocess
import sys

from sources import chemins
from sources.common import SourceError

ICONES = {"win": "amphi-buddy.ico", "linux": "amphi-buddy.png", "darwin": "amphi-buddy.icns"}


def _systeme():
    return "win" if sys.platform.startswith("win") else "darwin" if sys.platform == "darwin" else "linux"


def commande():
    """(programme, arguments, dossier de travail) qui lancent Amphi Buddy dans le mode actuel."""
    if chemins.gelee():
        return sys.executable, [], os.path.dirname(sys.executable)
    interprete = sys.executable
    if _systeme() == "win":                            # pythonw : même interpréteur, sans fenêtre de console
        pythonw = os.path.join(os.path.dirname(interprete), "pythonw.exe")
        if os.path.isfile(pythonw):
            interprete = pythonw
    return interprete, [os.path.join(chemins.racine(), "dashboard.py")], chemins.racine()


def _app_macos():
    """Chemin de l'.app qui contient l'exécutable (mode exe sous macOS), ou None."""
    chemin = os.path.abspath(sys.executable)
    while chemin and chemin != os.path.dirname(chemin):
        if chemin.endswith(".app"):
            return chemin
        chemin = os.path.dirname(chemin)
    return None


def disponible():
    systeme = _systeme()
    if systeme == "darwin":
        return chemins.gelee() and _app_macos() is not None
    return True


def _icone():
    """Copie l'icône dans le dossier de données et donne son chemin ('' si elle n'est pas embarquée)."""
    nom = ICONES[_systeme()]
    source = chemins.ressource("assets", nom)
    if not os.path.isfile(source):
        return ""
    os.makedirs(chemins.dossier_donnees(), exist_ok=True)
    cible = os.path.join(chemins.dossier_donnees(), nom)
    shutil.copyfile(source, cible)
    return cible


# ── Windows ──────────────────────────────────────────────────
def _ps(texte):
    """Chaîne PowerShell entre apostrophes."""
    return "'" + str(texte).replace("'", "''") + "'"


def script_windows(programme, arguments, travail, icone, bureau=None, menu=None):
    """Script PowerShell qui crée les .lnk. Bureau et menu : dossiers connus de Windows (même redirigés vers OneDrive)
    sauf si on les impose (tests)."""
    args = " ".join('"' + a.replace('"', '\\"') + '"' for a in arguments)
    cible_bureau = _ps(bureau) if bureau else "[Environment]::GetFolderPath('Desktop')"
    cible_menu = _ps(menu) if menu else "[Environment]::GetFolderPath('Programs')"
    ligne_icone = ("$l.IconLocation = " + _ps(icone)) if icone else ""
    return f"""$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$crees = @()
foreach ($dossier in @({cible_bureau}, {cible_menu})) {{
  if (-not (Test-Path -LiteralPath $dossier)) {{ New-Item -ItemType Directory -Path $dossier -Force | Out-Null }}
  $chemin = Join-Path $dossier {_ps(chemins.NOM + '.lnk')}
  $l = $ws.CreateShortcut($chemin)
  $l.TargetPath = {_ps(programme)}
  $l.Arguments = {_ps(args)}
  $l.WorkingDirectory = {_ps(travail)}
  $l.Description = {_ps(chemins.NOM)}
  {ligne_icone}
  $l.Save()
  $crees += $chemin
}}
$crees | ConvertTo-Json -Compress
"""


def _creer_windows(bureau, menu):
    programme, arguments, travail = commande()
    script = script_windows(programme, arguments, travail, _icone(), bureau, menu)
    encode = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encode],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        raise SourceError(f"PowerShell n'a pas pu créer le raccourci : {e}")
    if r.returncode != 0:
        raise SourceError("Le raccourci n'a pas pu être créé : " + (r.stderr.strip() or r.stdout.strip() or f"code {r.returncode}")[:300])
    sortie = json.loads(r.stdout.strip() or "[]")
    return [sortie] if isinstance(sortie, str) else list(sortie)


# ── Linux ────────────────────────────────────────────────────
def _echapper_exec(texte):
    """Argument de la clé Exec d'un .desktop : entre guillemets, avec les échappements de la spécification."""
    t = texte.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$").replace("%", "%%")
    return f'"{t}"'


def contenu_desktop(programme, arguments, icone):
    exec_ = " ".join(_echapper_exec(a) for a in [programme, *arguments])
    lignes = ["[Desktop Entry]", "Type=Application", f"Name={chemins.NOM}", "Comment=Ton tableau de bord d'étudiant",
              f"Exec={exec_}", "Terminal=false", "Categories=Education;Utility;"]
    if icone:
        lignes.append(f"Icon={icone}")
    return "\n".join(lignes) + "\n"


def _dossier_bureau_linux():
    try:
        r = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5)
        d = r.stdout.strip()
        if r.returncode == 0 and d and os.path.isdir(d) and d != os.path.expanduser("~"):
            return d
    except (OSError, subprocess.SubprocessError):
        pass
    d = os.path.join(os.path.expanduser("~"), "Desktop")
    return d if os.path.isdir(d) else None


def _creer_linux(bureau, menu):
    programme, arguments, _ = commande()
    texte = contenu_desktop(programme, arguments, _icone())
    base = os.environ.get("XDG_DATA_HOME")
    base = base if base and os.path.isabs(base) else os.path.join(os.path.expanduser("~"), ".local", "share")
    dossiers = [menu or os.path.join(base, "applications")]
    bureau = bureau or _dossier_bureau_linux()
    if bureau:
        dossiers.append(bureau)
    crees = []
    for d in dossiers:
        os.makedirs(d, exist_ok=True)
        chemin = os.path.join(d, f"{chemins.SLUG}.desktop")
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(texte)
        os.chmod(chemin, 0o755)
        if shutil.which("gio"):                         # GNOME : « autoriser le lancement » sans clic droit
            subprocess.run(["gio", "set", chemin, "metadata::trusted", "true"], capture_output=True, timeout=10)
        crees.append(chemin)
    return crees


# ── macOS ────────────────────────────────────────────────────
def _creer_macos(bureau, menu):
    app = _app_macos()
    home = os.path.expanduser("~")
    crees = []
    for d in (menu or os.path.join(home, "Applications"), bureau or os.path.join(home, "Desktop")):
        os.makedirs(d, exist_ok=True)
        lien = os.path.join(d, f"{chemins.NOM}.app")
        if os.path.lexists(lien):
            if not os.path.islink(lien):
                continue                                # une vraie copie de l'app : on n'y touche pas
            os.remove(lien)
        os.symlink(app, lien)
        crees.append(lien)
    return crees


def creer(bureau=None, menu=None):
    """Crée les raccourcis ; retourne les chemins créés. `bureau` et `menu` imposent les dossiers (tests)."""
    if not disponible():
        raise SourceError("Pas de raccourci en mode sources sous macOS : double-clique lancer.command, "
                          "ou utilise l'application Amphi Buddy.app téléchargée depuis Releases.")
    systeme = _systeme()
    return {"win": _creer_windows, "linux": _creer_linux, "darwin": _creer_macos}[systeme](bureau, menu)
