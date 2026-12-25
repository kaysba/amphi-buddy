"""Journal de l'application : amphi-buddy.log dans le dossier de données (rotation), et la console quand il y en a une.

Rien de secret n'y entre : tout ce qui est écrit, messages et traces d'erreur compris, passe par masquer(), qui remplace
les mots de passe, jetons, clés et liens personnels (ADE, .ics, fichiers Moodle) par « *** ». Le journal ne reçoit jamais
le corps d'une requête.
"""
import logging
import logging.handlers
import os
import re
import sys
import threading

LOG = logging.getLogger("amphi")
FICHIER = "amphi-buddy.log"
TAILLE_MAX = 512 * 1024      # puis rotation : amphi-buddy.log.1 … .3
ANCIENS = 3

# Paramètres d'URL à ne jamais écrire : clé du .ics (k), jetons Moodle et Microsoft, adresse du fichier Moodle (u),
# lien ADE (data), codes d'autorisation Outlook et Google, identifiants.
_PARAMS = ("k|key|token|wstoken|access_token|refresh_token|id_token|code|state|u|data|password|passwd|pwd|secret|"
           "sig|signature|ticket|execution|code_verifier|client_secret")
_MOTIFS = [
    (re.compile(rf"(?i)((?<![A-Za-z0-9_])(?:{_PARAMS})=)[^&#\s\"'<>]*"), r"\1***"),     # ?k=…, &token=…, « k=… » dans une phrase
    (re.compile(r"(?i)(tokenpluginfile\.php/)[^/\s?]+"), r"\1***"),                       # jeton Moodle dans le chemin
    (re.compile(r"(?i)(authorization:?\s*(?:bearer|basic)\s+)[^\s\"']+"), r"\1***"),
    (re.compile(r"(?i)([\"']?(?:password|passwd|mot_de_passe|token|wstoken|access_token|refresh_token|secret)[\"']?\s*[:=]\s*)"
                r"(\"[^\"]*\"|'[^']*'|[^\s,&}\]]+)"), r"\1***"),                             # {"password": "…"}, password=…
    (re.compile(r"(?i)(anonymous_cal\.jsp\?)\S+"), r"\1***"),                              # lien ADE sans « data= » reconnu
    # Google, reconnaissables seuls : jeton d'accès, jeton de renouvellement, code du projet.
    (re.compile(r"ya29\.[\w.\-]+|(?<![\w/])1//[\w\-]{16,}|GOCSPX-[\w\-]+"), "***"),
]


def masquer(texte):
    """Le texte sans aucun secret reconnaissable."""
    texte = str(texte)
    for motif, remplacement in _MOTIFS:
        texte = motif.sub(remplacement, texte)
    return texte


class _Format(logging.Formatter):
    def format(self, record):
        return masquer(super().format(record))


def configurer(dossier=None, console=True, niveau=logging.INFO):
    """Branche le journal. dossier=None : pas de fichier (mode démo, qui n'écrit rien). Peut être rappelée (tests).
    Le fichier reçoit tout ce que `niveau` laisse passer ; la console seulement les avertissements et erreurs, comme
    avant le journal (le détail y apparaît avec --verbose, c'est-à-dire niveau DEBUG)."""
    for h in list(LOG.handlers):
        LOG.removeHandler(h)
        h.close()
    LOG.setLevel(niveau)
    LOG.propagate = False
    if console and sys.stderr is not None:          # sans console (exe, pythonw) : sys.stderr vaut None
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(_Format("%(message)s"))
        h.setLevel(logging.INFO if niveau <= logging.DEBUG else logging.WARNING)
        LOG.addHandler(h)
    if dossier:
        try:
            os.makedirs(dossier, exist_ok=True)
            h = logging.handlers.RotatingFileHandler(os.path.join(dossier, FICHIER), maxBytes=TAILLE_MAX,
                                                     backupCount=ANCIENS, encoding="utf-8")
            h.setFormatter(_Format("%(asctime)s %(levelname)s %(message)s"))
            LOG.addHandler(h)
        except OSError as e:
            LOG.warning("Journal impossible dans %s : %s", dossier, e)
    return LOG


def installer_crochets():
    """Une exception non rattrapée (fil principal ou autre) finit dans le journal, pas dans le vide."""
    def principal(type_, valeur, trace):
        if issubclass(type_, KeyboardInterrupt):
            return sys.__excepthook__(type_, valeur, trace)
        LOG.critical("Erreur non rattrapée", exc_info=(type_, valeur, trace))

    def fil(args):
        if args.exc_type is not SystemExit:
            LOG.error("Erreur dans le fil %s", getattr(args.thread, "name", "?"),
                      exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = principal
    threading.excepthook = fil
