#!/usr/bin/env python3
"""Génère les icônes et les images de l'interface à partir du logo, assets/logo-source.png (carré).

  assets/amphi-buddy.png (512), .ico (16 à 256), .icns       l'application et ses raccourcis
  web/img/logo.png (96), web/img/favicon.png (48)            la marque dans l'interface et dans l'onglet

Le dessin n'est pas modifié : réduction, coins arrondis, fond transparent autour. Les métadonnées sont retirées, de la
source aussi. Outil de construction : nécessite Pillow (requirements-build.txt), jamais lancé à l'exécution. Les fichiers
générés sont commités ; ce script ne sert que si le logo change.   python outils/generer_icones.py
"""
import os
import struct
import sys

from PIL import Image, ImageChops, ImageDraw

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(RACINE, "assets")
WEB = os.path.join(RACINE, "web", "img")
SOURCE = os.path.join(ASSETS, "logo-source.png")
ARRONDI = 0.225                                  # rayon des coins, en part du côté
ICO = (16, 24, 32, 48, 64, 128, 256)
ICNS = (32, 64, 128, 256, 512, 1024)
BLOCS = (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND")     # ce qui suffit à l'image ; le reste est une métadonnée


def nettoyer(chemin):
    """Retire les métadonnées d'un PNG sans toucher à ses pixels (les blocs gardés sont recopiés tels quels)."""
    with open(chemin, "rb") as f:
        donnees = f.read()
    propre, i = donnees[:8], 8
    while i < len(donnees):
        longueur, nom = struct.unpack(">I4s", donnees[i:i + 8])
        if nom in BLOCS:
            propre += donnees[i:i + 12 + longueur]
        i += 12 + longueur
    if propre != donnees:
        with open(chemin, "wb") as f:
            f.write(propre)


def arrondie(source, cote):
    """Le logo à `cote` pixels, réduit depuis la source, coins arrondis (anticrénelés par suréchantillonnage)."""
    image = source.resize((cote, cote), Image.LANCZOS)
    grand = cote * 8
    masque = Image.new("L", (grand, grand), 0)
    ImageDraw.Draw(masque).rounded_rectangle([0, 0, grand - 1, grand - 1], radius=grand * ARRONDI, fill=255)
    image.putalpha(ImageChops.multiply(image.getchannel("A"), masque.resize((cote, cote), Image.BOX)))
    return image


def main():
    nettoyer(SOURCE)
    source = Image.open(SOURCE).convert("RGBA")
    if source.width != source.height:
        sys.exit("Le logo source doit être carré : " + SOURCE)
    images = {c: arrondie(source, c) for c in sorted({*ICO, *ICNS, 96})}
    os.makedirs(WEB, exist_ok=True)
    images[512].save(os.path.join(ASSETS, "amphi-buddy.png"), optimize=True)
    images[256].save(os.path.join(ASSETS, "amphi-buddy.ico"), sizes=[(c, c) for c in ICO],
                     append_images=[images[c] for c in ICO if c != 256])
    images[1024].save(os.path.join(ASSETS, "amphi-buddy.icns"), append_images=[images[c] for c in ICNS if c != 1024])
    images[96].save(os.path.join(WEB, "logo.png"), optimize=True)
    images[48].save(os.path.join(WEB, "favicon.png"), optimize=True)
    print("Images écrites dans", ASSETS, "et", WEB)


if __name__ == "__main__":
    sys.exit(main())
