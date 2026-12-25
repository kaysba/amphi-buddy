"""Gemini Notebook : les documents d'un cours à proposer et leur suivi (notebooks.json). Aucun appel réseau."""
import datetime as dt
import json
import os
import unicodedata

from sources import common, revisions
from sources.common import SourceError

SUIVI_FILE = "notebooks.json"
TAILLE_MAX = 200 * 1048576
PLACES = 50                             # offre gratuite ; au-delà, on ne coche plus d'office
RETIRE = "RETIRE"                       # dans le suivi : absent du notebook, l'étudiant l'a enlevé
SANS_ENVOI = ("assign", "forum", "page", "quiz", "link")
ORDRE = ("Examen", "CM", "TD", "TP", "Autre")
TYPES = {                               # table fixe : mimetypes lirait le registre Windows
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "odt": "application/vnd.oasis.opendocument.text", "rtf": "application/rtf", "epub": "application/epub+zip",
    "txt": "text/plain", "md": "text/markdown", "csv": "text/csv",
}


# ── Documents d'un cours ─────────────────────────────────────
def documents_du_cours(cours):
    """Une ligne par fichier à proposer. La clé vient de l'élément Moodle, jamais de l'adresse : elle change avec le fichier."""
    docs = []
    for section in cours.get("sections") or []:
        for it in section.get("items") or []:
            if it.get("kind") in SANS_ENVOI:
                continue
            fichiers = [f for f in it.get("files") or [] if f.get("fileurl")]
            dossier = it.get("kind") == "folder"
            for f in fichiers if dossier else fichiers[:1]:
                nom = str(f.get("name") or it.get("name") or "document")
                mime = TYPES.get(os.path.splitext(nom)[1][1:].lower(), "")
                taille = f.get("size") or 0
                raison = "Ce type de fichier n'est pas accepté." if not mime else \
                    "Il dépasse 200 Mo." if taille > TAILLE_MAX else ""
                docs.append({"cle": f"{it['id']}:{f.get('path') or '/'}{nom}" if dossier else str(it["id"]),
                             "titre": nom if dossier else it.get("name") or nom, "nom": nom,
                             "cat": it.get("category") if it.get("category") in ORDRE else "Autre", "taille": taille,
                             "modifie": f.get("modified") or it.get("modified") or 0, "mime": mime,
                             "url": f["fileurl"], "raison": raison})
    return docs


def etat_de(doc, fiche):
    if doc["raison"]:
        return "refuse"
    suivi = fiche["documents"].get(doc["cle"])
    if not suivi:
        return "nouveau"
    if suivi["etat"] == RETIRE:         # avant « modifié » : sinon un document enlevé serait recoché
        return "retire"
    if (suivi["modifie"], suivi["taille"]) != (doc["modifie"], doc["taille"]):
        return "modifie"
    return {"ACTIVE": "envoye", "FAILED": "echec"}.get(suivi["etat"], "traitement")


def premiers(docs, etats, occupees):
    """Clés des documents dans un de ces `etats`, par type puis les plus récents, tant qu'il reste de la place."""
    choix = sorted((d for d in docs if d["etat"] in etats), key=lambda d: (ORDRE.index(d["cat"]), -d["modifie"]))
    return [d["cle"] for d in choix[:max(0, PLACES - occupees)]]


def coches(docs, occupees):
    """Clés cochées d'office : les nouveaux et les modifiés."""
    return set(premiers(docs, ("nouveau", "modifie"), occupees))


# ── Suivi ────────────────────────────────────────────────────
def lire_suivi():
    """Fichier absent : suivi vide. Illisible : une erreur, sans l'écraser (tout serait renvoyé en double)."""
    try:
        with open(os.path.join(common.CACHE_DIR, SUIVI_FILE), encoding="utf-8") as f:
            suivi = json.load(f)
    except FileNotFoundError:
        return {"version": 1, "comptes": {}}
    except (OSError, ValueError):
        suivi = None
    if not isinstance(suivi, dict) or not isinstance(suivi.get("comptes"), dict):
        raise SourceError(f"Le fichier {SUIVI_FILE} est illisible. Répare-le ou supprime-le dans le dossier de données.")
    return suivi


def ecrire_suivi(suivi):
    common.save_secret(SUIVI_FILE, suivi)


def completer(fiche):
    return {"notebook": "", "auto": False, "documents": {}, "attente": {}, "anciens": [], **(fiche or {})}


def cle_titre(titre):
    """Deux titres qui se confondent à l'écran sont le même."""
    return unicodedata.normalize("NFC", str(titre or "").strip()).casefold()


def promouvoir(fiche, cle, entree, source):
    """Le document est chez Google. La version qu'il remplace, si elle est encore dans le notebook, passe dans les anciens."""
    ancien = fiche["documents"].get(cle)
    if ancien and ancien["etat"] != RETIRE and ancien["source"] != source["name"]:
        fiche["anciens"].append({"titre": ancien["titre"], "source": ancien["source"]})
    fiche["documents"][cle] = {"titre": entree["titre"], "source": source["name"],
                               "etat": source.get("state") or "PROCESSING",
                               "modifie": entree["modifie"], "taille": entree["taille"]}


def rapprocher(fiche, sources, garder=()):
    """Accorde la fiche avec les documents du notebook. `garder` : envois peut-être reçus, à laisser en attente."""
    presentes = {s.get("name"): s for s in sources if s.get("state") != "DELETING"}
    connues = {d["source"] for d in [*fiche["documents"].values(), *fiche["anciens"]]}
    libres = {}
    for nom, source in presentes.items():
        if nom not in connues:
            libres.setdefault(cle_titre(source.get("displayName")), []).append(source)
    attente = {}
    for cle, entree in fiche["attente"].items():
        trouvees = libres.get(cle_titre(entree["titre"]))
        if trouvees:
            promouvoir(fiche, cle, entree, trouvees.pop(0))
        elif cle in garder:
            attente[cle] = entree
    fiche["attente"] = attente
    for suivi in fiche["documents"].values():
        source = presentes.get(suivi["source"])
        suivi["etat"] = (source.get("state") or suivi["etat"]) if source else RETIRE
    fiche["anciens"] = [a for a in fiche["anciens"] if a["source"] in presentes]


def titre_libre(doc, etat, pris):
    """Nom du fichier nettoyé, daté pour une nouvelle version, numéroté s'il est déjà pris."""
    base, ext = os.path.splitext(revisions.nom_sur(doc["nom"]))
    if etat == "modifie":
        base += f" (version du {dt.datetime.fromtimestamp(doc['modifie']):%d-%m-%Y})"
    titre, n = base + ext, 2
    while cle_titre(titre) in pris:
        titre, n = f"{base} ({n}){ext}", n + 1
    return titre
