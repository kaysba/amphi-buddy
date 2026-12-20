"""Profils d'établissement : tout ce qui est propre à une université ou à une de ses composantes.

Deux niveaux, des fichiers JSON dans sources/profils/ (des données, sans logique) :

  sources/profils/<université>/universite.json   ce que toute l'université partage : nom, libellés,
                                                 services communs (connexion, Moodle, emploi du temps, mail)
  sources/profils/<université>/<composante>.json  une composante (IUT, faculté, école…) : son nom, sa marque,
                                                 et seulement ce qui lui est propre (par exemple les notes)

Une composante hérite des services de son université. Un service qu'elle déclare remplace celui de
l'université ; mis à null, il n'existe plus pour elle. L'identifiant d'une composante est
« <université>-<fichier> » (unica/iut.json donne unica-iut) : c'est la valeur du réglage ETABLISSEMENT.

Ajouter une composante : écrire sources/profils/<université>/<fichier>.json. Ajouter une université :
créer son dossier avec un universite.json. Si un service demande un autre connecteur que ceux qui existent,
on ajoute son type dans TYPES et le code du connecteur ; le reste du dashboard ne change pas.

Au chargement, une composante et son université sont fusionnées en un profil complet : tout le code lit ce
profil, jamais les fichiers. Ce module ne dépend d'aucun autre : sources/settings.py y lit le profil actif.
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
_CHAMPS_SERVICE = {   # champs obligatoires de chaque service, en plus de "type"
    "connexion": (), "moodle": ("url",), "edt": ("domaine", "site"), "notes": ("url",), "mail": ("domaine",),
}
_LIBELLES = ("compte", "identifiant", "exemple_identifiant")
_MARQUE = ("titre", "sous_titre")


# ── Validation ──────────────────────────────────────────────
def _texte(v):
    return isinstance(v, str) and bool(v.strip()) and v == v.strip() and all(ord(c) >= 32 for c in v)


def _https(v):
    if not isinstance(v, str):
        return False
    p = urllib.parse.urlsplit(v)
    return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password


def _id_valide(v):
    return isinstance(v, str) and bool(_ID.fullmatch(v))


def _groupe(profil, nom, champs, mal):
    bloc = profil.get(nom)
    if not isinstance(bloc, dict):
        mal(f"{nom} manquant")
        return
    for cle in sorted(set(bloc) - set(champs)):
        mal(f"{nom}.{cle} : champ inconnu")
    for cle in champs:
        if not _texte(bloc.get(cle)):
            mal(f"{nom}.{cle} manquant")


def _services(services, mal, obligatoires):
    """Valide un ensemble de services. Pour une composante, un service peut valoir null (« retiré »)."""
    if not isinstance(services, dict):
        mal("services manquant")
        return
    if obligatoires:
        for s in OBLIGATOIRES:
            if s not in services:
                mal(f"service obligatoire absent : {s}")
    for s, bloc in services.items():
        if s not in TYPES:
            mal(f"service inconnu « {s} »")
            continue
        if bloc is None and not obligatoires:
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


def _verifier(profil, cles, ecrire):
    """Contrôles communs : champs connus, id, noms. `ecrire(mal)` ajoute les contrôles propres au type de fichier."""
    if not isinstance(profil, dict):
        return ["le profil doit être un objet JSON"]
    nom = profil.get("id") if isinstance(profil.get("id"), str) else "?"
    pb = []

    def mal(message):
        pb.append(f"{nom} : {message}")

    for cle in sorted(set(profil) - cles):
        mal(f"champ inconnu « {cle} »")
    if not _id_valide(profil.get("id")):
        mal("id manquant ou invalide (minuscules, chiffres et tirets)")
    if not _texte(profil.get("nom")):
        mal("nom manquant")
    ecrire(profil, mal)
    return pb


def verifier_universite(univ):
    """Problèmes d'un fichier universite.json (liste vide si tout va bien)."""
    def propres(u, mal):
        if not _texte(u.get("nom_court")):
            mal("nom_court manquant")
        _groupe(u, "libelles", _LIBELLES, mal)
        _services(u.get("services"), mal, obligatoires=False)
    return _verifier(univ, {"id", "nom", "nom_court", "libelles", "services"}, propres)


def verifier_composante(comp):
    """Problèmes d'un fichier de composante (liste vide si tout va bien)."""
    def propres(c, mal):
        if not _id_valide(c.get("universite")):
            mal("universite manquant ou invalide")
        _groupe(c, "marque", _MARQUE, mal)
        if "services" in c:
            _services(c["services"], mal, obligatoires=False)
    return _verifier(comp, {"id", "universite", "nom", "marque", "services"}, propres)


