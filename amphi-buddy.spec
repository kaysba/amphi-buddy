# -*- mode: python ; coding: utf-8 -*-
"""Construction d'Amphi Buddy avec PyInstaller :   pyinstaller amphi-buddy.spec --noconfirm

Par défaut : un DOSSIER (Windows, Linux) ou une .app (macOS), sans console. Pourquoi pas un seul fichier :
  - démarrage : un exe « un seul fichier » se décompresse dans un dossier temporaire à chaque lancement (plusieurs secondes
    de plus sur un PC d'étudiant, avec un antivirus qui analyse chaque fichier extrait) ; le dossier démarre tout de suite ;
  - antivirus : l'auto-extraction est exactement le comportement qui fait classer un exe PyInstaller comme suspect ;
  - partage : on publie une archive (zip, tar.gz) dans Releases, ce qui revient à un seul fichier à télécharger.
AMPHI_UN_FICHIER=1 produit quand même un exe unique (comparaison, usage personnel).
"""
import os
import sys

from PyInstaller.utils.hooks import collect_data_files

RACINE = os.path.abspath(SPECPATH)  # noqa: F821 — fourni par PyInstaller
sys.path.insert(0, RACINE)
from sources import __version__  # noqa: E402

NOM = "amphi-buddy"
UN_FICHIER = os.environ.get("AMPHI_UN_FICHIER") == "1"
ICONES = {"win32": "assets/amphi-buddy.ico", "darwin": "assets/amphi-buddy.icns"}
icone = os.path.join(RACINE, ICONES[sys.platform]) if sys.platform in ICONES else None

# Fichiers embarqués : tout passe par sources/chemins.py (ressource()), qui les retrouve dans sys._MEIPASS.
datas = [("web", "web"), ("sources/profils", "sources/profils"), ("assets", "assets")]
# La licence du code et celles des composants tiers ; celle de la police (OFL.txt) part avec web.
datas += [("LICENSE", "."), ("LICENCES-TIERCES.txt", ".")]
datas += collect_data_files("certifi")         # cacert.pem : HTTPS et mails sous macOS (chemins.certificats_embarques)
# Version d'essai seulement : l'identifiant Google commun, quand outils/construire_amis.py le demande. Jamais en CI.
if os.environ.get("AMPHI_GOOGLE_COMMUN"):
    datas.append((os.environ["AMPHI_GOOGLE_COMMUN"], "."))

a = Analysis(  # noqa: F821
    ["dashboard.py"], pathex=[RACINE], datas=datas, hiddenimports=[],
    excludes=["tkinter", "unittest", "test", "pydoc", "doctest"], noarchive=False)
pyz = PYZ(a.pure)  # noqa: F821

version_win = None
if sys.platform == "win32":                    # métadonnées de l'exe (Détails > Propriétés) : moins suspect pour un antivirus
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    n = (list(map(int, __version__.split("."))) + [0, 0, 0, 0])[:4]
    version_win = VSVersionInfo(
        ffi=FixedFileInfo(filevers=tuple(n), prodvers=tuple(n), mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0),
        kids=[StringFileInfo([StringTable("040C04B0", [
            StringStruct("CompanyName", "Amphi Buddy"), StringStruct("FileDescription", "Amphi Buddy"),
            StringStruct("FileVersion", __version__), StringStruct("InternalName", NOM),
            StringStruct("OriginalFilename", NOM + ".exe"), StringStruct("ProductName", "Amphi Buddy"),
            StringStruct("ProductVersion", __version__)])]), VarFileInfo([VarStruct("Translation", [0x040C, 1200])])])

options = dict(name=NOM, console=False, icon=icone, version=version_win, upx=False, debug=False, strip=False)
if UN_FICHIER:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **options)  # noqa: F821
    sortie = exe
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **options)  # noqa: F821
    sortie = COLLECT(exe, a.binaries, a.datas, upx=False, name=NOM)  # noqa: F821

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        sortie, name="Amphi Buddy.app", icon=icone, bundle_identifier="io.github.kaysba.amphi-buddy", version=__version__,
        info_plist={"CFBundleName": "Amphi Buddy", "CFBundleDisplayName": "Amphi Buddy", "NSHighResolutionCapable": True,
                    "LSMinimumSystemVersion": "11.0", "CFBundleShortVersionString": __version__})
