"""Profils d'établissement : tout ce qui est propre à une université ou à un IUT.

Un profil est un fichier JSON de sources/profils/ (des données, sans logique). Il dit quels services
l'établissement a et comment les joindre : connexion, Moodle, emploi du temps, notes, mail.
Un service absent de "services" n'existe pas pour cet établissement.

Ajouter un établissement : écrire sources/profils/<id>.json (le nom du fichier est l'identifiant).
Si un service demande un autre connecteur que ceux qui existent, on ajoute son type dans TYPES
et le code du connecteur ; le reste du dashboard ne change pas.

Ce module ne dépend d'aucun autre : sources/settings.py y lit le profil actif (réglage ETABLISSEMENT).
"""
import json
import os
import re
import urllib.parse

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profils")
DEFAUT = "unica-iut"

# Service -> types de connecteur connus.
TYPES = {
    "connexion": {"cas"},
    "moodle": {"moodle"},
    "edt": {"ade"},
    "notes": {"scodoc-passerelle"},
    "mail": {"outlook"},
}
OBLIGATOIRES = ("connexion", "moodle")

# Options que le profil fournit quand ni la page ni config.py ne les règlent : option -> chemin dans le profil.
OPTIONS = {
    "MOODLE_URL": ("services", "moodle", "url"),
    "NOTES_URL": ("services", "notes", "url"),
}
MANQUE = object()

_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_DOMAINE = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
_CLES = {"id", "nom", "nom_court", "marque", "libelles", "services"}
_CHAMPS = {
    "marque": ("titre", "sous_titre"),
    "libelles": ("compte", "identifiant", "exemple_identifiant"),
}
_CHAMPS_SERVICE = {   # champs obligatoires de chaque service, en plus de "type"
    "connexion": (), "moodle": ("url",), "edt": ("domaine", "site"), "notes": ("url",), "mail": ("domaine",),
}


# ── Validation ──────────────────────────────────────────────
def _texte(v):
    return isinstance(v, str) and bool(v.strip()) and v == v.strip() and all(ord(c) >= 32 for c in v)


def _https(v):
    if not isinstance(v, str):
        return False
    p = urllib.parse.urlsplit(v)
    return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password


def verifier(profil):
    """Liste des problèmes d'un profil (vide si le profil est bon)."""
    if not isinstance(profil, dict):
        return ["le profil doit être un objet JSON"]
    nom = profil.get("id") if isinstance(profil.get("id"), str) else "?"
    pb = []

    def mal(message):
        pb.append(f"{nom} : {message}")

    for cle in sorted(set(profil) - _CLES):
        mal(f"champ inconnu « {cle} »")
    if not (isinstance(profil.get("id"), str) and _ID.fullmatch(profil["id"])):
        mal("id manquant ou invalide (minuscules, chiffres et tirets)")
    for cle in ("nom", "nom_court"):
        if not _texte(profil.get(cle)):
            mal(f"{cle} manquant")
    for groupe, champs in _CHAMPS.items():
        bloc = profil.get(groupe)
        if not isinstance(bloc, dict):
            mal(f"{groupe} manquant")
            continue
        for cle in sorted(set(bloc) - set(champs)):
            mal(f"{groupe}.{cle} : champ inconnu")
        for cle in champs:
            if not _texte(bloc.get(cle)):
                mal(f"{groupe}.{cle} manquant")

    services = profil.get("services")
    if not isinstance(services, dict):
        mal("services manquant")
        return pb
    for s in OBLIGATOIRES:
        if s not in services:
            mal(f"service obligatoire absent : {s}")
    for s, bloc in services.items():
        if s not in TYPES:
            mal(f"service inconnu « {s} »")
            continue
        if not isinstance(bloc, dict):
            mal(f"services.{s} : objet attendu")
            continue
        if bloc.get("type") not in TYPES[s]:
            mal(f"services.{s}.type : {bloc.get('type')!r} inconnu (attendu : {', '.join(sorted(TYPES[s]))})")
        for cle in sorted(set(bloc) - set(_CHAMPS_SERVICE[s]) - {"type"}):
            mal(f"services.{s}.{cle} : champ inconnu")
        for cle in _CHAMPS_SERVICE[s]:
            if cle not in bloc:
                mal(f"services.{s}.{cle} manquant")
        for cle in ("url", "site"):
            if cle in bloc and not _https(bloc[cle]):
                mal(f"services.{s}.{cle} doit être une adresse https://")
        if "domaine" in bloc and not (isinstance(bloc["domaine"], str) and _DOMAINE.fullmatch(bloc["domaine"])):
            mal(f"services.{s}.domaine invalide (minuscules, sans @ ni http)")
    edt = services.get("edt")
    if isinstance(edt, dict) and _https(edt.get("site")) and isinstance(edt.get("domaine"), str):
        hote = (urllib.parse.urlsplit(edt["site"]).hostname or "").lower()
        if hote != edt["domaine"] and not hote.endswith("." + edt["domaine"]):
            mal("services.edt.site doit être dans services.edt.domaine")
    return pb


