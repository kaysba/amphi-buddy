"""Aide commune aux tests : une fausse « config.py » le temps d'un test, et l'attente d'un serveur lancé à part."""
import socket
import time
from types import SimpleNamespace

from sources import settings


def attendre_serveur(proc, port, erreurs=None, delai=20):
    """Attend que le serveur lancé dans `proc` accepte les connexions sur `port`. Sinon (mort, ou rien après `delai`
    secondes), tue le processus et échoue avec sa sortie d'erreur : lue dans `erreurs` (fichier) ou dans proc.stderr."""
    fin = time.monotonic() + delai
    while proc.poll() is None and time.monotonic() < fin:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.05)
    code = proc.poll()
    proc.kill()                                  # avant de lire : un processus vivant ne ferme jamais sa sortie
    proc.wait()
    if erreurs is None:
        texte = proc.communicate()[1]
    else:
        erreurs.seek(0)
        texte = erreurs.read()
    etat = f"arrêté avec le code {code}" if code is not None else f"muet après {delai} s"
    raise AssertionError(f"Serveur {etat} sur le port {port}. Sortie d'erreur :\n{texte or '(vide)'}")


def avec_config(test, **options):
    """Remplace config.py par ces options (et vide les réglages de la page) jusqu'à la fin du test."""
    ancienne, anciens = settings.config_actuelle(), settings.tout()
    settings.utiliser_config(SimpleNamespace(**options))
    settings.oublier()

    def remettre():
        settings.utiliser_config(ancienne)
        settings.oublier()
        settings._reglages.update(anciens)
    test.addCleanup(remettre)
