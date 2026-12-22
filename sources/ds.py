"""Détection des DS dans l'emploi du temps : même règle que le carré « DS à venir » de l'accueil.

DS_RE doit rester identique à celle de web/js/core/ds.js (tests/test_calendar.py compare les deux).
"""
import datetime as dt
import re

# Un créneau est un DS si son titre contient « DS » (avec numéro éventuel) comme mot entier : pas ADS, DSI, Deds.
DS_RE = re.compile(r"(^|[\s\-–(])DS\d*(?=$|[\s\-–:)])", re.I)

JOURS = 60   # période couverte, comme le carré de l'accueil


def is_ds(titre):
    return bool(DS_RE.search(str(titre or "")))


def upcoming_ds(events, now=None):
    """DS en cours ou à venir, sans doublons (ADE renvoie parfois un créneau par groupe), du plus proche au plus lointain.
    events : créneaux sérialisés par sources/ade.py (start et end en ISO 8601 avec fuseau)."""
    now = now or dt.datetime.now().astimezone()
    seen, out = set(), []
    for e in sorted(events, key=lambda e: e["start"]):
        if not is_ds(e.get("title")) or dt.datetime.fromisoformat(e["end"]) <= now:
            continue
        k = f"{e['title'].strip().lower()}|{e['start']}"
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out
