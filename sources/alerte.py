"""Dire à l'utilisateur qu'Amphi Buddy n'a pas pu démarrer, même sans console.

Sans console (double-clic sur l'exe, pythonw, raccourci), une erreur au démarrage ne se voit nulle part : « rien ne se
passe ». Solution retenue : une page HTML écrite dans le dossier temporaire et ouverte dans le navigateur par défaut.
  - le navigateur est la seule chose dont Amphi Buddy dépend déjà sur les trois systèmes : aucune dépendance de plus ;
  - une boîte de dialogue native demanderait du code propre à chaque système (MessageBox, osascript, zenity que Linux n'a
    pas toujours), et tkinter alourdit l'exe et manque sur certains Linux ;
  - le dossier temporaire est toujours accessible en écriture, même quand c'est le dossier de données qui pose problème.
Le message va aussi dans le journal et sur la console s'il y en a une. Module sans dépendance : il doit marcher même
quand le reste de l'application ne se charge pas.
"""
import html
import os
import sys
import pathlib
import tempfile
import webbrowser

try:
    from sources.journal import LOG, masquer
except Exception:  # noqa: BLE001 — dernier recours : on ne doit jamais échouer ici
    LOG = None

    def masquer(texte):
        return str(texte)

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Amphi Buddy : démarrage impossible</title>
<style>body{{font:16px/1.55 system-ui,sans-serif;max-width:640px;margin:12vh auto;padding:0 20px;color:#151a35}}
h1{{font-size:26px;font-weight:600}}pre{{background:#f3f4f9;padding:12px;border-radius:10px;overflow:auto;font-size:13px}}
small{{color:#566}}</style></head><body><h1>Amphi Buddy n'a pas pu démarrer</h1><p>{message}</p>{details}
<p><small>Tu peux fermer cet onglet.{journal}</small></p></body></html>"""


def fichier_page():
    return os.path.join(tempfile.gettempdir(), "amphi-buddy-erreur.html")


def afficher(message, details="", journal="", ouvrir=True):
    """Écrit le message (journal, console, page ouverte dans le navigateur). Retourne le chemin de la page, ou None."""
    message, details = masquer(message), masquer(details)
    if LOG is not None:
        LOG.error("%s%s", message, f"\n{details}" if details else "")
    elif sys.stderr is not None:
        print(message, file=sys.stderr)
    corps = PAGE.format(
        message=html.escape(message).replace("\n", "<br>"),
        details=f"<pre>{html.escape(details)}</pre>" if details else "",
        journal=f" Détails dans le journal : {html.escape(journal)}." if journal else "")
    chemin = fichier_page()
    try:
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(corps)
    except OSError:
        return None
    if ouvrir:
        try:
            webbrowser.open(pathlib.Path(chemin).as_uri())
        except Exception:  # noqa: BLE001 — pas de navigateur : le journal et la console ont le message
            pass
    return chemin
