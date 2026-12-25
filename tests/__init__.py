"""Garde-fou de toute la suite : aucun test ne contacte Google.

Une connexion vers google.com ou googleapis.com lève GoogleInterdit et fait échouer le test en cours, même si le code testé
attrape l'erreur (elle ne dérive pas d'Exception, et elle est aussi notée)."""
import http.client
import socket
import unittest

DOMAINES_INTERDITS = ("google.com", "googleapis.com")
VISES = []                      # noms visés depuis le début de la suite


class GoogleInterdit(BaseException):
    pass


def _refuser_google(hote):
    nom = (hote.decode("ascii", "replace") if isinstance(hote, bytes) else str(hote or "")).lower().rstrip(".")
    if any(nom == d or nom.endswith("." + d) for d in DOMAINES_INTERDITS):
        VISES.append(nom)
        raise GoogleInterdit(f"un test a visé {nom}")


_resoudre, _requete, _lancer = socket.getaddrinfo, http.client.HTTPConnection.putrequest, unittest.TestCase.run


def _getaddrinfo(host, *args, **kwargs):
    _refuser_google(host)
    return _resoudre(host, *args, **kwargs)


def _putrequest(self, method, url, *args, **kwargs):
    _refuser_google(self._tunnel_host or self.host)      # derrière un proxy, seul le proxy serait résolu
    return _requete(self, method, url, *args, **kwargs)


def _run(self, result=None):
    avant = len(VISES)
    issue = _lancer(self, result)
    if len(VISES) > avant and issue is not None:
        issue.addFailure(self, (AssertionError, AssertionError(f"Google visé : {VISES[avant:]}"), None))
    return issue


socket.getaddrinfo = _getaddrinfo
http.client.HTTPConnection.putrequest = _putrequest
unittest.TestCase.run = _run
