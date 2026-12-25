"""Le logo : les images tirées d'assets/logo-source.png (outils/generer_icones.py) et leur place dans l'application.

Lecture avec struct et zlib seulement : Pillow n'est installé que pour construire, pas pour tester.
"""
import http.client
import os
import struct
import threading
import unittest
import zlib

from tests.test_notebook_front import PREAMBULE
from tests.test_page_ds import NodeTest
from tests.test_settings import load_dashboard

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Ce qui suffit à afficher l'image : tout autre bloc (texte, date, profil, provenance) est une métadonnée.
BLOCS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}


def lire(*chemin):
    with open(os.path.join(ROOT, *chemin), "rb") as f:
        return f.read()


def blocs(png):
    assert png[:8] == b"\x89PNG\r\n\x1a\n", "pas un PNG"
    i, sortie = 8, []
    while i < len(png):
        longueur, nom = struct.unpack(">I4s", png[i:i + 8])
        sortie.append((nom, png[i + 8:i + 8 + longueur]))
        i += 12 + longueur
    return sortie


def taille(png):
    return struct.unpack(">II", png[16:24])


def alpha_du_coin(png):
    """Opacité du premier pixel (RGBA 8 bits) : sur la première ligne, aucun filtre PNG ne le modifie."""
    assert png[24:26] == b"\x08\x06", "pas en RGBA 8 bits"
    return zlib.decompress(b"".join(corps for nom, corps in blocs(png) if nom == b"IDAT"))[4]


def images_ico(donnees):
    nombre = struct.unpack("<H", donnees[4:6])[0]
    for k in range(nombre):
        longueur, debut = struct.unpack("<II", donnees[6 + 16 * k + 8:6 + 16 * k + 16])
        yield donnees[debut:debut + longueur]


def images_icns(donnees):
    i = 8
    while i < len(donnees):
        nom, longueur = struct.unpack(">4sI", donnees[i:i + 8])
        if nom != b"TOC ":
            yield donnees[i + 8:i + longueur]
        i += longueur


class FichiersTest(unittest.TestCase):
    def verifier(self, png, cote):
        self.assertEqual(taille(png), (cote, cote))
        self.assertEqual(alpha_du_coin(png), 0, "coin arrondi : transparent")
        self.assertEqual({nom for nom, _ in blocs(png)} - BLOCS, set(), "métadonnées")

    def test_la_source_est_carree_et_sans_metadonnees(self):
        png = lire("assets", "logo-source.png")
        largeur, hauteur = taille(png)
        self.assertEqual(largeur, hauteur)
        self.assertEqual({nom for nom, _ in blocs(png)} - BLOCS, set())

    def test_les_png(self):
        for chemin, cote in ((("assets", "amphi-buddy.png"), 512), (("web", "img", "logo.png"), 96),
                             (("web", "img", "favicon.png"), 48)):
            with self.subTest(image=chemin[-1]):
                self.verifier(lire(*chemin), cote)

    def test_l_ico(self):
        images = list(images_ico(lire("assets", "amphi-buddy.ico")))
        self.assertEqual(sorted(taille(i)[0] for i in images), [16, 24, 32, 48, 64, 128, 256])
        for png in images:
            with self.subTest(cote=taille(png)[0]):
                self.verifier(png, taille(png)[0])

    def test_l_icns(self):
        images = list(images_icns(lire("assets", "amphi-buddy.icns")))
        self.assertLessEqual({32, 64, 128, 256, 512}, {taille(i)[0] for i in images})
        for png in images:
            with self.subTest(cote=taille(png)[0]):
                self.verifier(png, taille(png)[0])


class ApplicationTest(unittest.TestCase):
    def test_le_serveur_sert_le_logo_et_la_favicon(self):
        d = load_dashboard()
        srv = d.Serveur(("127.0.0.1", 0), d.Handler)
        fil = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        fil.start()
        self.addCleanup(lambda: (srv.shutdown(), fil.join(5), srv.server_close()))
        for nom in ("logo.png", "favicon.png"):
            with self.subTest(image=nom):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
                self.addCleanup(c.close)
                c.request("GET", "/img/" + nom)
                r = c.getresponse()
                self.assertEqual((r.status, r.getheader("Content-Type")), (200, "image/png"))
                self.assertEqual(r.read(), lire("web", "img", nom))

    def test_la_favicon_est_un_fichier(self):
        page = lire("web", "index.html").decode("utf-8")
        self.assertIn('<link rel="icon" type="image/png" href="/img/favicon.png">', page)
        self.assertNotIn("data:image", page)


class ArretTest(NodeTest):
    PREAMBULE = """
        const images = [];
        globalThis.Image = class { set src(u) { images.push(u); } };
    """ + PREAMBULE

    def test_le_logo_est_charge_avant_tout_arret(self):
        """Sur un téléphone le menu est masqué : la page « arrêté » demanderait le logo à un serveur déjà éteint."""
        r = self.node("""
            await import("./features/appli/bureau.js");
            dire(images);
        """)
        self.assertEqual(r, ["/img/logo.png"])


if __name__ == "__main__":
    unittest.main()
