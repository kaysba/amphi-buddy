# Système de design d'Amphi Buddy : « Aurora calme »

Les valeurs vivent dans `web/css/tokens.css`. Maquette de référence : `docs/maquettes/c.html`. Captures en mode démo uniquement.

## La direction

Un accueil qu'on lit tranquillement : un en-tête sur un halo d'aurora (ramassé, pour que les rendus se voient sans défiler), une seule colonne de lecture centrée, beaucoup d'air, et les Notes dans un rail collé au bord droit. La couleur vient de l'aurora et de la palette des UE et des matières, tirée d'elle : la moyenne, les barres d'UE et les cours du planning. Le reste est encre sur fond uni.

## La marque

Le logo (un « A » blanc sur une aurore), source `assets/logo-source.png`, carrée, sans métadonnées. Il n'est jamais redessiné : seuls les coins sont arrondis (rayon 22,5 %, fond transparent).

| Fichier | Taille | Sert à |
|---|---|---|
| `assets/amphi-buddy.png` | 512 | raccourci Linux, haut du README |
| `assets/amphi-buddy.ico` | 16 à 256 | exe et raccourcis Windows |
| `assets/amphi-buddy.icns` | jusqu'à 1024 | application et raccourcis macOS |
| `web/img/logo.png` | 96, affiché en 28 | la marque : menu, connexion, assistant, page « arrêté » |
| `web/img/favicon.png` | 48 | l'onglet |

- Une seule règle, `.brand-mark` (`css/layout.css`). Décoratif (`aria-hidden`) : « Amphi Buddy » est écrit à côté.
- Le bas du logo est très sombre : en thème sombre, un filet intérieur d'1 px (`--field`) en garde la forme.
- Dans le menu, le logo est centré sur la colonne des icônes et le nom reste aligné avec leurs textes.
- Si le logo change : remplacer la source, puis `python outils/generer_icones.py` (Pillow), et commiter les fichiers produits. La source 512 est agrandie pour l'entrée 1024 du `.icns` : une source de 1024 l'éviterait.

## Palette

Huit jetons de base. Les autres en dérivent ou n'ont qu'un usage.

| Jeton | Rôle | Clair | Sombre |
|---|---|---|---|
| `--paper` | fond | `#FFFFFF` | `#0A0D1A` |
| `--surface` | modales, champs | `#FFFFFF` | `#141829` |
| `--ink` | texte, chiffres | `#121A35` | `#EEF0FA` |
| `--muted` | méta, libellés | `#4C5573` | `#A9B0CC` |
| `--line` | filet d'1 px | `#E2E4EC` | `#262B40` |
| `--blue` | seul accent : liens, actions, focus | `#2748D8` | `#98AEFF` |
| `--orange` | urgence (en texte : `--orange-ink`) | `#F98012` | `#FF9A3C` |
| `--red` | erreur, retard, danger | `#BC2A23` | `#FF8B82` |

Règles :
- Bleu = seul accent. Orange = urgence uniquement. Rouge = erreur et danger ; la confirmation finale du dépôt reste un bandeau rouge plein.
- L'aurora (bleu, violet, turquoise, sans orange) ne se trouve que sur l'accueil, la connexion et l'assistant. Elle est immobile.
- L'aurora (halo) est sur l'accueil, la connexion et l'assistant ; un voile très léger d'aurora passe aussi sous la frise et la semaine du planning.
- La couleur ne porte jamais seule une information : le chiffre, le rang et le nom de la matière restent écrits.

## Palette des UE et des matières

Sept teintes en OKLCH, à la même luminosité et au même chroma : seule la teinte change, tous les ~33°, de 130° à 330°. La zone 0–110° (rouge, orange, jaune) est laissée à l'erreur et à l'urgence. Le bleu (266°) et le violet (298°) sont ceux de l'aurora. Le chroma est plafonné à 0,10 par la sarcelle, la teinte la plus étroite du gamut sRGB à cette luminosité.

| Rôle | Jeton | Clair | Sombre | Usage |
|---|---|---|---|---|
| plein | `--t-<teinte>` | L 0,60 C 0,10 | L 0,74 C 0,105 | barres, points, verre |
| foncé | `--t-<teinte>-ink` | L 0,48 C 0,08 | L 0,84 C 0,07 | texte dans la teinte |
| clair | `--t-<teinte>-tint` | L 0,935 C 0,03 | L 0,32 C 0,05 | début du dégradé des barres |

