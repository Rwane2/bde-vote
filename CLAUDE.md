# BDE-Vote

Application Django pour l'élection du Bureau des Étudiants. Projet d'école réalisé par trois étudiants qui débutent en Django. Le but est qu'ils apprennent et sachent expliquer tout le code.

## Comment travailler avec nous

- Réponds en français, avec des mots simples.
- Traite une seule petite étape à la fois. Avant de coder, explique ce que tu vas faire et pourquoi, puis attends notre accord.
- Ne crée pas de fichier ou de fonctionnalité que nous n'avons pas demandé.
- Quand le prompt dit « je l'écris moi-même », ne donne pas le code complet : donne des indices, puis relis ce que nous avons écrit.
- Après chaque étape, dis-nous comment vérifier le résultat dans le navigateur, puis pose-nous deux questions pour contrôler que nous avons compris.
- Ne fais ni commit ni push : nous le faisons nous-mêmes.
- Si une demande contredit les règles ci-dessous, dis-le avant de coder.

## Technologies

Python 3.12, Django 5.2, Bootstrap 5, SQLite pour débuter, PostgreSQL ensuite. Interface en français, utilisable sur smartphone. Vues écrites sous forme de fonctions. Code, commentaires et noms de variables en français.

## Applications

| Application | Rôle |
|---|---|
| `comptes` | utilisateurs, connexion, rôles, import des étudiants |
| `elections` | élections, calendrier, liste électorale |
| `campagnes` | listes candidates et programmes |
| `vote` | bulletin et enregistrement du vote |
| `resultats` | dépouillement et export des résultats |

## Modèles

- `Utilisateur` : matricule, nom, e-mail, filière, rôle (admin, directeur, étudiant). On se connecte avec le matricule.
- `Election` : titre, année universitaire, dates de campagne et de vote, statut.
- `Candidature` : nom de la liste, slogan, logo, Directeur de campagne, statut.
- `Membre` : nom et poste d'un membre d'une liste (ajouté par nous, absent du dossier).
- `Programme` : résumé, axes, document PDF, statut de validation.
- `InscriptionElectorale` : électeur inscrit pour une élection, indicateur « a voté ».
- `Bulletin` : liste choisie ou vote blanc, sans aucun lien vers l'électeur.

## Règles à ne jamais casser

1. Seuls les étudiants inscrits sur la liste électorale peuvent voter.
2. Un étudiant vote une seule fois, et son vote est définitif.
3. Le vote n'est possible que pendant la plage horaire fixée par l'administrateur.
4. Un programme n'est visible qu'après validation. Il ne peut plus être modifié une fois le vote ouvert.
5. Le vote est secret. `Bulletin` ne contient ni électeur, ni date, ni numéro qui se suit, et rien dans les journaux ne relie un électeur à son choix.
6. Aucun résultat n'est visible avant la clôture du vote, même par l'administrateur.

Chaque règle est vérifiée côté serveur et possède au moins un test.

## Commandes

- Lancer le site : `python manage.py runserver`
- Après un changement de modèle : `python manage.py makemigrations`, puis `python manage.py migrate`
- Tests : `python manage.py test`

## Git

Une branche par tâche, jamais de travail direct sur `main`. Les fichiers `.env`, `db.sqlite3` et `.venv/` ne vont pas sur GitHub.
