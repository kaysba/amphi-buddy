#!/usr/bin/env python3
"""Génère les icônes de l'application dans assets/ (amphi-buddy.png, .ico, .icns) à partir de la marque (brand-mark).

Outil de construction : nécessite Pillow (requirements-build.txt), jamais lancé à l'exécution. Les fichiers générés sont
commités ; ce script ne sert que si la marque change.   python outils/generer_icones.py
"""
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(os.path.dirname(ICI), "assets")
BLEU = (0x27, 0x48, 0xD8)          # --blue de web/css/tokens.css (le « brand-mark »)
FOND = (0xF6, 0xF7, 0xFD)
AURORA = [((79, 124, 255), 0.55, (0.25, 0.12), 0.62), ((165, 107, 255), 0.45, (0.62, 0.05), 0.55),
          ((53, 208, 200), 0.42, (0.9, 0.3), 0.5)]   # mêmes teintes que --aurora-1/2/3


def dessiner(taille=1024):
    """Carré arrondi clair, halo d'aurora en haut, disque bleu de la marque au centre."""
    s = taille
    fond = Image.new("RGBA", (s, s), FOND + (255,))
    for (r, g, b), alpha, (cx, cy), rayon in AURORA:
        halo = Image.new("L", (s, s), 0)
        d = ImageDraw.Draw(halo)
        rx = int(rayon * s)
        d.ellipse([cx * s - rx, cy * s - rx, cx * s + rx, cy * s + rx], fill=int(255 * alpha))
        halo = halo.filter(ImageFilter.GaussianBlur(s * 0.12))
        fond.paste(Image.new("RGBA", (s, s), (r, g, b, 255)), (0, 0), halo)
    # disque, avec un léger relief
    d = int(s * 0.46)
    x0 = (s - d) // 2
    ombre = Image.new("L", (s, s), 0)
    ImageDraw.Draw(ombre).ellipse([x0, x0 + s * 0.025, x0 + d, x0 + d + s * 0.025], fill=90)
    ombre = ombre.filter(ImageFilter.GaussianBlur(s * 0.02))
    fond.paste(Image.new("RGBA", (s, s), (18, 26, 53, 255)), (0, 0), ombre)
    disque = Image.new("L", (s * 2, s * 2), 0)
    ImageDraw.Draw(disque).ellipse([x0 * 2, x0 * 2, (x0 + d) * 2, (x0 + d) * 2], fill=255)
    disque = disque.resize((s, s), Image.LANCZOS)
    fond.paste(Image.new("RGBA", (s, s), BLEU + (255,)), (0, 0), disque)
    # carré arrondi (anticrénelé par suréchantillonnage)
    masque = Image.new("L", (s * 2, s * 2), 0)
    ImageDraw.Draw(masque).rounded_rectangle([0, 0, s * 2 - 1, s * 2 - 1], radius=int(s * 2 * 0.225), fill=255)
    masque = masque.resize((s, s), Image.LANCZOS)
    fond.putalpha(ImageChops.multiply(fond.getchannel("A"), masque))
    return fond


def main():
    os.makedirs(SORTIE, exist_ok=True)
    grande = dessiner(1024)
    grande.resize((512, 512), Image.LANCZOS).save(os.path.join(SORTIE, "amphi-buddy.png"))
    grande.save(os.path.join(SORTIE, "amphi-buddy.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    grande.save(os.path.join(SORTIE, "amphi-buddy.icns"))
    print("Icônes écrites dans", SORTIE)


if __name__ == "__main__":
    sys.exit(main())
