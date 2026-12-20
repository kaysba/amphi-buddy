#!/usr/bin/env python3
"""Archive ce que PyInstaller a produit dans dist/ pour le système courant (à publier dans Releases).

  Windows  Amphi-Buddy-<version>-Windows.zip   (le dossier amphi-buddy/)
  macOS    Amphi-Buddy-<version>-macOS.zip     (Amphi Buddy.app, créé par `ditto` : garde droits et liens)
  Linux    Amphi-Buddy-<version>-Linux.tar.gz  (garde le bit exécutable)
"""
import os
import shutil
import subprocess
import sys
import tarfile

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
from sources import __version__  # noqa: E402

DIST = os.path.join(RACINE, "dist")


def main():
    base = f"Amphi-Buddy-{__version__}"
    if sys.platform == "darwin":
        sortie = os.path.join(DIST, f"{base}-macOS.zip")
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", os.path.join(DIST, "Amphi Buddy.app"), sortie], check=True)
    elif sys.platform.startswith("win"):
        sortie = shutil.make_archive(os.path.join(DIST, f"{base}-Windows"), "zip", DIST, "amphi-buddy")
    else:
        sortie = os.path.join(DIST, f"{base}-Linux.tar.gz")
        with tarfile.open(sortie, "w:gz") as t:
            t.add(os.path.join(DIST, "amphi-buddy"), arcname="amphi-buddy")
    print(sortie)


if __name__ == "__main__":
    main()
