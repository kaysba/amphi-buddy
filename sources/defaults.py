"""Valeurs par défaut de toutes les options.

Ordre de priorité (voir sources/settings.py) : réglages faits dans la page (settings.json, dans le dossier de données : sources/chemins.py),
puis config.py s'il existe, puis le profil d'établissement (sources/profils/), puis ces valeurs. Dans le code, lire une option avec opt("NOM").
Les options de config-exemple.py ont ici la même valeur : tests/test_config.py le vérifie.
"""

DEFAULTS = {
    # Réglées dans la page (ou lues dans Moodle) : plus dans config-exemple.py. Un ancien config.py
    # qui les définit encore sert de valeur de départ.
    "PRENOM": "",
    "UNICA_LOGIN": "",
    "ADE_ICAL_URL": "",
    "MAIL_ADRESSE": "",
    "THEME": "system",
    "CALENDAR_KEY": "",   # clé du lien d'export .ics (créée par la page, jamais écrite à la main)
    "ETABLISSEMENT": "unica-iut",   # identifiant d'un profil de sources/profils/ (choisi dans l'assistant)
    # Options avancées (config-exemple.py)
    "MOODLE_URL": "",     # vide : l'adresse vient du profil d'établissement (voir OPTIONS_PROFIL)
    "MOODLE_TOKEN": "",
    "COURS_MASQUES": [],
    "MAIL_NOMBRE": 25,
    "MS_CLIENT_ID": "9e5f94bc-e8a4-4e73-b8be-63364c29d753",
    "MS_TENANT": "organizations",
    "MS_REDIRECT_URI": "https://localhost",
    "NOTES_URL": "",      # vide : l'adresse vient du profil d'établissement
    "NOTES_PDF_TYPE": "short",
    "UPLOAD_MAX": 100 * 1024 * 1024,
    "PORT": 8765,
    "OUVRIR_NAVIGATEUR": True,
    "CACHE_PLANNING": 15 * 60,
    "CACHE_MOODLE": 10 * 60,
    "CACHE_MAILS": 2 * 60,
    "CACHE_NOTES": 15 * 60,
    "MATIERES": [
        {"motif": r"\bsae\b", "nom": "SAÉ", "couleur": "#6C8C4A"},
        {"motif": r"\bsql\b|base.? de donnee|\bbdd\b", "nom": "SQL", "couleur": "#358AB2"},
        {"motif": r"qualite", "nom": "Qualité de dev", "couleur": "#8873B4"},
        {"motif": r"efficace", "nom": "Dev efficace", "couleur": "#3A9371"},
        {"motif": r"systeme", "nom": "Prog système", "couleur": "#A26A9D"},
        {"motif": r"\bweb\b", "nom": "Dev web", "couleur": "#647EBC"},
        {"motif": r"communication", "nom": "Communication pro", "couleur": "#358AB2"},
        {"motif": r"\bdroit\b", "nom": "Droit", "couleur": "#6C8C4A"},
        {"motif": r"proba|statist", "nom": "Probabilités", "couleur": "#8873B4"},
        {"motif": r"manag|gestion", "nom": "Management", "couleur": "#A26A9D"},
        {"motif": r"anglais|english", "nom": "Anglais", "couleur": "#3A9371"},
        {"motif": r"reseau", "nom": "Réseaux", "couleur": "#0D9298"},
        {"motif": r"math|graphe|algebre", "nom": "Maths", "couleur": "#6C8C4A"},
        {"motif": r"cyber|securite", "nom": "Sécurité", "couleur": "#647EBC"},
        {"motif": r"donnee|\bia\b|intelligence", "nom": "Données / IA", "couleur": "#0D9298"},
        {"motif": r"objet|poo|java\b", "nom": "Objet", "couleur": "#358AB2"},
        {"motif": r"portfolio|ppp|projet pers|stage", "nom": "Projet pro", "couleur": "#8873B4"},
    ],
    "COULEURS_SECOURS": ["#647EBC", "#8873B4", "#0D9298", "#A26A9D", "#6C8C4A", "#358AB2", "#3A9371"],
}


# Options qui ne figurent pas dans config-exemple.py (réglées dans la page).
PAGE_SEULEMENT = ("PRENOM", "UNICA_LOGIN", "ADE_ICAL_URL", "MAIL_ADRESSE", "THEME", "CALENDAR_KEY", "ETABLISSEMENT")

# Options dont la valeur vient du profil d'établissement : config-exemple.py les cite en commentaire seulement.
OPTIONS_PROFIL = ("MOODLE_URL", "NOTES_URL")