| Teinte | Angle | Plein clair (repli hex) | Plein sombre |
|---|---|---|---|
| `vert` | 130° | `#6C8C4A` | `#95B870` |
| `emeraude` | 165° | `#3A9371` | `#64C09A` |
| `sarcelle` | 200° | `#0D9298` | `#47BFC5` |
| `azur` | 232° | `#358AB2` | `#5FB6E2` |
| `bleu` | 266° | `#647EBC` | `#8CA9EE` |
| `violet` | 298° | `#8873B4` | `#B39CE5` |
| `magenta` | 330° | `#A26A9D` | `#D192CA` |

Chaque valeur existe en hex (repli calculé) puis en `oklch()` dans un `@supports (color: oklch(0 0 0))`.

- **UE** : la i-ième UE du relevé prend la i-ième teinte, dans l'ordre bleu, violet, sarcelle, magenta, vert, azur, émeraude (`ueStyle(i)`, `core/subjects.js`). Même teinte sur l'accueil et sur la page Notes. Les couleurs d'UE envoyées par ScoDoc ne sont plus utilisées.
- **Matières** : les matières par défaut (`MATIERES`, `COULEURS_SECOURS`) ont pour couleur le plein clair d'une teinte. Une couleur de la palette est rendue par sa variable et suit donc le thème. Une couleur choisie par l'utilisateur (Réglages ou `config.py`) est gardée telle quelle et passe toujours avant. Sept teintes pour dix-sept matières : des teintes se répètent, choisies pour que deux matières d'un même jour diffèrent le plus souvent.
- **Seuils** : une UE sous 10 garde sa barre et son chiffre orange, sous 8 rouges, quelle que soit sa teinte.

## Moyennes

- Moyenne générale au-dessus de 10 (accueil et page Notes) : texte en dégradé de l'aurora, de `--grad-a` (bleu) à `--grad-b` (violet), tous deux foncés pour rester lisibles. Sous 10, orange ou rouge, sans dégradé. En mode contraste forcé, couleur du système.
- Barres d'UE au-dessus de 10 : dégradé de la teinte claire à la teinte pleine de l'UE. Repère à 10 et moyenne de la promo inchangés.
- Chiffres d'UE à l'encre. Sur la page Notes, un point de 8 px dans la teinte de l'UE.
- Podium : 1er en or, 2e en argent, 3e en bronze (pilule, avec la coupe ou la médaille), jetons `--podium-1` à `--podium-3`. Au-delà, le rang reste en texte discret.

## Planning en verre

- La frise « Ta journée » et la grille de la semaine sont posées sur un voile d'aurora très léger (`--aurora-voile`).
- Chaque cours est un bloc de verre : teinte de la matière à `--glass` (17 % en clair, 22 % en sombre), `backdrop-filter: blur(16px) saturate(140%)`, filet d'1 px de la teinte, reflet d'1 px en haut (`--reflet`), rayon `--r-lg`. Texte à l'encre.
- Cours passés : verre gris, texte discret. « Maintenant » reste la ligne orange.
- Sans `backdrop-filter` (`@supports not`) ou avec `prefers-reduced-transparency: reduce` : même teinte mélangée au fond, opaque, sans flou.
- Un seul niveau de flou à l'écran (une seule valeur, jamais imbriquée) : au plus 17 blocs sur la semaine de démo, 4 sur l'accueil.

### Bulle de détail d'un créneau
- Chaque créneau (grille, frise, liste) est un vrai bouton. Un clic ouvre une bulle : titre, type, jour et horaire, salle, enseignant, groupes (les champs vides sont omis) et le lien « Ressources du cours » (plus « Annales » pour un examen).
- Ordinateur : bulle de 320 px ancrée au créneau (dessous, sinon dessus, à droite, à gauche), toujours dans la fenêtre, sans voile ni blocage du défilement. Téléphone : feuille en bas d'écran dans la modale commune, plus facile à atteindre du pouce que la bulle.
- Elle s'ouvre sans attendre Moodle : le lien arrive ensuite, ou une mention discrète le remplace (pas de cours, cours sans document, Moodle indisponible). Jamais de lien vers une vue vide.
- Échap, clic dehors ou « Fermer » la ferment et le focus revient au créneau.

