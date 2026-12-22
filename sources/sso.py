"""Connexion au CAS de l'université, commune à Moodle et à la passerelle de notes."""
import html
import threading
import urllib.parse

from .common import (ERREURS_RESEAU, ServiceIndisponible, SourceError, parse_html, raison_reseau,
                     statut_en_panne)
from .settings import refus_connexion

_guard = threading.Lock()
CAS = "La connexion de l'université"


class Refus(SourceError):
    """Le CAS n'accepte pas l'identifiant ou le mot de passe."""


class EtapeRequise(Refus):
    """Le mot de passe est parti, mais le CAS affiche autre chose que le site demandé (mot de passe à changer, double
    authentification, message à valider). Comme un refus : on ne le renvoie pas tout seul."""


def _lock_for(session):
    """Un verrou par session : si Moodle et Notes se connectent en même temps, le second
    attend la fin du premier et profite du cookie du CAS au lieu de renvoyer le mot de passe."""
    with _guard:
        if not hasattr(session, "sso_lock"):
            session.sso_lock = threading.Lock()
        return session.sso_lock


def submit_form(session, url, form, fields):
    action = urllib.parse.urljoin(url, html.unescape(form["action"])) if form["action"] else url
    if form["method"] == "post":
        return session.request(action, data=fields)
    sep = "&" if "?" in action else "?"
    return session.request(action + sep + urllib.parse.urlencode(fields))


def cas_login(session, start_url, login, password, done, follow_link=None, refused=None, service=CAS):
    """Part de start_url, suit les redirections, remplit le formulaire contenant un mot de passe
    et soumet les formulaires auto-postés (SAML, relais SSO), jusqu'à ce que done(url) soit vrai.

    follow_link(url, page) peut renvoyer un lien à suivre (bouton CAS d'un site) ou None.
    Renvoie (url, corps) de la dernière page ; l'appelant vérifie done(url) si l'arrêt est suspect.
    Lève Refus(refused) si le CAS redemande le mot de passe après l'avoir reçu
    (par défaut : « Connexion <établissement> refusée… », d'après le profil actif).
    Lève ServiceIndisponible dès qu'une page répond par une panne : aucun mot de passe n'est envoyé ensuite.
    `service` nomme le site de départ ; les autres hôtes sont ceux de la connexion de l'université."""
    refused = refused or refus_connexion()
    depart = urllib.parse.urlsplit(start_url).hostname

    def aller(cible, requete):
        nom = lambda adresse: service if urllib.parse.urlsplit(adresse).hostname == depart else CAS
        try:
            status, url, headers, body = requete()
        except ERREURS_RESEAU as e:
            raise ServiceIndisponible(nom(cible), raison_reseau(e))
        if statut_en_panne(status):
            raise ServiceIndisponible(nom(url), f"erreur {status}")
        return url, body

    with _lock_for(session):
        url, body = aller(start_url, lambda: session.request(start_url))
        password_sent = 0
        for _ in range(15):
            if done(url):
                break  # connecté
            page = parse_html(body)

            # 1. Sur le site visé : suivre le bouton CAS / SSO
            link = follow_link(url, page) if follow_link else None
            if link:
                suivant = urllib.parse.urljoin(url, html.unescape(link))
                url, body = aller(suivant, lambda: session.request(suivant))
                continue

            # 2. Formulaire avec mot de passe : on le remplit
            form = next((f for f in page.forms if any(i["type"] == "password" for i in f["inputs"])), None)
            if form:
                if password_sent >= 1:
                    raise Refus(refused)
                fields = {}
                user_field = None
                for i in form["inputs"]:
                    if not i["name"]:
                        continue
                    if i["type"] == "password":
                        fields[i["name"]] = password
                    elif i["type"] in ("text", "email") and user_field is None:
                        user_field = i["name"]
                        fields[i["name"]] = login
                    elif i["type"] in ("hidden",):
                        fields[i["name"]] = i["value"]
                    elif i["type"] == "submit" and i["name"] and i["name"] not in fields:
                        fields[i["name"]] = i["value"]
                password_sent += 1
                url, body = aller(url, lambda: submit_form(session, url, form, fields))
                continue

            # 3. Formulaire auto-posté (SAML, relais SSO)
            auto = next((f for f in page.forms if f["inputs"] and all(
                i["type"] in ("hidden", "submit") for i in f["inputs"])), None)
            if auto:
                fields = {i["name"]: i["value"] for i in auto["inputs"] if i["name"] and i["type"] == "hidden"}
                url, body = aller(url, lambda: submit_form(session, url, auto, fields))
                continue
            break
        if password_sent and not done(url) and urllib.parse.urlsplit(url).hostname != depart:
            raise EtapeRequise("La connexion de l'université demande une étape à faire dans le navigateur (mot de passe "
                               "à changer, double authentification, message à valider). Fais-la sur le site de "
                               "l'université, puis réessaie.")
        return url, body
