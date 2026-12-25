<img src="assets/amphi-buddy.png" alt="" width="72" height="72">

# Amphi Buddy

**Amphi Buddy** est ton tableau de bord d'étudiant, sur une seule page : emploi du temps ADE, cours et documents Moodle, devoirs à rendre, notes et derniers mails.

Établissement pris en charge pour l'instant : **Université Côte d'Azur · IUT Nice Côte d'Azur**. D'autres pourront s'ajouter : voir [Ajouter un établissement](#ajouter-un-établissement).

Tout tourne **sur ton ordinateur**. Rien n'est envoyé ailleurs que vers Moodle, ADE, la passerelle de notes de l'IUT et Microsoft (pour les mails). Si tu mets en place [Gemini Notebook](#gemini-notebook-facultatif), les documents de cours que tu choisis partent aussi chez Google.

---

## Installation

Amphi Buddy est une vraie application : tu la télécharges, tu double-cliques, elle s'ouvre dans ton navigateur. Pas de fenêtre noire, pas besoin d'installer Python. Elle ne tourne qu'en un seul exemplaire (un deuxième double-clic rouvre simplement le premier), et on la quitte depuis **Réglages → Quitter Amphi Buddy**.

1. Va sur la page **[Releases](https://github.com/kaysba/amphi-buddy/releases)** et télécharge le fichier de ton système, dans la dernière version :
   - Windows : `Amphi-Buddy-…-Windows.zip`
   - macOS : `Amphi-Buddy-…-macOS.zip` (Mac avec puce Apple ; sur un Mac Intel, passe par [l'installation depuis les sources](#installer-depuis-les-sources-avec-python))
   - Linux : `Amphi-Buddy-…-Linux.tar.gz`

   L'archive macOS est ajoutée après les deux autres et peut manquer : dans ce cas, passe par [l'installation depuis les sources](#installer-depuis-les-sources-avec-python).
2. Décompresse l'archive dans un dossier à toi (Documents, Applications…). Ne lance pas l'exe depuis l'archive ouverte.
3. Lance-la :
   - **Windows** : ouvre le dossier `amphi-buddy` et double-clique `amphi-buddy.exe`.
   - **macOS** : double-clique `Amphi Buddy.app`.
   - **Linux** : `chmod +x amphi-buddy/amphi-buddy` (une seule fois), puis `./amphi-buddy/amphi-buddy`.
4. Suis l'assistant (voir [plus bas](#4-suivre-lassistant)). Pour la lancer ensuite sans rouvrir le dossier : **Réglages → Créer un raccourci sur le bureau** (bureau et menu des applications). Un raccourci créé avant le nouveau logo garde l'ancienne icône : recrée-le avec le même bouton.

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

Réglages, jetons de session, journal et documents préparés pour réviser sont dans un dossier à toi, qui ne change pas quand tu mets à jour l'application :

| Système | Dossier |
|---|---|
| Windows | `%APPDATA%\Amphi Buddy` |
| macOS | `~/Library/Application Support/Amphi Buddy` |
| Linux | `$XDG_DATA_HOME/amphi-buddy`, sinon `~/.local/share/amphi-buddy` |

- **Mettre à jour** : quitte Amphi Buddy (**Réglages → Quitter Amphi Buddy**), télécharge la nouvelle version et remplace l'ancien dossier. Tes réglages sont conservés.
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

Au premier lancement, un assistant en deux étapes s'affiche : ton compte, puis ton emploi du temps. Seule la connexion est obligatoire.

**Étape 1 : ton compte.** Ton identifiant et ton mot de passe de l'établissement (UniCA, pour l'instant). Ton prénom et ton adresse mail sont lus dans ton profil Moodle : rien d'autre à remplir. **Se souvenir de moi** est déjà coché : décoche-le sur un ordinateur partagé.

![Étape 1 de l'assistant : identifiant et mot de passe](docs/captures/assistant-1-compte.png)

**Étape 2 : ton emploi du temps.** Clique sur **Ouvrir ADE**, puis :

1. Affiche ton emploi du temps dans ADE.
2. Clique sur l'icône **Exporter l'agenda** (un calendrier avec une flèche).
3. Choisis une période quelconque, puis **Générer URL**.
4. Copie l'adresse obtenue (elle contient `anonymous_cal.jsp`), reviens sur Amphi Buddy et fais **Ctrl+V** (⌘V sur Mac), n'importe où sur la page.

Le dashboard vérifie le lien tout de suite et affiche le nombre de cours trouvés cette semaine. Le lien `direct/index.jsp` de la barre d'adresse d'ADE ne marche pas : il sert à consulter, pas à exporter. Tu peux aussi passer cette étape : l'accueil propose ensuite **Ajouter mon lien ADE**.

![Étape 2 de l'assistant : lien ADE vérifié, cours trouvés cette semaine](docs/captures/assistant-2-emploi-du-temps.png)

C'est fini : clique sur **Terminer**, l'accueil s'ouvre. Les mails se connectent quand tu veux depuis la page **Mails** (voir [Mails Outlook](#mails-outlook)). Les fois suivantes, double-clique simplement sur le lanceur.

Quand plusieurs établissements seront proposés, l'assistant commencera par une étape de plus pour choisir ton université et ta composante. Pour l'instant il n'y a que l'IUT Nice Côte d'Azur : l'étape est passée toute seule.

> Pour essayer sans compte : `python3 dashboard.py --demo` (Windows : `py dashboard.py --demo`) affiche le dashboard avec des données fictives, et `--demo --setup` montre l'assistant.

---

## Réglages

Tout se change dans la page **Réglages** (en bas de la barre latérale, ou la roue crantée en haut à droite sur téléphone). Chaque changement est enregistré tout de suite.

- **Compte** : établissement, identifiant, prénom, **Se déconnecter**. Quand plusieurs établissements existeront, **Changer…** efface tout (session et réglages, car le lien ADE et la session ne valent que pour l'établissement) puis relance l'assistant.
- **Emploi du temps** : ton lien ADE, affiché masqué (`…anonymous_cal.jsp?data=3eee…0aeeb`) car il contient un jeton personnel. **Changer** le vérifie de la même façon que l'assistant.
- **Mails** : adresse, état de la connexion Outlook, **Connecter** ou **Déconnecter**.
- **Couleurs des matières** : une couleur par matière, et **Couleurs par défaut**. La section repliée **Avancé** permet de modifier les motifs qui reconnaissent chaque matière.
- **Affichage** : thème (système, clair, sombre) et cours Moodle à masquer (un mot par ligne).
- **Avancé** : durées de cache et port (pris en compte au prochain lancement).
- **Gemini Notebook** : seulement après [sa mise en place](#gemini-notebook-facultatif). État du compte Google, **Connecter** ou **Déconnecter**.
- **Tout effacer de cet ordinateur** : supprime la session, les jetons, les documents préparés pour réviser et tous les réglages ; l'assistant revient. L'identifiant de ton projet Google, s'il y en a un, reste. L'accès donné à Google n'est pas retiré : clique d'abord sur **Déconnecter**.

![Page Réglages](docs/captures/reglages.png)

### Connexion et « Se souvenir de moi »

- **Sans « Se souvenir de moi »** : la session reste en mémoire et s'efface à l'arrêt. Au prochain lancement, il faudra te reconnecter.
- **Avec « Se souvenir de moi »** (coché par défaut) : une session Moodle et Outlook est gardée dans [ton dossier de données](#où-sont-mes-données-) pour ne pas te reconnecter. **Ton mot de passe n'est jamais enregistré**, seulement des jetons d'accès.
- **Se déconnecter** efface la session et les jetons, mais **garde tes réglages** (lien ADE, couleurs…) : tu les retrouves à la connexion suivante.

À la connexion, le dashboard passe par le CAS de l'université, récupère un **jeton Moodle** (le même que l'app mobile Moodle), puis n'utilise plus que ce jeton.

### Mails Outlook

Ta messagerie `@etu.unice.fr` est sur Microsoft 365, qui **refuse le mot de passe** pour lire les mails depuis un programme. La connexion se fait donc une seule fois :

1. Page **Mails** : vérifie ton adresse, puis clique sur **Ouvrir la connexion Microsoft** (aussi dans **Réglages → Mails**).
2. Connecte-toi. Microsoft te renvoie sur Amphi Buddy et tes mails s'affichent.

Pendant la connexion, Microsoft peut afficher le nom **Thunderbird** : Amphi Buddy n'a pas d'identifiant à lui et emprunte celui de cette messagerie.

Si le retour automatique ne marche pas, ouvre **Ça n'a pas marché ?** sous le bouton. La connexion s'ouvre alors dans un nouvel onglet qui finit sur « La connexion a échoué » (adresse `https://localhost/?code=…`). C'est normal : copie cette adresse (barre d'adresse, **Ctrl+A**, **Ctrl+C**), reviens sur Amphi Buddy et colle-la dans le champ (**Ctrl+V**), la validation est automatique. Avec ta propre application Microsoft (`MS_CLIENT_ID` dans `config.py`), seule cette méthode est proposée.

Le jeton se renouvelle ensuite tout seul (environ 90 jours sans utilisation avant expiration).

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
- Ce que ton Moodle autorise est lu d'avance. S'il interdit l'envoi de fichiers ou l'enregistrement d'un brouillon, **Déposer** est remplacé par une explication et un lien **Rendre sur Moodle**. S'il n'interdit que la remise définitive, tu enregistres ton brouillon ici et tu le rends sur Moodle.
- S'il ne dit rien, **Déposer** reste proposé ; après un premier refus, le dashboard le dit et ne propose plus que le lien vers la page Moodle.
- Pour savoir ce que ton Moodle autorise : `python3 dashboard.py --check-moodle` (voir [Options de lancement](#options-de-lancement)).
- Le mode `--demo` simule tout en mémoire.

## Ce que fait chaque page

- **Aujourd'hui** : cours en cours ou à venir, frise de la journée, prochains devoirs à rendre (puis les retards qu'on peut encore déposer), derniers mails.
- **Depuis ta dernière visite** : en haut d'Aujourd'hui, ce qui a changé depuis la dernière fois : salle, cours ajouté, annulé ou déplacé (14 prochains jours), nouvelle note (sans sa valeur), devoir, date limite, document. Un clic mène au bon endroit ; **C'est vu** vide le bloc, et chaque ligne s'efface au bout de 7 jours. À la toute première visite, il n'y a rien à comparer : le bloc n'apparaît pas.
- **Préparer un DS** : depuis l'onglet Révision, la carte « DS à venir » ou la bulle d'un DS dans le planning. Le compte à rebours et les séances qu'il te reste, les documents du cours à cocher au fur et à mesure (annales d'abord), et un curseur qui montre ce que ta note changerait dans la matière et dans chaque UE. Les cases « Revu » restent sur ton ordinateur ; rien n'est envoyé.
- **Réviser avec mon IA** : sur la page d'un DS. Choisis un quiz, une fiche, un DS blanc ou une explication, coche les documents : l'application les télécharge dans un dossier, copie une consigne que tu peux modifier, et ouvre le dossier. Tu glisses les fichiers dans l'IA que tu utilises déjà (ChatGPT, Claude, Gemini, Le Chat…) et tu colles la consigne. L'application n'appelle aucune IA et ne lui envoie rien. L'IA peut se tromper, et ces documents appartiennent à tes profs : ne les publie pas.
- **Réviser dans mon notebook** : sur la page d'un DS, si la matière a un notebook. Voir [Gemini Notebook](#gemini-notebook-facultatif).
- **Planning** : vue jour ou semaine, navigation semaine précédente / suivante.
- **Ressources** : tous les documents de tes cours, filtrables (Cours, TD, TP, Examens), groupés par section Moodle ou par type, avec recherche. Le bouton de téléchargement passe par le serveur local, donc pas besoin d'être connecté à Moodle dans le navigateur.
- **Révision** : tes prochains DS avec, pour chacun, un seul bouton (**Réviser** si la matière a un notebook, sinon **Préparer**) et, avec [Gemini Notebook](#gemini-notebook-facultatif), une ligne par matière : ce qui reste à envoyer et de quoi réviser.
- **Devoirs** : en retard, cette semaine, plus tard, déjà rendus. **Déposer** ouvre un panneau de dépôt (voir [plus haut](#dépôt-de-devoirs)) ; le lien vers la page Moodle reste toujours disponible.
- **Notes** : moyenne, rang et UE du semestre (par UE ou par matière, avec toutes les évaluations). Les nouvelles notes sont signalées pendant 7 jours, ou jusqu'à ce que tu ouvres la page.
- **Mails** : 25 derniers mails de la boîte de réception.
- **Réglages** : lien ADE, mails, couleurs, thème, cours masqués (voir plus haut).

**Quand un service tombe** (Moodle, ADE, passerelle de notes ou Outlook), la barre latérale le marque « indisponible » et les autres continuent de marcher. La page garde ce qu'elle avait déjà chargé, avec « Service indisponible, données de 14h32 » et un bouton **Réessayer**. Ces données restent en mémoire : elles disparaissent quand tu te déconnectes ou quittes Amphi Buddy. Une panne ne ferme pas ta session. Le mot de passe des notes n'est redemandé que si tu as relancé Amphi Buddy.

## Gemini Notebook (facultatif)

Gemini Notebook est le service de Google qui répond à des questions à partir de tes propres documents. Amphi Buddy y range les documents d'une matière dans un notebook à son nom, puis te prépare la consigne pour réviser avec. Tant que la mise en place n'est pas faite, rien n'apparaît et rien n'est contacté. Dans la [version d'essai](#version-dessai), elle est déjà faite.

### Mise en place (une seule fois)

Il te faut **ton propre projet Google Cloud** : il est gratuit, et tu n'as pas à activer la facturation. Utilise **le même compte Google** à toutes les étapes.

1. Ouvre une fois [notebook.google.com](https://notebook.google.com) avec ce compte.
2. Ouvre [la page d'authentification en mode Personnel](https://console.cloud.google.com/auth/overview/personal) : crée un projet, puis un client de type **Application de bureau**. Laisse décochée la case sur les agents IA. Seul le compte qui crée le projet pourra se connecter, et ce choix ne se change pas ensuite.
3. Télécharge le fichier `client_secret….json` tout de suite : Google ne remontre pas le code secret.
4. Active [l'API Gemini Notebook](https://console.cloud.google.com/apis/library/notebook.googleapis.com) **dans ce même projet** (vérifie son nom en haut de la page).
5. Enregistre le fichier dans Amphi Buddy, avec les sources :

   ```powershell
   py dashboard.py --client-google "C:\chemin\vers\client_secret….json"
   ```

   Sur macOS et Linux, remplace `py` par `python3`. Avec l'application Windows, dans son dossier : `.\amphi-buddy.exe --client-google "C:\chemin\vers\client_secret….json"` (elle n'affiche rien quand c'est réussi, et une page d'erreur sinon). Tu peux ensuite supprimer le fichier téléchargé.
6. Recharge Amphi Buddy, puis **Révision → Connecter Google** (ou **Réglages → Gemini Notebook → Connecter**).

Google peut retirer l'accès après environ six mois sans utilisation : reconnecte-toi.

### Version d'essai

Un zip donné en main propre, avec la connexion à Google déjà préparée : aucun fichier à créer ni à enregistrer. Il n'est pas sur GitHub.

**Si on te l'a donné**

1. **Installer** : si Amphi Buddy est déjà ouvert, quitte-le (**Réglages → Quitter Amphi Buddy**). Décompresse `Amphi-Buddy-…-essai-windows.zip` et lance `amphi-buddy.exe` (avertissement Windows : voir [Premier lancement](#premier-lancement--les-avertissements-du-système)). Ouvre aussi une fois [notebook.google.com](https://notebook.google.com) avec ton compte Google **personnel**.
2. **Connecter** : **Révision → Créer mon notebook**, lis la fenêtre, **Continuer vers Google**, choisis le même compte personnel. Google affiche « Google n'a pas validé cette appli » : c'est normal, Amphi Buddy est un projet étudiant. Pour continuer : **Paramètres avancés**, puis **Accéder à Amphi Buddy (non sécurisée)**. Google affiche l'adresse du développeur : continue seulement si c'est bien la personne qui t'a donné l'appli. L'accès demandé couvre tous tes notebooks ; Amphi Buddy n'utilise que ceux qu'il crée. Si Google refuse l'accès, préviens la personne qui t'a donné l'appli.
3. **Se reconnecter** : la connexion est gardée d'une fois sur l'autre. Si Google la coupe (accès retiré, ou longtemps sans utilisation), Amphi Buddy affiche « Ta connexion à Google a expiré. » : clique sur **Reconnecter**. Tes notebooks et le suivi des envois ne bougent pas.
4. **Tout retirer** : **Réglages → Gemini Notebook → Déconnecter** (ou [myaccount.google.com/permissions](https://myaccount.google.com/permissions)), supprime tes notebooks sur [notebook.google.com](https://notebook.google.com), puis **Réglages → Tout effacer de cet ordinateur** et supprime le dossier de l'application.

**Pour la construire (développement)**

Il faut un **second** projet Google Cloud, distinct du personnel, avec l'API Gemini Notebook activée. Dans [Google Auth Platform](https://console.cloud.google.com/auth/overview), **dans cet ordre** :

1. Audience **External**, puis un client de type **Application de bureau**. Range son `client_secret….json` hors du dépôt. Il ne va ni dans le dépôt ni sur GitHub : les conditions de Google l'interdisent.
2. Dans **Accès aux données**, déclare `https://www.googleapis.com/auth/notebook`, **avant** de publier : sinon Google répond par une erreur 500.
3. Renseigne la page d'accueil et la [page de confidentialité](CONFIDENTIALITE.md).
4. **Audience → Publish app** : le statut passe à **In production**. Les connexions faites avant sont à refaire.

- **100 personnes au total**, sans remise à zéro : donne le zip uniquement à des personnes que tu connais.
- Cette autorisation est classée **sensible** : pour distribuer plus largement, Google doit valider l'application.
- **Essayer avec les sources** (quitte d'abord Amphi Buddy) : `py dashboard.py --google-commun "C:\chemin\vers\client_secret….json"`. L'identifiant n'est pas copié, mais te connecter pendant l'essai remplace ta connexion personnelle : il faudra la refaire.
- **Construire** (Windows) :

  ```powershell
  python -m venv .venv-build
  .venv-build\Scripts\pip install -r requirements-build.txt
  .venv-build\Scripts\python outils\construire_amis.py --client "C:\chemin\vers\client_secret….json"
  ```

  Le script vérifie l'exe et crée `dist\Amphi-Buddy-<version>-essai-windows.zip`. Donne ce zip directement, ne le publie pas : qui l'a peut en extraire l'identifiant.

### S'en servir

- **Révision** ou **Ressources**, sur une matière : **Créer mon notebook** ouvre la liste des documents. Coche (ou **Tout cocher**), puis **Envoyer**. L'envoi continue si tu fermes la fenêtre. Dès qu'un document est prêt, **Réviser** enchaîne sur la consigne ; **Réessayer** reste à côté pour ceux qui ont échoué.
- Si Google n'est pas connecté, **Créer mon notebook** t'y emmène d'abord, puis la fenêtre de la matière s'ouvre au retour. Rien ne part sans que tu cliques sur **Envoyer**.
- Quand le prof ajoute ou remplace un document, **Envoyer les nouveautés** le propose. Une version remplacée est envoyée à côté de l'ancienne, que tu retires toi-même dans Gemini Notebook.
- **Envoyer tout seul les nouveaux documents** (dans la même fenêtre, désactivé au départ) : ils partent quand tu ouvres la matière dans Ressources ou la page d'un de ses DS, y compris ceux que tu avais décochés. Les documents modifiés ne partent jamais tout seuls.
- **Révision** (**Réviser**, sur une matière ou un DS) ou **page d'un DS** (**Réviser dans mon notebook**) : l'application prépare un quiz, une fiche, un DS blanc ou une explication. La consigne est copiée et ton notebook s'ouvre : colle-la avec **Ctrl+V**.
- Si Google refuse parce que tu n'as jamais ouvert Gemini Notebook, ou, avec ton propre projet, parce que l'API n'est pas activée, la fenêtre propose d'y aller, puis **Réessayer**.
- Si tu supprimes un notebook chez Google, Amphi Buddy le signale et te propose d'en créer un nouveau. Il ne l'oublie jamais sans te demander.

### Ce qui part chez Google

Les fichiers des documents de cours que tu coches, leur nom, et le nom de la matière (dans le titre du notebook). **Jamais** tes notes, tes mails, ton nom, ton identifiant ni tes rendus. Ces documents appartiennent à tes profs : ne partage pas ton notebook publiquement. La consigne, elle, c'est toi qui la colles.

Amphi Buddy ne liste, n'affiche et ne modifie jamais tes autres notebooks.

### Ce qui n'est pas possible

- Supprimer un document ou un notebook depuis Amphi Buddy.
- Poser une question au notebook depuis Amphi Buddy : tu colles la consigne chez Google.
- Envoyer plus de 50 documents dans un notebook avec l'offre gratuite, ou un fichier de plus de 200 Mo. Formats acceptés : PDF, Word, PowerPoint, ODT, RTF, EPUB, texte, Markdown et CSV.

### Tout retirer

1. **Réglages → Gemini Notebook → Déconnecter** retire l'accès chez Google (tu peux aussi le faire sur [myaccount.google.com/permissions](https://myaccount.google.com/permissions)).
2. Supprime tes notebooks sur [notebook.google.com](https://notebook.google.com) : ils restent à toi.
3. Supprime `google_client.json` de [ton dossier de données](#où-sont-mes-données-) (**Tout effacer** le garde ; la version d'essai n'en a pas). La section et les boutons disparaissent.
4. Supprime le projet dans [la console Google Cloud](https://console.cloud.google.com/cloud-resource-manager).

## Sécurité

- Ce qui reste sur ton ordinateur et ce qui part ailleurs : la [page de confidentialité](CONFIDENTIALITE.md).
- Le serveur n'écoute que sur `127.0.0.1` et refuse les requêtes qui ne viennent pas de `localhost`.
- Tes réglages sont dans `settings.json`, dans [ton dossier de données](#où-sont-mes-données-) (lien ADE, adresse mail, couleurs, cours masqués, thème, options avancées), lisible par toi seul. **Jamais ton mot de passe.** Les jetons Moodle et Outlook y sont aussi.
- Le lien ADE contient un jeton personnel : la page ne l'affiche jamais en entier, et le journal (`amphi-buddy.log`) masque les jetons, clés et liens personnels. Ne partage pas ton dossier de données ni des captures où ils apparaîtraient.
- Pour « Depuis ta dernière visite », ton navigateur garde sur cet ordinateur ce que tu as déjà vu : titres, horaires et salles de tes cours, dates limites, identifiants des devoirs, documents et notes. **Jamais la valeur d'une note.** C'est séparé par compte, et **Tout effacer de cet ordinateur** le supprime.
- **Réviser avec mon IA** : la consigne contient la matière, le DS, les noms des fichiers et, seulement si tu coches la case, tes notes dans cette matière. Jamais ton nom, ton identifiant, ton groupe, ton classement, ton mail ni ton lien ADE. Relis-la quand même : un nom de fichier ou un titre écrit par un prof y est repris tel quel. Les liens vers les IA ouvrent leur page d'accueil, sans rien dans l'adresse.
- Les documents préparés sont dans le sous-dossier `revisions` de ton dossier de données, un dossier par DS : 20 fichiers et 200 Mo au maximum, uniquement depuis ton Moodle. Préparer à nouveau le même DS remplace tout le contenu de son dossier, y compris ce que tu y aurais ajouté.
- **Gemini Notebook** : l'identifiant de ton projet (`google_client.json`), les jetons Google (`google_token.json`, gardés comme ceux de Moodle et d'Outlook, et jamais envoyés avec un autre identifiant que celui qui les a obtenus) et le suivi des envois (`notebooks.json`) restent dans ton dossier de données. **Se déconnecter** d'Amphi Buddy arrête l'envoi en cours et efface les jetons ; le suivi reste.
- Ce dossier est hors du dépôt : rien de personnel ne risque d'être poussé sur Git. `config.py` est dans `.gitignore` ; si tu modifies le code, vérifie quand même avec `git status` avant chaque push.
- Les routes qui arrêtent l'application, créent un raccourci ou préparent un dossier de révision (`/api/quit`, `/api/raccourci`, `/api/reviser`, `/api/reviser/ouvrir`) exigent un en-tête `Origin` local, comme toutes les actions sur Gemini Notebook : aucun site web ne peut les déclencher.
- Pour tout réinitialiser : **Réglages → Tout effacer de cet ordinateur** (il garde le journal, ton `config.py`, `google_client.json` et les icônes de raccourci ; il ne retire pas l'accès chez Google, **Déconnecter** le fait).
- **Ancienne installation** : si tu utilisais les sources avec un dossier `.cache/`, il est déplacé une seule fois vers le dossier de données au premier lancement (noté dans le journal). Rien à refaire.

## Dépannage

| Problème | Solution |
|---|---|
| Rien ne se passe au double-clic (Windows) | Installe Python depuis python.org en cochant « Add python.exe to PATH », puis relance `lancer.bat`. |
| « lancer.command ne peut pas être ouvert » (macOS) | Clic droit sur le fichier → **Ouvrir** → **Ouvrir**. |
| « … est indisponible (erreur 503, délai dépassé…) » | Le service de l'université (ou de Microsoft) ne répond pas. Attends puis clique sur **Réessayer** : inutile de te reconnecter. |
| « certificat de sécurité refusé » | Amphi Buddy n'a pas pu vérifier que c'est le vrai serveur, et ne lui a rien envoyé. Vérifie l'heure de l'ordinateur, puis essaie sur un autre réseau (Wi-Fi public, antivirus). Sur macOS avec les sources, lance une fois `Install Certificates.command` (dossier Python dans Applications). |
| « Connexion UniCA refusée » | Vérifie identifiant et mot de passe. Avec la double authentification, utilise `MOODLE_TOKEN` (voir plus bas). |
| « Ce lien sert à consulter ADE, pas à l'exporter » | Tu as collé l'adresse de la page ADE. Utilise **Exporter l'agenda** → **Générer URL**. |
| « Ce lien ne renvoie pas d'emploi du temps » | Régénère le lien d'export dans ADE et colle-le dans **Réglages → Emploi du temps → Changer**. |
| La connexion Outlook n'aboutit pas | Le message reste affiché sur la page **Mails** et dit quoi faire. S'il parle d'un administrateur, ton université bloque cet accès : utilise Outlook dans ton navigateur. |
| Le tri CM/TD/TP se trompe | Il se base sur les noms (« TD3 », « TP », « Annales »…). Les règles sont dans `sources/moodle.py` (`CAT_RULES`). |
| « Le port 8765 est utilisé par un autre programme » | Amphi Buddy affiche ce message dans une page du navigateur. Ferme l'autre programme, ou change de port : `--port 8800` au lancement, ou `PORT = 8800` dans `config.py`. (Si c'est Amphi Buddy lui-même qui tourne déjà, il rouvre sa page, ou remplace l'ancienne version si le code a changé.) |
| « Amphi Buddy a été mis à jour : quitte-le et relance-le » | Le programme ouvert est plus ancien que la page. Clique sur **Quitter** dans le bandeau, puis relance-le. Ta session est gardée si tu avais coché **Se souvenir de moi**. |
| « Une autre version d'Amphi Buddy tourne encore… » | Au lancement, l'ancienne version doit s'arrêter toute seule ; elle ne l'a pas fait en 10 secondes, et n'est jamais arrêtée de force. Ouvre sa page, **Réglages → Quitter Amphi Buddy**, puis relance. |
| « Un dépôt de devoir est en cours » | Amphi Buddy refuse de s'arrêter pendant un envoi vers Moodle, pour ne pas le couper. Attends la fin, puis recommence. (La version 0.1.1 et les précédentes n'ont pas cette protection : avant de les remplacer, vérifie qu'aucun dépôt n'est en cours.) |
| Rien ne s'affiche au double-clic de l'application | Regarde `amphi-buddy.log` dans [ton dossier de données](#où-sont-mes-données-) et signale l'erreur. Une page d'erreur doit s'ouvrir dans le navigateur ; sinon, vérifie que l'antivirus ne l'a pas mise en quarantaine. |

---

## Pour aller plus loin

### Options de lancement

`python3 dashboard.py [options]` (Windows : `py dashboard.py`) :

| Option | Effet |
|---|---|
| `--demo` | Données fictives, sans compte. Rien n'est écrit dans ton dossier de données ; les documents fictifs de « Réviser avec mon IA » vont dans un dossier temporaire, supprimé quand tu quittes l'application. |
| `--demo --setup` | L'assistant de premier lancement, en démo (le lien ADE fictif est accepté). |
| `--demo --panne notes` | Simule un service en panne : `notes`, `moodle`, `ade` ou `mail`. `notes:20` : la panne commence après 20 s (le temps de charger les données) ; `notes:20-60` : le service revient à 60 s. |
| `--demo --interdit remise` | Simule un Moodle qui refuse une étape du dépôt : `envoi`, `brouillon` ou `remise`. |
| `--demo --notebook` | Gemini Notebook simulé, sans compte Google. Ouvrir `/api/notebook/demo/supprimer` fait comme si les notebooks avaient été supprimés chez Google. |
| `--demo --notebook --commun` | La même, comme dans la [version d'essai](#version-dessai) : non connectée au départ, avec la fenêtre avant Google. `/api/notebook/demo/expirer` fait tomber la connexion. |
| `--google-commun "CHEMIN"` | Essaie l'identifiant de la version d'essai, pour ce lancement seulement. |
| `--client-google "CHEMIN"` | Enregistre l'identifiant de ton projet Google Cloud ([Gemini Notebook](#gemini-notebook-facultatif)), puis quitte. |
| `--no-browser` | N'ouvre pas le navigateur. |
| `--port 8800` | Port pour ce lancement seulement. |
| `--verbose` | Journal détaillé : chaque requête (sans clés ni jetons) dans la console et dans `amphi-buddy.log`. |
| `--check-moodle` | Affiche ce que ton Moodle autorise pour le dépôt, puis quitte. Utilise la session enregistrée ; sans elle, demande ton identifiant et ton mot de passe, qui ne s'affichent pas. Lecture seule : aucun fichier n'est déposé, et rien n'est écrit sur l'ordinateur. Le résultat ne contient rien de personnel, tu peux le copier. À lancer depuis un terminal, avec les sources. |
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

Un service absent n'existe pas pour la composante. Chaque `type` doit être connu de `sources/etablissements.py` ; un nouveau type de service demande d'écrire son connecteur et de l'ajouter à `TYPES`. Les URL sont en `https://`. Le test `tests/test_etablissements.py` vérifie tous les profils (champs obligatoires, URL, identifiants, nommage des fichiers, héritage). Dès qu'il y a au moins deux composantes, l'assistant commence par une étape de choix.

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
- **Licences** : `LICENSE` et `LICENCES-TIERCES.txt` partent avec l'application (dans `_internal/` sous Windows et Linux). Si une construction embarque une bibliothèque que `LICENCES-TIERCES.txt` ne cite pas, complète-le avant de publier.
- **Icônes** : `python outils/generer_icones.py` (Pillow) régénère `assets/` et `web/img/` à partir du logo, `assets/logo-source.png` ; les fichiers générés sont commités.
- **Version** : un seul numéro, `__version__` dans `sources/__init__.py` (Réglages, `/api/ping`, noms des archives). `/api/ping` donne aussi l'empreinte du code chargé (la version seule pour l'exe) : au lancement, une instance dont l'empreinte diffère est remplacée.
- **Publier** : change `__version__`, commite, puis **toi** crée le tag : `git tag v1.1.0 && git push origin v1.1.0`. Le workflow `.github/workflows/publier.yml` construit chaque système avec `construire.yml` (tests, puis `verifier_exe.py`), et crée une Release **en brouillon** dès que Windows et Linux ont réussi. macOS est construit à part et ajoute son archive à ce brouillon quand il finit ; s'il échoue, rien d'autre n'est bloqué, et si la Release est déjà publiée, il n'y ajoute rien. Relis le brouillon et publie-le sur GitHub. Un tag qui ne correspond pas à `__version__` est refusé.
- Les exe ne sont pas signés (Windows : SmartScreen ; macOS : Gatekeeper). Ils ne sont pas non plus notarisés ; le build macOS est celui d'un runner Apple Silicon.

`tests/fixtures/notes_reel_anonyme.json` est une vraie réponse anonymisée de la passerelle de notes : elle est ignorée par git, ne la partage pas (les tests qui en ont besoin sont sautés sans elle).

## Licence

Le code est sous [licence MIT](LICENSE). La police Schibsted Grotesk garde la sienne, la [SIL Open Font License](web/fonts/OFL.txt). L'application construite embarque aussi Python, OpenSSL, PyInstaller et d'autres composants : leurs licences sont dans [LICENCES-TIERCES.txt](LICENCES-TIERCES.txt).

La licence ne couvre ni les documents de tes profs, ni les noms et les services de l'université, de Google ou de Microsoft.