### Application de bureau : section Réglages et page « arrêté »
- Réglages, section « Application » (entre Avancé et Effacer), mêmes lignes `set-row` que le reste : Version (« Amphi Buddy 1.0.0 »), Raccourci (bouton « Créer un raccourci sur le bureau », absent si le système ne sait pas le faire), Arrêt (bouton « Quitter Amphi Buddy »). Boutons neutres (`btn`) : l'action rouge reste réservée à « Tout effacer ».
- « Quitter » demande confirmation (`confirmModal`), puis la page remplace toute l'interface : marque, « Amphi Buddy est arrêté », « Tu peux fermer cet onglet. », une ligne pour le relancer. Sur fond aurore comme l'écran de connexion, centrée, sans bouton (il n'y a plus de serveur). `css/views/arret.css`.
- L'écran de connexion garde un lien discret « Quitter Amphi Buddy » : on doit pouvoir quitter sans compte.

## Typographie

Schibsted Grotesk (locale). Six tailles, trois graisses (400, 500, 600).

| Jeton | Taille | Usage |
|---|---|---|
| `--fs-xs` | 12 px | heures, rangs, compteurs, légendes |
| `--fs-sm` | 14 px | méta, menu, liens, boutons |
| `--fs-md` | 16 px | texte courant |
| `--fs-lg` | 20 px | phrase d'en-tête, moyennes d'UE, jour dans le cercle |
| `--fs-xl` | 28 px | titres de section et de page |
| `--fs-display` | 44 à 72 px (fluide) | « Bonjour … » et la moyenne générale |

Chiffres tabulaires seulement sur les entiers (jour des rendus, compteurs du menu, champs numériques). Dans cette police, `tnum` élargit aussi la virgule et le point : « 12,27 » et « déc. » se disloquent.

## Espacement, rayons, largeurs

- Base 4 px : 4, 8, 12, 16, 24, 32, 48, 80.
- Deux rayons : `--r-sm` 10 px (contrôles, barres, créneaux), `--r-lg` 20 px (panneaux, modales, pilules du menu). Les cercles (points, dates) sont des formes, pas des rayons.
- Menu 216 px, rail Notes 344 px, colonne de lecture 680 px, autres pages 1160 px au plus.

## Mise en page

```
┌────────┬───────────────────────────────────┬──────────┐
│ menu   │          Bonjour Camille          │ Notes    │
│        │   phrase du jour, sur l'aurora    │  12,27   │
│        │      ┌─ colonne de lecture ─┐     │ UE ▬▬▬   │
│        │      │ Ta journée           │     │ UE ▬▬    │
│        │      │ À rendre, DS, Mails  │     │          │
└────────┴──────┴──────────────────────┴─────┴──────────┘
```

- À partir de 1200 px : le rail touche le bord droit, sur toute la hauteur. La largeur de lecture s'applique dans la colonne de contenu.
- Sous 1200 px : les Notes passent sous la colonne de lecture (journée et rendus d'abord), les UE sur deux colonnes.
- Sous 760 px : menu en barre du bas, sept entrées ; la frise devient une liste. « Réglages » en sort : une roue crantée (`.roue`, nom accessible « Réglages ») en haut à droite de toutes les pages, sur sa propre bande dans le flux, pour ne jamais recouvrir un titre ni un bouton.
- Assistant (colonne de 560 px, sur l'aurora) : 2 étapes, Compte et Emploi du temps, précédées d'Établissement quand il y en a plusieurs. Outlook se connecte depuis la page Mails. La marque est « Amphi Buddy », avec dessous le nom de la composante du profil d'établissement (« IUT Nice Côte d'Azur »). Les libellés (« Compte UniCA », « Identifiant UniCA ») viennent aussi du profil, jamais du code. Sous 760 px, seule l'étape courante garde son libellé.
- Choix de l'établissement (quand il y en a plusieurs) : deux listes natives, Université puis Composante (la seconde suit la première), au style des champs du formulaire. Dessous, une ligne discrète liste les services de la composante choisie (« Moodle · Emploi du temps · Notes · Mails »). Pied du panneau : « Continuer ».
- Page Notes : toute la largeur du contenu ; les UE (ou les matières) se rangent en colonnes d'au moins 520 px (une à 1280 px, deux à 1440 et 1920, quatre à 2560), le résumé et le simulateur restent au-dessus sur toute la largeur.
- Bloc « Depuis ta dernière visite » : première section de la colonne de lecture, absente quand il n'y a rien. Titre en `--fs-md` (plus petit que les autres : il passe et disparaît), « Voir les N autres » et « C'est vu » sur la même ligne, puis 5 lignes au plus de 26 px (36 px sur téléphone) : icône du menu correspondant, une phrase, tout est lien. Une phrase trop longue est coupée par « … » (elle passe à la ligne sur téléphone). Ni fond, ni couleur d'alerte. À 1280 × 800, le premier devoir à rendre doit rester visible avec les 5 lignes. La valeur d'une note n'y figure jamais.
- Page Révision (`#/revision`, `css/views/revision.css`) : une colonne de lecture (680 px). En haut, seulement si Google n'est pas connecté, un encadré : le titre, trois étapes numérotées, « Prends ton compte Google personnel, pas celui de la fac. » au-dessus du bouton principal « Connecter Google », et le refus de Google s'il y en a eu un. Puis « Prochains DS » (cinq, « Voir les autres » sur place) : matière, date, compte à rebours coloré par l'urgence, un seul bouton, « Réviser » (principal) ou « Préparer ». Puis « Mes matières » : d'abord celles qui ont un DS à venir, puis celles qui ont un notebook ; une ligne par matière avec la pastille de sa couleur, son état en `--muted` et ses boutons neutres en face (dessous sous 600 px). Les matières sans document accepté sont repliées en bas (`details`). Sans identifiant Google, une phrase renvoie à Ressources. Affichage immédiat d'après le suivi, puis vérification chez Google, une matière après l'autre : seule la ligne qui change est redessinée, les lignes ne bougent plus sauf une fois à l'arrivée des DS. Aucun envoi ne part de cette page tout seul.
- Page d'un DS (`#/ds`, sans entrée à elle : « Révision » est actif et le lien de retour dit « Révision ») : en-tête sur toute la largeur, avec le compte à rebours en `--fs-xl` (rouge la veille et le jour même, orange dans la semaine, comme la carte « DS à venir »). Dessous, les documents à gauche et une colonne de 400 px pour l'enjeu et les notes ; une seule colonne sous 1080 px, dans le même ordre. Les groupes de documents se replient (dépliés d'office jusqu'à 15 documents, sinon seulement le premier). Les moyennes simulées gardent l'italique hachuré du simulateur. Une estimation est toujours annoncée par un encadré « Estimation » au-dessus du curseur ; sans calcul fiable, une phrase remplace les chiffres.
- « Réviser avec mon IA » (`css/views/reviser.css`) : bouton principal en haut de « À réviser », présent même quand Moodle ne répond pas. Il ouvre la modale commune, large de 980 px : les choix à gauche, la consigne modifiable à droite, le bouton « Préparer » toujours visible en bas. Sous 760 px, feuille en bas d'écran sur une colonne. Boutons radio et cases natifs, documents dans une liste qui défile, ceux sans fichier grisés avec la raison. La consigne suit les choix tant que l'étudiant ne l'a pas modifiée ; ensuite elle ne change plus sans son accord (« La refaire »). Au-delà de 3 fichiers, une phrase sous le titre, sans alerte ni blocage. L'écran de résultat reprend la même grille : fichiers reçus (coche verte), état de la copie et du dossier, manquants dans l'encadré d'erreur, liens vers les IA en boutons neutres. Le chemin du dossier n'apparaît que si le système n'a pas su l'ouvrir.
- Gemini Notebook, ligne (`css/views/notebook.css`) : dans Ressources, un encadré sous le titre de la matière (une phrase, un ou deux boutons neutres), seulement si un identifiant Google est enregistré. Google non connecté et pas encore de notebook : « 12 documents peuvent aller dans Gemini Notebook. » et « Créer mon notebook », qui passe par Google puis ouvre la fenêtre d'envoi. Notebook à jour : « Ouvrir mon notebook » et « Voir les documents » en bouton discret. Notebook disparu : « Ton notebook n'est plus accessible. » et « Créer un nouveau notebook ». Elle s'affiche tout de suite d'après le suivi puis se corrige seule, sans message si Google ne répond pas ; un bouton redessiné garde le focus.
- Gemini Notebook, page d'un DS : quand la matière a un notebook, « Réviser dans mon notebook » est le bouton principal et « Réviser avec mon IA » passe à côté en bouton neutre ; les nouveautés tiennent dans le même encadré que la ligne, en dessous. Sans notebook, la page est inchangée.
- Gemini Notebook, fenêtre d'envoi : modale commune, large de 640 px. « Tout cocher » et « Tout décocher » en boutons discrets collés en haut de la liste ; sans effet, ils sont pâlis (`aria-disabled`) et gardent le focus. Documents groupés par type avec leur état écrit en toutes lettres, case « Envoyer tout seul » sous la liste quand le notebook existe, puis barre de progression et état par ligne, puis résultat. Après un envoi, « Réviser » est le bouton principal et remplace cette fenêtre par la consigne ; s'il y a des échecs, « Réessayer » passe à côté en bouton neutre, et reste le bouton principal quand aucun document n'est prêt. « Ouvrir mon notebook » reste dans le texte. Un refus qui se règle ailleurs (compte jamais ouvert, API non activée) a son bouton sous le message, « Réessayer » reste dans le pied. Un seul défilement, le pied reste visible. Sous 760 px, feuille en bas d'écran. Le focus va sur le titre à chaque écran ; une seule zone annoncée.
- Gemini Notebook, fenêtre « Réviser dans mon notebook » (`features/notebook/reviser.js`) : même modale, les quatre choix en boutons radio, « Quelle notion ? » pour Explique-moi, la consigne modifiable (jamais remplacée sans accord, « La refaire »). « Copier et ouvrir mon notebook » copie puis ouvre l'onglet ; ensuite l'état de la copie et le lien « Ouvrir mon notebook » restent dans le pied.
- Réglages, section « Gemini Notebook » : seulement si un identifiant Google est enregistré. Une ligne `set-row` « Compte Google » (pastille et état, bouton neutre « Connecter » ou « Déconnecter »), une aide dessous, et le refus de Google en `check bad` avec le lien pour retirer l'accès. Le texte d'aide dépend de l'identifiant : « le compte Google qui a créé le projet » avec le personnel, « ton compte personnel, pas celui de la fac » avec le commun.
- Gemini Notebook, avant de partir chez Google (`features/notebook/connexion.js`, identifiant commun seulement) : petite modale « Connecter Google », six phrases, « Annuler » et « Continuer vers Google », marges resserrées sous 760 px pour tenir sans défiler ; le focus va sur le titre, elle peut se poser sur la fenêtre d'envoi. Toutes les entrées passent par ce module. Avec le commun, aucun texte ne parle d'« API » ni d'un projet Google à créer.
- Gemini Notebook, connexion expirée : « Ta connexion à Google a expiré. » et « Reconnecter » à la place de « Connecter » (Révision, Ressources, page d'un DS, fenêtre d'envoi, Réglages), avec retour au même endroit. Une déconnexion voulue garde les textes habituels.
- Gemini Notebook, notebook inaccessible : « Tu as peut-être choisi un autre compte Google. » et « Changer de compte » en bouton secondaire à côté de « Créer un nouveau notebook », qui demande toujours confirmation.

## Icônes

Un seul jeu : `web/js/core/icons.js`, `icon(nom, 16 | 20)`. Grille 20 × 20, trait de 1,5 px réel (`vector-effect: non-scaling-stroke`), extrémités rondes. 20 px pour le menu et les en-têtes, 16 px pour les boutons et les lignes. `index.html` les demande par `data-icon`. `tests/test_front_modules.py` échoue si un `<svg>` apparaît ailleurs, si un nom est inconnu ou si une feuille de style dimensionne un `svg`.

## Mouvement

- À l'arrivée, un seul moment (une fois par session) : les barres d'UE se remplissent et la moyenne apparaît, 600 ms en tout. Les couleurs et le verre n'ajoutent aucune animation.
- Ensuite, seulement des réponses à une action (changement de vue, modale, actualisation). L'aurora et les squelettes de chargement ne bougent pas.
- `prefers-reduced-motion` : plus aucune animation.

## Contrastes mesurés

WCAG 2.1, calculés sur les jetons. Le texte posé sur l'aurora ou sur le verre a aussi été mesuré sur les pixels des captures (accueil, connexion, planning semaine et jour, Notes ; 390 à 2560 px ; avec et sans `backdrop-filter`) : au moins 5,1:1 en clair, 4,9:1 en sombre pour le texte, 6,0:1 pour les grands chiffres.

| Paire | Usage | Seuil | Clair | Sombre |
|---|---|---|---|---|
| `--ink` sur `--paper` | texte principal | 4,5:1 | 17,14:1 | 17,03:1 |
| `--muted` sur `--paper` | méta, libellés | 4,5:1 | 7,36:1 | 9,00:1 |
| `--ink-2` sur `--paper` | texte secondaire | 4,5:1 | 11,90:1 | 12,88:1 |
| `--muted` sur `--select` | compteur, élément actif | 4,5:1 | 6,36:1 | 7,24:1 |
| `--ink` sur `--select` | élément choisi | 4,5:1 | 14,81:1 | 13,69:1 |
| `--muted` sur `--hover` | ligne survolée | 4,5:1 | 6,70:1 | 8,03:1 |
| `--blue` sur `--paper` | liens, « Déposer » | 4,5:1 | 6,99:1 | 9,06:1 |
| `--orange-ink` sur `--paper` | urgence | 4,5:1 | 6,41:1 | 10,60:1 |
| `--red` sur `--paper` | retard, moyenne sous 8 | 4,5:1 | 6,01:1 | 8,54:1 |
| `--on-accent` sur `--blue` | bouton principal | 4,5:1 | 6,99:1 | 9,06:1 |
| texte des cours en verre (pixels, sur le voile) | frise et semaine | 4,5:1 | 5,38:1 | 4,89:1 |
| même texte, sans `backdrop-filter` (pixels) | repli opaque | 4,5:1 | 6,30:1 | 4,88:1 |
| `--grad-a` et `--grad-b` sur `--paper` | moyenne en dégradé | 3:1 (grand chiffre) | 6,99:1 et 6,96:1 | 9,06:1 et 9,39:1 |
| moyenne en dégradé (pixels, sur le rail et l'aurora) | accueil, page Notes | 3:1 | 6,01:1 | 7,84:1 |
| `--t-*` (plein) sur `--line-2` | fin des barres d'UE | 3:1 | 3,24 à 3,57:1 | 6,58 à 7,24:1 |
| `--t-*` (plein) sur `--paper` | points de couleur | 3:1 | 3,76 à 4,13:1 | 7,99 à 8,80:1 |
| `--t-*-ink` sur `--paper` | texte dans une teinte | 4,5:1 | 6,25 à 6,85:1 | 11,54 à 12,23:1 |
| `--podium-*-ink` sur `--podium-*` | rang or, argent, bronze | 4,5:1 | 8,39 / 11,25 / 8,23:1 | 9,00 / 10,41 / 7,75:1 |
| `--on-danger` sur `--danger` | écran rouge du dépôt | 4,5:1 | 5,62:1 | 5,62:1 |
| `--blue-ink` sur `--blue-tint` | étiquette « Nouveau » | 4,5:1 | 8,82:1 | 9,18:1 |
| `--green` sur `--paper` | rendu, connecté | 4,5:1 | 6,08:1 | 10,42:1 |
| `--field` sur `--surface` | bordure de champ | 3:1 | 3,61:1 | 3,47:1 |
| `--blue` sur `--paper` | anneau de focus | 3:1 | 6,99:1 | 9,06:1 |
| `--ink` sur `--line-2` | barre ≥ 10 sur son rail | 3:1 | 14,81:1 | 14,02:1 |
| `--orange-ink` sur `--line-2` | barre de 8 à 10 | 3:1 | 5,54:1 | 8,73:1 |
| `--red` sur `--line-2` | barre sous 8 | 3:1 | 5,19:1 | 7,03:1 |
| `--orange-ink` sur `--track` | ligne « maintenant » | 3:1 | 5,48:1 | 8,63:1 |
| `--orange-ink` sur `--paper` | cercle de date urgente | 3:1 | 6,41:1 | 10,60:1 |
| `--line` sur `--paper` | filet décoratif (pas de seuil) | – | 1,27:1 | 1,38:1 |

## Reste à faire (phase C)

Les feuilles `views/` autres que l'accueil sont encore celles de la v1, posées sur le nouveau socle. Les alias `--fs-2xl` et `--fs-3xl` disparaîtront avec elles. L'audit web-design-guidelines sera refait à ce moment-là.