def verifier_ensemble(profils):
    """Problèmes d'une liste de profils : ceux de chacun, plus les identifiants en double."""
    pb = []
    vus = set()
    for p in profils:
        pb += verifier(p)
        ident = p.get("id") if isinstance(p, dict) else None
        if ident in vus:
            pb.append(f"{ident} : identifiant en double")
        vus.add(ident)
    return pb


# ── Chargement ──────────────────────────────────────────────
def lire_dossier(dossier=DOSSIER):
    """Lit tous les *.json du dossier : [(nom de fichier sans extension, profil)]."""
    out = []
    for nom in sorted(os.listdir(dossier)):
        if nom.endswith(".json"):
            with open(os.path.join(dossier, nom), encoding="utf-8") as f:
                out.append((nom[:-5], json.load(f)))
    return out


def _charger():
    lus = lire_dossier()
    pb = verifier_ensemble([p for _, p in lus])
    pb += [f"{fichier}.json : l'id doit être « {fichier} »" for fichier, p in lus
           if isinstance(p, dict) and p.get("id") != fichier]
    if not any(p.get("id") == DEFAUT for _, p in lus if isinstance(p, dict)):
        pb.append(f"profil par défaut « {DEFAUT} » absent")
    if pb:
        raise RuntimeError("Profils d'établissement invalides (sources/profils/) :\n  " + "\n  ".join(pb))
    return {p["id"]: p for _, p in lus}


PROFILS = _charger()


# ── Lecture ─────────────────────────────────────────────────
def obtenir(ident):
    """Le profil d'identifiant `ident`, ou None."""
    return PROFILS.get(ident) if isinstance(ident, str) else None


def liste():
    """Tous les profils, triés par nom."""
    return sorted(PROFILS.values(), key=lambda p: p["nom"].casefold())


def service(profil, nom):
    return (profil.get("services") or {}).get(nom)


def valeur_option(profil, nom):
    """Valeur qu'un profil donne à une option (MOODLE_URL…), ou MANQUE s'il n'en donne pas."""
    cur = profil
    for cle in OPTIONS.get(nom, ()):
        if not isinstance(cur, dict) or cle not in cur:
            return MANQUE
        cur = cur[cle]
    return cur if nom in OPTIONS else MANQUE


def adresse_mail(profil, login):
    """Adresse étudiante déduite de l'identifiant (identifiant@domaine), ou "" sans service mail."""
    mail = service(profil, "mail")
    return f"{login}@{mail['domaine']}" if mail and login else ""


def message_refus(profil):
    return f"Connexion {profil['nom_court']} refusée : vérifie ton identifiant et ton mot de passe."


def public(profil):
    """Ce que la page a le droit de savoir (liste blanche) : jamais d'adresse de serveur."""
    s = profil["services"]
    services = {nom: {"type": bloc["type"]} for nom, bloc in s.items()}
    if "edt" in s:
        services["edt"]["site"] = s["edt"]["site"]
    if "mail" in s:
        services["mail"]["domaine"] = s["mail"]["domaine"]
    lib = profil["libelles"]
    return {
        "id": profil["id"],
        "nom": profil["nom"],
        "nomCourt": profil["nom_court"],
        "marque": {"titre": profil["marque"]["titre"], "sousTitre": profil["marque"]["sous_titre"]},
        "libelles": {"compte": lib["compte"], "identifiant": lib["identifiant"],
                     "exempleIdentifiant": lib["exemple_identifiant"]},
        "services": services,
    }
