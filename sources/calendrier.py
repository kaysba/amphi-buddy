"""Export iCalendar (RFC 5545) : DS à venir et dates limites des devoirs non rendus.

Le fichier ne contient que le titre, la date, la salle et le lien Moodle du devoir :
ni lien ADE, ni nom d'enseignant, ni note.
"""
import datetime as dt
import hashlib

from .ds import JOURS, upcoming_ds  # noqa: F401  (JOURS : période exportée)

# Ancien nom de l'application (« iut-dashboard »), gardé volontairement : il fait partie de l'UID de chaque
# événement (« devoir-1@iut-dashboard »). Le changer ferait apparaître en double tous les DS et devoirs
# chez ceux qui sont abonnés au calendrier. Il sert aussi au PRODID du fichier. Ne pas renommer.
DOMAINE_UID = "iut-dashboard"
NON_RENDUS = ("a_rendre", "brouillon")


def echapper(texte):
    """Échappement d'une valeur TEXT : \\ ; , et retours à la ligne."""
    return (str(texte).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def plier(ligne):
    """Coupe une ligne en morceaux de 75 octets au plus (UTF-8), sans couper un caractère.
    Les lignes de continuation commencent par une espace, comptée dans les 75 octets."""
    out, cur, taille, maxi = [], "", 0, 75
    for c in ligne:
        n = len(c.encode("utf-8"))
        if taille + n > maxi:
            out.append(cur)
            cur, taille, maxi = " ", 1, 75
        cur += c
        taille += n
    out.append(cur)
    return out


def _utc(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def uid_ds(e):
    h = hashlib.sha256(f"{e['title'].strip().lower()}|{e['start']}".encode("utf-8")).hexdigest()[:16]
    return f"ds-{h}@{DOMAINE_UID}"


def uid_devoir(a):
    return f"devoir-{a['id']}@{DOMAINE_UID}"


def _veille_18h(due):
    """La veille de l'échéance à 18 h, heure locale."""
    local = due.astimezone()
    return (local - dt.timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)


def _alarme(trigger, texte):
    return ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{echapper(texte)}", trigger, "END:VALARM"]


def evenements_ds(events, now):
    out = []
    for e in upcoming_ds(events, now):
        lignes = ["BEGIN:VEVENT", f"UID:{uid_ds(e)}",
                  f"DTSTART:{_utc(dt.datetime.fromisoformat(e['start']))}",
                  f"DTEND:{_utc(dt.datetime.fromisoformat(e['end']))}",
                  f"SUMMARY:{echapper(e['title'].strip())}"]
        if (e.get("room") or "").strip():
            lignes.append(f"LOCATION:{echapper(e['room'].strip())}")
        out.append(lignes + ["CATEGORIES:DS", "END:VEVENT"])
    return out


def evenements_devoirs(assignments, now):
    out = []
    for a in sorted(assignments, key=lambda a: (a.get("due") or 0, a["id"])):
        if a.get("status") not in NON_RENDUS or not a.get("due"):
            continue
        due = dt.datetime.fromtimestamp(a["due"], dt.timezone.utc)
        if due <= now:
            continue
        titre = f"À rendre : {a['name']}" + (f" ({a['courseShort']})" if a.get("courseShort") else "")
        lignes = ["BEGIN:VEVENT", f"UID:{uid_devoir(a)}", f"DTSTART:{_utc(due)}", f"SUMMARY:{echapper(titre)}"]
        url = str(a.get("url") or "")
        if url.startswith(("https://", "http://")):
            lignes += [f"URL:{url}", f"DESCRIPTION:{echapper('Devoir sur Moodle : ' + url)}"]
        lignes.append("CATEGORIES:Devoir")
        lignes += _alarme(f"TRIGGER;VALUE=DATE-TIME:{_utc(_veille_18h(due))}", f"Demain : {titre}")
        lignes += _alarme("TRIGGER:-PT2H", f"Dans 2 h : {titre}")
        out.append(lignes + ["END:VEVENT"])
    return out


def calendrier(ds_events, assignments, now=None):
    """Texte du fichier .ics (lignes CRLF, pliées à 75 octets)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    stamp = f"DTSTAMP:{_utc(now)}"
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{DOMAINE_UID}//Calendrier IUT//FR",
              "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:IUT : DS et devoirs",
              "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for ev in evenements_ds(ds_events, now) + evenements_devoirs(assignments, now):
        lignes += ev[:2] + [stamp] + ev[2:]
    lignes.append("END:VCALENDAR")
    return "".join(p + "\r\n" for ligne in lignes for p in plier(ligne))
