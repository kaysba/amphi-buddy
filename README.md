# Amphi Buddy

**Amphi Buddy** est ton tableau de bord d'étudiant, sur une seule page : emploi du temps ADE, cours et documents Moodle, devoirs à rendre, notes et derniers mails.

Établissement pris en charge pour l'instant : **Université Côte d'Azur · IUT Nice Côte d'Azur**. D'autres pourront s'ajouter : voir [Ajouter un établissement](#ajouter-un-établissement).

Tout tourne **sur ton ordinateur**. Rien n'est envoyé ailleurs que vers Moodle, ADE, la passerelle de notes de l'IUT et Microsoft (pour les mails).

---

## Installation

Amphi Buddy est une vraie application : tu la télécharges, tu double-cliques, elle s'ouvre dans ton navigateur. Pas de fenêtre noire, pas besoin d'installer Python. Elle ne tourne qu'en un seul exemplaire (un deuxième double-clic rouvre simplement le premier), et on la quitte depuis **Réglages → Quitter Amphi Buddy**.

1. Va sur la page **[Releases](https://github.com/kaysba/amphi-buddy/releases)** et télécharge le fichier de ton système, dans la dernière version :
   - Windows : `Amphi-Buddy-…-Windows.zip`
   - macOS : `Amphi-Buddy-…-macOS.zip` (Mac avec puce Apple ; sur un Mac Intel, passe par [l'installation depuis les sources](#installer-depuis-les-sources-avec-python))
   - Linux : `Amphi-Buddy-…-Linux.tar.gz`
2. Décompresse l'archive dans un dossier à toi (Documents, Applications…). Ne lance pas l'exe depuis l'archive ouverte.
3. Lance-la :
   - **Windows** : ouvre le dossier `amphi-buddy` et double-clique `amphi-buddy.exe`.
   - **macOS** : double-clique `Amphi Buddy.app`.
   - **Linux** : `chmod +x amphi-buddy/amphi-buddy` (une seule fois), puis `./amphi-buddy/amphi-buddy`.
4. Suis l'assistant (voir [plus bas](#4-suivre-lassistant)). Pour la lancer ensuite sans rouvrir le dossier : **Réglages → Créer un raccourci sur le bureau** (bureau et menu des applications).

### Premier lancement : les avertissements du système

L'application n'est pas **signée** (une signature coûte plusieurs centaines d'euros par an) : Windows et macOS se méfient donc des applications qu'ils ne connaissent pas. Ce n'est pas un signe de virus, mais vérifie que tu l'as bien téléchargée depuis la page Releases de ce dépôt.

- **Windows, « Windows a protégé votre ordinateur » (SmartScreen)** : clique sur **Informations complémentaires**, puis sur **Exécuter quand même**. Il ne le redemande plus ensuite. Si le fichier a été bloqué à l'extraction : clic droit sur le `.zip` téléchargé → **Propriétés** → coche **Débloquer** → OK, puis décompresse de nouveau.
- **macOS, « ne peut pas être ouvert car son développeur ne peut pas être vérifié »** : clic droit (ou Ctrl + clic) sur `Amphi Buddy.app` → **Ouvrir** → **Ouvrir**. Si macOS la déclare « endommagée », ouvre le Terminal et tape `xattr -dr com.apple.quarantine "/chemin/vers/Amphi Buddy.app"`, puis relance.
- **Linux** : si rien ne se lance, c'est presque toujours le droit d'exécution : `chmod +x amphi-buddy/amphi-buddy`.

### Mon antivirus signale le fichier (faux positif)

Les applications Python empaquetées sont parfois prises à tort pour des virus, surtout quand elles sont récentes et peu téléchargées. Ce qu'il faut faire :

1. Vérifie que le fichier vient bien de la page Releases de ce dépôt.
2. Ajoute le dossier `amphi-buddy` aux exclusions de ton antivirus (Windows : *Sécurité Windows → Protection contre les virus → Gérer les paramètres → Exclusions*), ou restaure-le depuis la quarantaine.
3. Signale le faux positif à l'éditeur de l'antivirus (Microsoft : <https://www.microsoft.com/wdsi/filesubmission>) : c'est ce qui le corrige pour tout le monde.
4. Si tu préfères ne rien exécuter de précompilé : tout le code est dans ce dépôt, et l'[installation depuis les sources](#installer-depuis-les-sources-avec-python) donne exactement le même programme.

### Où sont mes données ?

Réglages, jetons de session et journal sont dans un dossier à toi, qui ne change pas quand tu mets à jour l'application :

| Système | Dossier |
|---|---|
| Windows | `%APPDATA%\Amphi Buddy` |
| macOS | `~/Library/Application Support/Amphi Buddy` |
| Linux | `$XDG_DATA_HOME/amphi-buddy`, sinon `~/.local/share/amphi-buddy` |

- **Mettre à jour** : télécharge la nouvelle version et remplace l'ancien dossier. Tes réglages sont conservés.
- **Journal** : `amphi-buddy.log` dans ce dossier (rotation automatique). Il ne contient jamais de mot de passe, de jeton ni de lien personnel. Joins-le si tu signales un problème.
- **Tout effacer** : **Réglages → Tout effacer de cet ordinateur**.
- **Désinstaller** : supprime le dossier de l'application, le raccourci, et le dossier de données ci-dessus.
- `config.py` (facultatif, options avancées) : dans le dossier de données avec l'application ; à côté de `dashboard.py` avec les sources.

---

## Installer depuis les sources (avec Python)

C'est le même programme que l'application, lancé par Python : utile sur un Mac Intel, pour lire le code ou le modifier. **Aucune connaissance en code nécessaire** : quatre étapes.

### 1. Télécharger Amphi Buddy

Le projet est sur GitHub : <https://github.com/kaysba/amphi-buddy>. Sur cette page, clique sur le bouton vert **Code**, puis **Download ZIP**. Ouvre le fichier téléchargé et **extrais-le** (clic droit → « Extraire tout » sous Windows ; double-clic sur macOS) dans un dossier facile à retrouver, par exemple tes Documents.

Si tu connais git, tu peux plutôt cloner le dépôt :

```bash
git clone https://github.com/kaysba/amphi-buddy.git
```

L'ancienne adresse du projet (`https://github.com/kaysba/iut-dashboard`) redirige vers celle-ci : un clone ou un lien qui l'utilise encore continue de marcher.

### 2. Installer Python (si tu ne l'as pas déjà)

Le dashboard a besoin de **Python 3.8 ou plus récent**, un programme gratuit.

- **Windows / macOS** : télécharge-le sur [python.org/downloads](https://www.python.org/downloads/) et installe-le. Sous Windows, **coche la case « Add python.exe to PATH »** en bas de la première fenêtre de l'installation.
- **Linux** : Python est en général déjà là (sinon : `sudo apt install python3`).

Pas sûr ? Passe directement à l'étape 3 : si Python manque, le lanceur te le dit et te donne le lien.

### 3. Double-cliquer sur le lanceur

| Système | Fichier à double-cliquer |
|---|---|
| Windows | `lancer.bat` |
| macOS | `lancer.command` (la première fois : clic droit → **Ouvrir**, puis **Ouvrir** à nouveau, car macOS bloque les fichiers téléchargés) |
| Linux | `lancer.sh` (ou dans un terminal : `./lancer.sh`) |

Une fenêtre noire s'ouvre : **laisse-la ouverte** tant que tu utilises le dashboard (la fermer arrête le dashboard). Ton navigateur s'ouvre tout seul sur `http://localhost:8765`.

### 4. Suivre l'assistant

Au premier lancement, un assistant en quatre étapes s'affiche. Seule la connexion (étape 2) est obligatoire.

**Étape 1 : ton établissement.** Choisis ton université, puis ta composante (IUT, faculté…) dans deux listes : le dashboard règle tout seul Moodle, l'emploi du temps, les notes et les mails. Pour l'instant il n'y a que l'IUT Nice Côte d'Azur, déjà sélectionné ; d'autres composantes arriveront plus tard. Ton choix n'est enregistré que quand ta connexion réussit.

![Étape 1 de l'assistant : choix de l'établissement](docs/captures/etablissements/etablissement-1280-clair.png)

**Étape 2 : ton compte.** Ton identifiant et ton mot de passe de l'établissement (UniCA, pour l'instant). Ton prénom et ton adresse mail sont lus dans ton profil Moodle : rien d'autre à remplir.

![Étape 2 de l'assistant : identifiant et mot de passe](docs/captures/assistant-1-compte.png)

**Étape 3 : ton emploi du temps.** Clique sur **Ouvrir ADE**, puis :

1. Affiche ton emploi du temps dans ADE.
2. Clique sur l'icône **Exporter l'agenda** (un calendrier avec une flèche).
3. Choisis une période quelconque, puis **Générer URL**.
4. Copie l'adresse obtenue (elle contient `anonymous_cal.jsp`) et colle-la dans l'assistant.

Le dashboard vérifie le lien tout de suite et affiche le nombre de cours trouvés cette semaine. Le lien `direct/index.jsp` de la barre d'adresse d'ADE ne marche pas : il sert à consulter, pas à exporter. Tu peux aussi passer cette étape et ajouter le lien plus tard dans **Réglages**.

![Étape 3 de l'assistant : lien ADE vérifié, 15 cours trouvés cette semaine](docs/captures/assistant-2-emploi-du-temps.png)

**Étape 4 : tes mails (facultatif).** Vérifie ton adresse, puis connecte Outlook (voir [Mails Outlook](#mails-outlook) plus bas). Tu peux passer : la page **Mails** te le reproposera.

![Étape 4 de l'assistant : adresse mail et connexion Outlook](docs/captures/assistant-3-mails.png)

C'est fini : l'accueil s'ouvre. Les fois suivantes, double-clique simplement sur le lanceur.

> Pour essayer sans compte : `python3 dashboard.py --demo` (Windows : `py dashboard.py --demo`) affiche le dashboard avec des données fictives, et `--demo --setup` montre l'assistant.

---

## Réglages

Tout se change dans la page **Réglages** (en bas de la barre latérale, ou dans la barre du bas sur téléphone). Chaque changement est enregistré tout de suite.

- **Compte** : établissement, identifiant, prénom, **Se déconnecter**. Quand plusieurs établissements existeront, **Changer…** efface tout (session et réglages, car le lien ADE et la session ne valent que pour l'établissement) puis relance l'assistant.
- **Emploi du temps** : ton lien ADE, affiché masqué (`…anonymous_cal.jsp?data=3eee…0aeeb`) car il contient un jeton personnel. **Changer** le vérifie de la même façon que l'assistant.
- **Mails** : adresse, état de la connexion Outlook, **Connecter** ou **Déconnecter**.
- **Couleurs des matières** : une couleur par matière, et **Couleurs par défaut**. La section repliée **Avancé** permet de modifier les motifs qui reconnaissent chaque matière.
- **Affichage** : thème (système, clair, sombre) et cours Moodle à masquer (un mot par ligne).
- **Avancé** : durées de cache et port (pris en compte au prochain lancement).
- **Tout effacer de cet ordinateur** : supprime la session, les jetons et tous les réglages ; l'assistant revient.

![Page Réglages](docs/captures/reglages.png)

### Connexion et « Se souvenir de moi »

- **Sans « Se souvenir de moi »** : la session reste en mémoire et s'efface à l'arrêt. Au prochain lancement, il faudra te reconnecter.
- **Avec « Se souvenir de moi »** : une session Moodle et Outlook est gardée dans [ton dossier de données](#où-sont-mes-données-) pour ne pas te reconnecter. **Ton mot de passe n'est jamais enregistré**, seulement des jetons d'accès.
- **Se déconnecter** efface la session et les jetons, mais **garde tes réglages** (lien ADE, couleurs…) : tu les retrouves à la connexion suivante.

À la connexion, le dashboard passe par le CAS de l'université, récupère un **jeton Moodle** (le même que l'app mobile Moodle), puis n'utilise plus que ce jeton.

### Mails Outlook

Ta messagerie `@etu.unice.fr` est sur Microsoft 365, qui **refuse le mot de passe** pour lire les mails depuis un programme. La connexion se fait donc une seule fois :

1. Étape 3 de l'assistant, page **Mails** ou **Réglages → Mails** → **Ouvrir la connexion Microsoft**, connecte-toi dans le nouvel onglet.
2. À la fin, l'onglet affiche « La connexion a échoué » (adresse `https://localhost/?code=…`). C'est normal : la connexion a réussi.
3. Dans cet onglet : barre d'adresse, **Ctrl+A**, **Ctrl+C**. Reviens sur le dashboard et colle (**Ctrl+V**) : la validation est automatique.

Le jeton se renouvelle ensuite tout seul (environ 90 jours sans utilisation avant expiration). Microsoft n'autorise pas de retour automatique vers le dashboard pour cette application, d'où le collage.

### Notes (Passerelle ScoDoc)

Les notes viennent de la passerelle de l'IUT, dont l'adresse est dans le profil de ton établissement. Aucun réglage n'est nécessaire.

- À la connexion, le dashboard ouvre aussi la session des notes avec le même compte UniCA (même cookie CAS que Moodle, le mot de passe n'est envoyé qu'une fois).
- **Rien n'est écrit sur le disque** : ni notes, ni mot de passe. Le mot de passe reste en mémoire tant que le serveur tourne (pour rouvrir la session quand elle expire) et s'efface à la déconnexion.
- Après une relance avec « Se souvenir de moi », il n'y a plus de mot de passe : la carte Notes demande « Mot de passe pour afficher tes notes ».
- Le dashboard respecte les options de ton département : si la promo ou les rangs sont masqués dans le relevé officiel, ils le sont aussi ici.
- Un échec de connexion aux notes ne bloque pas Moodle : il s'affiche comme erreur de la source « Notes » dans la barre latérale.

### Dépôt de devoirs

Depuis la page **Devoirs**, **Déposer** envoie tes fichiers à Moodle sans quitter le dashboard.

- Les règles du devoir (nombre de fichiers, taille, types, date limite, remise définitive ou non, déclaration) sont lues dans Moodle et contrôlées avant l'envoi, côté page et côté serveur.
- Un devoir « avec brouillon » : **Enregistrer le brouillon** autant de fois que tu veux, puis **Rendre définitivement**. Cette dernière étape passe toujours par un écran rouge de vérification (aperçu des fichiers, contenu des ZIP, deux cases à cocher, bouton actif après 3 secondes). Rien n'est rendu sans ça.
- Après chaque opération, le dashboard relit l'état dans Moodle et t'alerte si les fichiers ne correspondent pas à ce que tu as envoyé.
- Les fichiers restent **en mémoire** le temps de l'envoi : rien n'est écrit sur le disque. Un envoi est limité à 100 Mo (`UPLOAD_MAX`, voir « Pour aller plus loin »).
- Si le Moodle de l'IUT refuse le dépôt depuis un programme externe, le dashboard le dit et ne propose plus que le lien vers la page Moodle.
- Le mode `--demo` simule tout en mémoire.

## Ce que fait chaque page

- **Aujourd'hui** : cours en cours ou à venir, frise de la journée, devoirs les plus urgents, derniers mails.
- **Planning** : vue jour ou semaine, navigation semaine précédente / suivante.
- **Ressources** : tous les documents de tes cours, filtrables (Cours, TD, TP, Examens), groupés par section Moodle ou par type, avec recherche. Le bouton de téléchargement passe par le serveur local, donc pas besoin d'être connecté à Moodle dans le navigateur.
- **Devoirs** : en retard, cette semaine, plus tard, déjà rendus. **Déposer** ouvre un panneau de dépôt (voir plus bas) ; le lien vers la page Moodle reste toujours disponible.
- **Notes** : moyenne, rang et UE du semestre (par UE ou par matière, avec toutes les évaluations). Les nouvelles notes sont signalées.
- **Mails** : 25 derniers mails de la boîte de réception.
- **Réglages** : lien ADE, mails, couleurs, thème, cours masqués (voir plus haut).

## Sécurité

- Le serveur n'écoute que sur `127.0.0.1` et refuse les requêtes qui ne viennent pas de `localhost`.
- Tes réglages sont dans `settings.json`, dans [ton dossier de données](#où-sont-mes-données-) (lien ADE, adresse mail, couleurs, cours masqués, thème, options avancées), lisible par toi seul. **Jamais ton mot de passe.** Les jetons Moodle et Outlook y sont aussi.
- Le lien ADE contient un jeton personnel : la page ne l'affiche jamais en entier, et le journal (`amphi-buddy.log`) masque les jetons, clés et liens personnels. Ne partage pas ton dossier de données ni des captures où ils apparaîtraient.
- Ce dossier est hors du dépôt : rien de personnel ne risque d'être poussé sur Git. `config.py` est dans `.gitignore` ; si tu modifies le code, vérifie quand même avec `git status` avant chaque push.
- Les routes qui arrêtent l'application ou créent un raccourci (`/api/quit`, `/api/raccourci`) exigent un en-tête `Origin` local : aucun site web ne peut les déclencher.
- Pour tout réinitialiser : **Réglages → Tout effacer de cet ordinateur** (il garde le journal et ton `config.py`).
- **Ancienne installation** : si tu utilisais les sources avec un dossier `.cache/`, il est déplacé une seule fois vers le dossier de données au premier lancement (noté dans le journal). Rien à refaire.

## Dépannage

| Problème | Solution |
|---|---|
| Rien ne se passe au double-clic (Windows) | Installe Python depuis python.org en cochant « Add python.exe to PATH », puis relance `lancer.bat`. |
| « lancer.command ne peut pas être ouvert » (macOS) | Clic droit sur le fichier → **Ouvrir** → **Ouvrir**. |
| « Connexion UniCA refusée » | Vérifie identifiant et mot de passe. Avec la double authentification, utilise `MOODLE_TOKEN` (voir plus bas). |
| « Ce lien sert à consulter ADE, pas à l'exporter » | Tu as collé l'adresse de la page ADE. Utilise **Exporter l'agenda** → **Générer URL**. |
| « Ce lien ne renvoie pas d'emploi du temps » | Régénère le lien d'export dans ADE et colle-le dans **Réglages → Emploi du temps → Changer**. |
| « Microsoft a refusé » / `AADSTS…` | L'université bloque peut-être l'application. Signale-le avec le code d'erreur. |
| Le tri CM/TD/TP se trompe | Il se base sur les noms (« TD3 », « TP », « Annales »…). Les règles sont dans `sources/moodle.py` (`CAT_RULES`). |
| « Le port 8765 est utilisé par un autre programme » | Amphi Buddy affiche ce message dans une page du navigateur. Ferme l'autre programme, ou change de port : `--port 8800` au lancement, ou `PORT = 8800` dans `config.py`. (Si c'est Amphi Buddy lui-même qui tourne déjà, il rouvre simplement sa page.) |
| Rien ne s'affiche au double-clic de l'application | Regarde `amphi-buddy.log` dans [ton dossier de données](#où-sont-mes-données-) et signale l'erreur. Une page d'erreur doit s'ouvrir dans le navigateur ; sinon, vérifie que l'antivirus ne l'a pas mise en quarantaine. |

---

## Pour aller plus loin

### Options de lancement

`python3 dashboard.py [options]` (Windows : `py dashboard.py`) :

| Option | Effet |
|---|---|
| `--demo` | Données fictives, sans compte. Rien n'est écrit sur le disque. |
| `--demo --setup` | L'assistant de premier lancement, en démo (le lien ADE fictif est accepté). |
| `--no-browser` | N'ouvre pas le navigateur. |
| `--port 8800` | Port pour ce lancement seulement. |
| `--verbose` | Journal détaillé : chaque requête (sans clés ni jetons) dans la console et dans `amphi-buddy.log`. |
| `--raccourci` | Crée le raccourci du bureau et du menu des applications (comme le bouton de Réglages), puis quitte. |
| `--version` | Affiche le numéro de version. |

### `config.py` (facultatif)

Tu n'en as **pas besoin** : tout se règle dans la page. `config.py` sert aux options avancées qui n'ont pas de place dans Réglages (`MOODLE_TOKEN`, `MAIL_NOMBRE`, `UPLOAD_MAX`, `OUVRIR_NAVIGATEUR`, `COULEURS_SECOURS`…). Il peut aussi remplacer l'adresse de Moodle ou des notes donnée par le profil de l'établissement (`MOODLE_URL`, `NOTES_URL`), ou fixer l'établissement (`ETABLISSEMENT = "unica-iut"`).

`config-exemple.py` documente toutes ces options ; le dashboard ne le lit pas. Pour en changer une, crée un fichier `config.py` et recopie-y seulement les lignes voulues. Il va **à côté de `dashboard.py`** avec les sources, et **dans [le dossier de données](#où-sont-mes-données-)** avec l'application (c'est là que l'exe le cherche).

Pour chaque option, le dashboard prend dans l'ordre :

1. le réglage fait dans la page (`settings.json`, dans le dossier de données) ;
2. sinon `config.py`, s'il existe ;
3. sinon le profil de l'établissement (`sources/profils/`) : adresses de Moodle et des notes ;
4. sinon la valeur par défaut (`sources/defaults.py`).

Un `MOODLE_URL` ou un `NOTES_URL` défini dans `config.py` l'emporte donc toujours sur le profil. Sans réglage `ETABLISSEMENT`, l'établissement est `unica-iut` : les installations existantes marchent sans rien changer.
**Ancienne installation** : un `config.py` d'une version précédente marche tel quel, sans rien changer. Ses valeurs apparaissent dans Réglages (avec la mention « vient de config.py ») ; `PRENOM`, `MAIL_ADRESSE` et `ADE_ICAL_URL` y servent seulement de valeur de départ, et un changement fait dans la page passe devant. Avec un `config.py`, l'assistant ne s'affiche pas : l'écran de connexion habituel apparaît.

#### Ajouter un établissement

Tout ce qui est propre à un établissement (adresses, domaines, libellés) est dans des fichiers JSON de `sources/profils/`, sans code, sur deux niveaux :

- `sources/profils/<université>/universite.json` : ce que toute l'université partage ;
- `sources/profils/<université>/<composante>.json` : une composante (IUT, faculté, école…), qui hérite de l'université.

L'identifiant d'une composante est `<université>-<fichier>` : `unica/iut.json` donne `unica-iut`, la valeur du réglage `ETABLISSEMENT`. Modèles : `sources/profils/unica/`.

| Fichier | Champ | Rôle |
|---|---|---|
| université | `id`, `nom`, `nom_court` | identifiant (= nom du dossier), nom affiché, nom dans les messages (« Connexion UniCA refusée ») |
| université | `libelles` | « Compte UniCA », « Identifiant UniCA », exemple d'identifiant |
| université | `services` | services communs : `connexion` (`cas`), `moodle` (`url`), `edt` (`ade` : `site` d'ADE et `domaine` accepté pour le lien d'export), `notes` (`scodoc-passerelle` : `url`), `mail` (`outlook` : `domaine` des adresses étudiantes) |
| composante | `id`, `universite`, `nom` | identifiant, dossier de l'université, nom affiché dans la liste et sous « Amphi Buddy » en haut de la barre latérale |
| composante | `services` (facultatif) | ce qu'elle ajoute (par exemple `notes` pour un IUT), remplace ou retire avec `null` (une faculté sans passerelle de notes : `"notes": null`) |

Un service absent n'existe pas pour la composante. Chaque `type` doit être connu de `sources/etablissements.py` ; un nouveau type de service demande d'écrire son connecteur et de l'ajouter à `TYPES`. Les URL sont en `https://`. Le test `tests/test_etablissements.py` vérifie tous les profils (champs obligatoires, URL, identifiants, nommage des fichiers, héritage). L'assistant propose ensuite la composante dans sa première étape.

#### Jeton Moodle manuel (si la connexion automatique échoue)

Ça peut arriver si l'université ajoute une double authentification ou change sa page de connexion.

1. Installe l'app **Moodle** sur ton téléphone et connecte-toi une fois à `https://lms.univ-cotedazur.fr/2026`.
2. Sur le Moodle web : ton avatar → **Préférences** → **Clés de sécurité**.
3. Copie la clé de la ligne **Moodle mobile web service** dans `MOODLE_TOKEN = "..."` de ton `config.py`.

#### Couleurs : motifs et couleurs de secours

Dans `MATIERES`, chaque `motif` est une expression régulière **sans accents ni majuscules** ; la première qui correspond gagne, donc l'ordre compte. Une matière sans motif correspondant prend une couleur de `COULEURS_SECOURS`, choisie d'après son code (R3.01, etc.). Un motif ou une couleur invalide de `config.py` est ignoré avec un message dans la console ; dans la page, il est refusé avant d'être enregistré.

### Tests

```bash
python3 -m unittest discover tests
```

Ils tournent sans rien écrire chez toi : sous `unittest`, le dossier de données est un dossier temporaire (variable `AMPHI_BUDDY_DATA`, que tu peux aussi définir pour essayer l'application sans toucher à tes vrais réglages). La même suite passe à chaque push sous Linux, Windows et macOS (`.github/workflows/tests.yml`).

### Construire l'exe

Réservé à qui publie l'application. L'application elle-même n'a aucune dépendance (bibliothèque standard) ; seuls les outils de construction en ont, listés dans `requirements-build.txt`.

```bash
python -m venv .venv-build
.venv-build/bin/pip install -r requirements-build.txt        # Windows : .venv-build\Scripts\pip
.venv-build/bin/pyinstaller amphi-buddy.spec --noconfirm       # → dist/amphi-buddy/ (Windows, Linux) ou dist/Amphi Buddy.app (macOS)
.venv-build/bin/python outils/verifier_exe.py dist/amphi-buddy/amphi-buddy --version 1.0.0   # démarre en démo, /api/ping, /api/quit
.venv-build/bin/python outils/empaqueter.py                     # → dist/Amphi-Buddy-<version>-<système>.zip ou .tar.gz
```

- **Un dossier, pas un seul fichier.** Un exe unique se décompresse dans un dossier temporaire à chaque lancement : 1,6 s de démarrage contre 0,6 s sous Windows, et c'est le comportement que les antivirus jugent suspect. Le dossier est publié en archive, donc un seul fichier à télécharger. `AMPHI_UN_FICHIER=1 pyinstaller amphi-buddy.spec` produit tout de même un exe unique.
- **Pas de console** sous Windows et macOS. Les erreurs vont dans `amphi-buddy.log` et, au démarrage, dans une page ouverte dans le navigateur.
- **Chemins** : tout fichier embarqué (`web/`, `sources/profils/`, `assets/`) est retrouvé par `sources/chemins.py` (`ressource()`), qui gère le mode exe (`sys._MEIPASS`) et le mode sources.
- **Icônes** : `python outils/generer_icones.py` (Pillow) régénère `assets/` à partir de la marque ; les fichiers générés sont commités.
- **Version** : un seul numéro, `__version__` dans `sources/__init__.py` (Réglages, `/api/ping`, noms des archives).
- **Publier** : change `__version__`, commite, puis **toi** crée le tag : `git tag v1.1.0 && git push origin v1.1.0`. Le workflow `.github/workflows/publier.yml` teste, construit les trois systèmes, vérifie chaque exe (`verifier_exe.py`) et attache les archives à une Release **en brouillon** ; relis-la et publie-la sur GitHub. Il refuse un tag qui ne correspond pas à `__version__`.
- Les exe ne sont pas signés (Windows : SmartScreen ; macOS : Gatekeeper). Ils ne sont pas non plus notarisés ; le build macOS est celui d'un runner Apple Silicon.

`tests/fixtures/notes_reel_anonyme.json` est une vraie réponse anonymisée de la passerelle de notes : elle est ignorée par git, ne la partage pas (les tests qui en ont besoin sont sautés sans elle).
