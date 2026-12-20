# ─────────────────────────────────────────────────────────────
#  Options avancées d'Amphi Buddy (FACULTATIF)
#
#  Tu n'as PAS besoin de ce fichier : tout se règle dans la page web
#  (assistant au premier lancement, puis page Réglages).
#
#  Ce fichier documente les options avancées. Le dashboard ne le lit pas.
#  Pour en changer une, crée un fichier config.py et recopie-y seulement les
#  lignes voulues. Où le mettre : à côté de dashboard.py si tu lances les
#  sources ; dans le dossier de données si tu utilises l'application (exe) :
#  %APPDATA%\Amphi Buddy (Windows), ~/Library/Application Support/Amphi Buddy
#  (macOS), ~/.local/share/amphi-buddy (Linux).
#  Une option réglée dans la page
#  passe avant config.py ; une option absente prend sa valeur par défaut.
#  config.py est dans .gitignore : ne le pousse jamais sur Git.
# ─────────────────────────────────────────────────────────────

# ── Établissement ────────────────────────────────────────────
# L'établissement se choisit dans l'assistant du premier lancement. Ses adresses (Moodle, notes), son
# domaine ADE et ses libellés viennent d'un profil de sources/profils/. Les deux lignes qui suivent
# remplacent l'adresse du profil si tu les écris dans config.py ; ici elles restent en commentaire.
# ETABLISSEMENT = "unica-iut"
# MOODLE_URL = "https://moodle.exemple.fr"
# NOTES_URL = "https://notes.exemple.fr"

# ── Moodle ───────────────────────────────────────────────────
# Plan B si la connexion automatique échoue (double authentification, etc.) :
# colle ici ton jeton « Moodle mobile web service ».
# Voir le README, section « Jeton Moodle manuel ».
MOODLE_TOKEN = ""

# Cours à masquer (mots présents dans le nom, insensible à la casse). Aussi dans Réglages > Affichage.
COURS_MASQUES = []        # ex : ["Espace étudiants", "Bibliothèque"]

# ── Mails (Outlook / Microsoft 365) ──────────────────────────
# L'adresse mail et le lien ADE se règlent dans la page (assistant, puis Réglages).
MAIL_NOMBRE = 25          # nombre de mails récents à afficher

# Application OAuth utilisée pour se connecter à Outlook.
# Par défaut : l'identifiant public de Thunderbird, que l'université
# documente déjà pour la messagerie. Ne change que si tu sais pourquoi.
MS_CLIENT_ID = "9e5f94bc-e8a4-4e73-b8be-63364c29d753"
MS_TENANT = "organizations"
# Adresse de retour acceptée par Microsoft pour cette application (ne pas changer).
MS_REDIRECT_URI = "https://localhost"

# ── Notes (passerelle ScoDoc de l'IUT) ───────────────────────
# Type de relevé PDF demandé à la passerelle (paramètre « type » de services/bulletin_PDF.php).
NOTES_PDF_TYPE = "short"

# ── Serveur local ────────────────────────────────────────────
# Taille maximale (octets) d'un envoi de fichiers depuis le dashboard, quelle que soit la limite du devoir.
UPLOAD_MAX = 100 * 1024 * 1024
PORT = 8765               # aussi dans Réglages > Avancé
OUVRIR_NAVIGATEUR = True

# Durée de cache (secondes) avant de redemander les données
CACHE_PLANNING = 15 * 60
CACHE_MOODLE = 10 * 60
CACHE_MAILS = 2 * 60
CACHE_NOTES = 15 * 60

# ── Couleurs par matière (aussi dans Réglages > Couleurs des matières) ──
# motif = expression régulière, sans accents ni majuscules, la première qui correspond gagne.
# Une matière sans motif correspondant prend une couleur de COULEURS_SECOURS.
MATIERES = [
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
]
COULEURS_SECOURS = ["#647EBC", "#8873B4", "#0D9298", "#A26A9D", "#6C8C4A", "#358AB2", "#3A9371"]