def verifier(profil):
    """Problèmes d'un profil complet (composante fusionnée avec son université) : liste vide si tout va bien."""
    def propres(p, mal):
        if not _texte(p.get("nom_court")):
            mal("nom_court manquant")
        if not _texte(p.get("composante")):
            mal("composante manquant")
        u = p.get("universite")
        if not (isinstance(u, dict) and _id_valide(u.get("id")) and _texte(u.get("nom"))):
            mal("universite manquant")
        _groupe(p, "marque", _MARQUE, mal)
        _groupe(p, "libelles", _LIBELLES, mal)
        _services(p.get("services"), mal, obligatoires=True)
    return _verifier(profil, {"id", "nom", "nom_court", "marque", "libelles", "services", "universite", "composante"},
                     propres)


# ── Fusion et chargement ────────────────────────────────────
def fusionner(univ, comp):
    """Profil complet d'une composante : ses services par-dessus ceux de l'université (null retire un service)."""
    services = {**univ["services"], **comp.get("services", {})}
    return {
        "id": comp["id"],
        "nom": f"{univ['nom']} · {comp['nom']}",
        "nom_court": univ["nom_court"],
        "marque": comp["marque"],
        "libelles": univ["libelles"],
        "services": {nom: bloc for nom, bloc in services.items() if bloc is not None},
        "universite": {"id": univ["id"], "nom": univ["nom"]},
        "composante": comp["nom"],
    }


def assembler(universites, composantes):
    """(profils complets par identifiant, problèmes) à partir des fichiers lus."""
    pb, univs, profils = [], {}, {}
    for u in universites:
        err = verifier_universite(u)
        pb += err
        if not err:
            if u["id"] in univs:
                pb.append(f"{u['id']} : université en double")
            univs[u["id"]] = u
    for c in composantes:
        err = verifier_composante(c)
        pb += err
        if err:
            continue
        parent = univs.get(c["universite"])
        if parent is None:
            pb.append(f"{c['id']} : université inconnue « {c['universite']} »")
            continue
        profil = fusionner(parent, c)
        err = verifier(profil)
        pb += err
        if profil["id"] in profils:
            pb.append(f"{profil['id']} : identifiant en double")
        elif not err:
            profils[profil["id"]] = profil
    return profils, list(dict.fromkeys(pb))


def lire_dossier(dossier=DOSSIER):
    """([universités], [composantes], [problèmes de nommage]) lus dans dossier/<université>/*.json."""
    universites, composantes, pb = [], [], []
    for sous in sorted(os.listdir(dossier)):
        rep = os.path.join(dossier, sous)
        if not os.path.isdir(rep):
            if sous.endswith(".json"):
                pb.append(f"{sous} : un profil va dans le dossier de son université")
            continue
        if not os.path.isfile(os.path.join(rep, "universite.json")):
            pb.append(f"{sous}/ : universite.json manquant")
        for nom in sorted(os.listdir(rep)):
            if not nom.endswith(".json"):
                continue
            try:
                with open(os.path.join(rep, nom), encoding="utf-8") as f:
                    data = json.load(f)
            except ValueError as e:
                pb.append(f"{sous}/{nom} : JSON illisible ({e})")
                continue
            if nom == "universite.json":
                universites.append(data)
                attendu = sous
            else:
                composantes.append(data)
                attendu = f"{sous}-{nom[:-5]}"
                if isinstance(data, dict) and data.get("universite") != sous:
                    pb.append(f"{sous}/{nom} : universite doit être « {sous} »")
            if isinstance(data, dict) and data.get("id") != attendu:
                pb.append(f"{sous}/{nom} : l'id doit être « {attendu} »")
    return universites, composantes, pb


def _charger():
    universites, composantes, pb = lire_dossier()
    profils, autres = assembler(universites, composantes)
    pb += autres
    if DEFAUT not in profils:
        pb.append(f"profil par défaut « {DEFAUT} » absent")
    if pb:
        raise RuntimeError("Profils d'établissement invalides (sources/profils/) :\n  " + "\n  ".join(pb))
    return profils


PROFILS = _charger()


# ── Lecture ─────────────────────────────────────────────────
def obtenir(ident):
    """Le profil complet d'identifiant `ident`, ou None."""
    return PROFILS.get(ident) if isinstance(ident, str) else None


def liste():
    """Tous les profils complets, triés par nom."""
    return sorted(PROFILS.values(), key=lambda p: p["nom"].casefold())


def universites():
    """Les universités avec leurs composantes : [{id, nom, composantes: [profil, …]}], triées par nom."""
    groupes = {}
    for p in PROFILS.values():
        u = p["universite"]
        groupes.setdefault(u["id"], {"id": u["id"], "nom": u["nom"], "composantes": []})["composantes"].append(p)
    for g in groupes.values():
        g["composantes"].sort(key=lambda p: p["composante"].casefold())
    return sorted(groupes.values(), key=lambda g: g["nom"].casefold())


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
        "universite": dict(profil["universite"]),
        "composante": profil["composante"],
        "marque": {"titre": profil["marque"]["titre"], "sousTitre": profil["marque"]["sous_titre"]},
        "libelles": {"compte": lib["compte"], "identifiant": lib["identifiant"],
                     "exempleIdentifiant": lib["exemple_identifiant"]},
        "services": services,
    }
