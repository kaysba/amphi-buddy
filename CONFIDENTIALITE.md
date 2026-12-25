# Confidentialité d'Amphi Buddy

*Dernière mise à jour : 24 décembre 2026*

Amphi Buddy est une application étudiante, gratuite et open source, qui fonctionne sur ton ordinateur. Elle n'est ni un service officiel de l'université, ni un produit de Google.

## En bref

- Amphi Buddy n'a pas de serveur : le développeur ne reçoit et ne voit aucune de tes données.
- Pas de publicité, pas de statistiques, pas de vente de données.

## Ce qui reste sur ton ordinateur

Dans le dossier de données d'Amphi Buddy :

- tes réglages (dont ton lien d'emploi du temps et ton adresse mail) et tes jetons de connexion ;
- ton identifiant, ton prénom et ton adresse mail mémorisés, si tu coches « Se souvenir de moi » ;
- l'état de tes devoirs ;
- les documents préparés pour réviser ;
- le suivi des documents envoyés et le journal de l'application.

Dans ton navigateur : le thème, tes cases « Revu » et ce que tu as déjà vu, pour « Depuis ta dernière visite » (titres, horaires et salles de tes cours, dates limites, identifiants des devoirs, des documents et des notes, jamais la valeur d'une note).

Ton mot de passe n'est jamais enregistré sur le disque : il sert seulement à te connecter aux services de ton université.

L'application échange directement avec les services que tu utilises : Moodle, l'emploi du temps, les notes et, si tu les connectes, tes mails Outlook et Gemini Notebook.

## Google et Gemini Notebook

Cette connexion est facultative.

- **Accès demandé** : Google donne accès à tous tes notebooks. Amphi Buddy n'utilise que ceux qu'il a créés.
- **Ce qui est envoyé à Google** : les documents de cours que tu choisis, leur nom et le nom de la matière. Si tu actives l'envoi automatique, les nouveaux documents de la matière partent aussi.
- **Ce qui n'est pas envoyé par cette connexion** : tes notes, tes mails, ton identifiant universitaire et tes rendus.
- **Ce qui est lu chez Google** : l'état de tes notebooks créés par Amphi Buddy et de leurs documents, pour te l'afficher.
- **Où sont gardées ces données** : les jetons Google et le suivi des envois restent sur ton ordinateur. Rien n'est transmis au développeur ni à quelqu'un d'autre.

L'utilisation des informations reçues des API Google respecte les [règles de Google sur les données utilisateur](https://developers.google.com/terms/api-services-user-data-policy), y compris les exigences d'utilisation limitée. Les documents envoyés sont ensuite soumis aux [règles de confidentialité de Google](https://policies.google.com/privacy).

## Retirer l'accès et effacer

- **Réglages → Gemini Notebook → Déconnecter**, ou <https://myaccount.google.com/permissions>.
- Tes notebooks restent chez Google : supprime-les sur <https://notebook.google.com>.
- **Réglages → Tout effacer de cet ordinateur** supprime tes réglages, tes connexions, les documents préparés et les données du navigateur. **Il ne retire pas l'accès chez Google** : clique d'abord sur **Déconnecter**.
- **Tout effacer** garde le journal, ton `config.py` s'il existe (il peut contenir un jeton Moodle), l'identifiant de ton projet Google (`google_client.json`) s'il y en a un, et les icônes de raccourci. Pour tout enlever, supprime ensuite le dossier de données.

## Contact

Une question : <https://github.com/kaysba/amphi-buddy/issues>. Ce site est public : n'y mets aucune information personnelle.
