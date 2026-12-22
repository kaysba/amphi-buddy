"""Emploi du temps ADE via l'export iCal."""
import datetime as dt
import re
import urllib.error
import urllib.parse

from .common import ServiceIndisponible, SourceError, http_get, raison_reseau, statut_en_panne
from .settings import opt

NOT_SET = "ADE_NOT_SET"
DELAI = 30            # ADE est lent à produire un export long
MSG_CONSULTATION = "Ce lien sert à consulter ADE, pas à l'exporter. Utilise « Exporter l'agenda »."
MSG_PAS_EDT = ("Ce lien ne renvoie pas d'emploi du temps. Dans ADE, reprends « Exporter l'agenda » puis « Générer URL », "
               "et copie la nouvelle adresse.")

TYPE_RULES = [
    ("Examen", r"\b(examen|exam|ds|cc|partiel|contr[ôo]le|soutenance|évaluation)\b"),
    ("TP", r"\btp\b"),
    ("TD", r"\btd\b"),
    ("CM", r"\b(cm|amphi|cours magistral)\b"),
    ("Projet", r"\b(sa[ée]|projet|ptut)\b"),
]


class ADE:
    """Le lien est relu à chaque appel : un changement dans Réglages s'applique tout de suite."""

    def events(self, start: dt.date, end: dt.date, url=None):
        url = (url if url is not None else opt("ADE_ICAL_URL")).strip()
        if not url:
            raise SourceError(NOT_SET)
        raw = _download(_with_dates(url, start, end))
        if raw is None:
            raise SourceError("Le lien ADE ne renvoie plus d'emploi du temps. Change-le dans Réglages.")
        if "BEGIN:VCALENDAR" not in raw:
            raise ServiceIndisponible("ADE", "page inattendue", "Si ça dure, vérifie ton lien dans Réglages.")
        events = []
        for ev in parse_ics(raw):
            if not ev.get("start"):
                continue
            if not (start <= ev["start"].date() <= end):
                continue
            events.append(ev)
        events.sort(key=lambda e: e["start"])
        return [_serialize(e) for e in events]

    def tester(self, url, today=None):
        """Vérifie un lien collé dans la page : renvoie le nombre de cours de la semaine en cours.
        Lève SourceError avec un message clair si ce n'est pas un lien d'export."""
        url = url.strip()
        if "direct/index.jsp" in url:
            raise SourceError(MSG_CONSULTATION)
        today = today or dt.date.today()
        lundi = today - dt.timedelta(days=today.weekday())
        dimanche = lundi + dt.timedelta(days=6)
        raw = _download(_with_dates(url, lundi, dimanche))
        if raw is None or "BEGIN:VCALENDAR" not in raw:
            raise SourceError(MSG_PAS_EDT)
        return sum(1 for ev in parse_ics(raw) if ev.get("start") and lundi <= ev["start"].date() <= dimanche)


def _download(url):
    """Texte renvoyé par ADE, ou None s'il refuse le lien (4xx). Panne (5xx, délai, coupure) : ServiceIndisponible."""
    try:
        return http_get(url, timeout=DELAI).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if statut_en_panne(e.code):
            raise ServiceIndisponible("ADE", f"erreur {e.code}")
        return None
    except Exception as e:  # noqa: BLE001 — le message ne reprend jamais l'adresse : elle contient un jeton personnel
        raise ServiceIndisponible("ADE", raison_reseau(e))


def sans_dates(url, ajout=()):
    """Lien ADE sans sa période : ce qui désigne l'emploi du temps, quelle que soit la date où il a été copié."""
    parts = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    q = [(k, v) for k, v in q if k not in ("firstDate", "lastDate", "nbWeeks")] + list(ajout)
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))


def _with_dates(url, start, end):
    """Remplace firstDate/lastDate dans l'URL ADE pour couvrir la période demandée."""
    return sans_dates(url, [("firstDate", start.isoformat()), ("lastDate", end.isoformat())])


def _unescape(v):
    return v.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def _parse_dt(value, params):
    value = value.strip()
    if "VALUE=DATE" in params and len(value) == 8:
        d = dt.datetime.strptime(value, "%Y%m%d")
        return d.astimezone()
    if value.endswith("Z"):
        d = dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        return d.astimezone()  # fuseau local de la machine (Windows et Linux)
    d = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    return d.astimezone()


def parse_ics(text):
    # Dépliage des lignes (RFC 5545)
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line[:1] in (" ", "\t") and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    ev = None
    for line in lines:
        if line == "BEGIN:VEVENT":
            ev = {}
        elif line == "END:VEVENT" and ev is not None:
            yield ev
            ev = None
        elif ev is not None and ":" in line:
            head, value = line.split(":", 1)
            name, *params = head.split(";")
            if name in ("DTSTART", "DTEND"):
                try:
                    ev["start" if name == "DTSTART" else "end"] = _parse_dt(value, ";".join(params))
                except ValueError:
                    pass
            elif name in ("SUMMARY", "LOCATION", "DESCRIPTION", "UID"):
                ev[name.lower()] = _unescape(value).strip()


def _serialize(e):
    title = e.get("summary", "")
    desc_lines = [l.strip() for l in e.get("description", "").split("\n")
                  if l.strip() and not l.strip().startswith("(Export")]
    # ADE met généralement les groupes puis l'enseignant dans la description
    teacher = next((l for l in reversed(desc_lines) if re.match(r"^[A-ZÀ-Ü' -]{2,}(\s[A-ZÀ-Üa-zà-ü' -]+)?$", l)
                    and not re.search(r"\b(BUT|GR|GROUPE|TD|TP|INFO|S\d)\b", l)), "")
    groups = [l for l in desc_lines if l != teacher]
    t = title.lower()
    etype = next((name for name, rx in TYPE_RULES if re.search(rx, t)), "Autre")
    return {
        "uid": e.get("uid", ""),
        "title": title,
        "type": etype,
        "room": e.get("location", "").replace("\\", ""),
        "teacher": teacher.title() if teacher.isupper() else teacher,
        "groups": groups[:4],
        "start": e["start"].isoformat(),
        "end": (e.get("end") or e["start"]).isoformat(),
    }
