# 🗳️ BDE-Vote — Directives

Application Django de gestion des élections du Bureau des Étudiants.
Python 3.12 · Django 5.2 · Bootstrap 5 · SQLite (dev) / PostgreSQL / MySQL

## 1. Installation

**Nouveau dans l'équipe ?** Suivez le [guide pas à pas (PDF, 2 pages)](docs/guide-collegues.pdf) : récupérer le projet, le lancer, proposer une modification.

**Windows (PowerShell)** :
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # données de test (ou : createsuperuser)
python manage.py runserver 8123
```
**Linux / Mac** : `source .venv/bin/activate` à la place de `.venv\Scripts\Activate.ps1`.

Le site tourne sur http://127.0.0.1:8123/ — connexion avec le **matricule** + mot de passe.

**Données de test (dev uniquement, sur une base vide) :** `python manage.py seed_demo`. La commande refuse d'agir
si la base contient de vrais comptes, et ne modifie jamais un compte existant.
→ `admin/admin12345` · `DIR001/directeur123` · `ETU001/etudiant123` (ETU001…ETU005).

## 1 bis. Identité du DIT (logo, photos, couleurs, police)

Le design s'inspire du site de l'école, https://dit.sn/. Les informations de l'école sont dans `ECOLE`
(fin de `bde_vote/settings.py`) : nom, adresse, contacts, logo, photos et galerie « La vie du BDE ».
Les images viennent de dit.sn et sont copiées, allégées, dans `static/img/`. Pour en changer, remplacer le fichier.

Page d'accueil publique : `templates/landing.html` (visible sans connexion), tableau de bord : `templates/accueil.html`.
Couleurs : variables `--petrole`, `--turquoise`, `--jaune`... en haut de `static/css/bde.css`
(et `templates/admin/base_site.html` pour l'administration).
Police : `--police` (même fichier) et `static/fonts/`. Bootstrap est dans `static/vendor/` : le site ne charge rien depuis l'extérieur.

## 2. Base PostgreSQL / MySQL (optionnel)

Par défaut : SQLite. Pour PostgreSQL, définir les variables d'environnement :
```bash
export DB_ENGINE=postgres DB_NAME=bde_vote DB_USER=bde_vote DB_PASSWORD=... DB_HOST=localhost
```
(`DB_ENGINE=mysql` pour MySQL). Créer la base avant `migrate`.

## 3. Déroulé d'une élection

| Étape | Qui | Où |
|---|---|---|
| 1. Créer l'élection + dates | Admin | `/admin/` → Élections |
| 2. Importer les étudiants (CSV/Excel) | Admin | `/import/` (colonnes : `matricule, nom, prenom, email, filiere`, [modèle Excel](docs/modele-import-etudiants.xlsx)) → télécharger le CSV des identifiants (affichés **une seule fois**) |
| 3. Créer le compte du Directeur (rôle « Directeur de campagne ») + la candidature | Admin | `/admin/` → Utilisateurs, puis Candidatures |
| 4. Compléter la fiche (nom, slogan, logo, membres) et soumettre (elle est alors verrouillée) | Directeur | `/listes/ma-fiche/` |
| 5. Rédiger / soumettre le programme | Directeur | `/listes/mon-programme/` |
| 6. Valider candidatures et programmes (ou « À corriger » + commentaire) | Admin | `/admin/` → actions de liste |
| 7. **Ouvrir le vote** (action sur l'élection) | Admin | `/admin/` → Élections |
| 8. Suivre la participation | Admin | `/elections/participation/` |
| 9. Voter (une fois, ou vote blanc) | Étudiant | `/vote/` |
| 10. **Clôturer**, consulter/exporter (CSV), puis **Publier** | Admin | `/admin/` → Élections, `/resultats/` |

Statuts d'une élection : *En préparation → Vote ouvert → Vote clôturé → Résultats publiés*
(le statut ne se modifie que par les actions, jamais à la main).

## 4. Règles du cahier des charges et où elles sont appliquées

- **Seuls les inscrits votent** → `vote/services.py` (`InscriptionElectorale`).
- **Un seul vote, définitif** → passage conditionnel de `a_vote` dans une transaction atomique.
- **Un vote ouvert reste toujours affiché** → `elections/utils.py::election_courante()`. Un seul vote peut être ouvert à la fois.
- **Seul l'administrateur** ouvre, clôture, publie et fixe la période de vote → `elections/admin.py`.
- **Plage horaire** → `Election.vote_possible()` (statut *ouvert* **et** dates).
- **Programme visible après validation / verrouillé une fois le vote ouvert** → `Programme.save()`, vues, admin.
- **Vote secret** → `Bulletin` n'a **aucun** lien vers l'électeur, **aucun horodatage**, identifiant UUID aléatoire.
- **Aucun résultat avant clôture** → `resultats/views.py::peut_voir` (admin après clôture, tout le monde après publication).

## 5. Architecture

`comptes` (utilisateurs, rôles, import) · `elections` (élection, liste électorale, participation) ·
`campagnes` (listes, programmes) · `vote` (bulletin, enregistrement) · `resultats` (dépouillement, export).

## 6. Tests

```bash
python manage.py test        # double vote, anonymat, plage horaire, résultats masqués, import, sécurité…
```

## 7. Passage en production (bonus déploiement)

`manage.py` travaille en mode développement ; `gunicorn` démarre toujours en mode production
et refuse de démarrer sans une vraie clé secrète.

```bash
# Générer la clé une seule fois, la garder secrète et hors de Git :
python -c "import secrets; print(secrets.token_urlsafe(64))"

export DEBUG=0 SECRET_KEY='la-cle-generee' ALLOWED_HOSTS=mondomaine.sn
export CSRF_TRUSTED_ORIGINS=https://mondomaine.sn NB_PROXYS=1    # 1 = un Nginx devant Django
pip install gunicorn
python manage.py migrate && python manage.py collectstatic
python manage.py createsuperuser
python manage.py check --deploy
gunicorn bde_vote.wsgi
```

- **HTTPS est obligatoire** : le site redirige vers https et le navigateur retient ce choix 30 jours.
- **Nginx** doit écraser les en-têtes envoyés par le visiteur :
  `proxy_set_header X-Forwarded-Proto $scheme;` et `proxy_set_header X-Forwarded-For $remote_addr;`.
  Sans Nginx, laisser `NB_PROXYS=0`.
- **Ne pas servir `/media/` directement par Nginx** : Django vérifie les droits avant d'envoyer un fichier.
- **Partir d'une base vide.** Le serveur refuse de démarrer si un compte de démonstration accepte encore son mot de passe public, et ces mots de passe ne permettent jamais de se connecter en production. Le site refuse aussi qu'on les choisisse.
- **Code à 6 chiffres** : à sa première connexion, chaque administrateur relie son téléphone et note ses codes de secours.
- **Sauvegardes** : copier la base et le dossier `media/` juste avant l'ouverture du vote et juste après la clôture,
  dans un endroit protégé. **Ne pas copier pendant le vote** : comparer deux copies peut révéler le choix d'un électeur.
  Vérifier au moins une fois qu'une copie s'ouvre. Supprimer les copies devenues inutiles.
- **Mises à jour** : chaque mois et avant chaque élection, jamais pendant un vote. `pip install pip-audit` puis
  `pip-audit -r requirements.txt` signale les failles connues ; changer le numéro de version dans `requirements.txt`,
  puis `pip install -r requirements.txt` et `python manage.py test`.
  À surveiller : Pillow 13.0.0 a une faille connue (CVE-2026-137940) dans une fonction que l'application n'utilise pas ;
  passer à la version 13.1.0 dès sa sortie.

## 7 bis. Protections en place

| Risque | Protection | Fichier |
|---|---|---|
| Deviner un mot de passe | 5 essais par identifiant et par adresse, puis blocage de 15 minutes | `comptes/securite.py` |
| Attaque inaperçue | Connexions ratées et blocages visibles dans `/admin/`, alerte sur l'accueil si un compte administrateur est bloqué. Adresse Internet conservée 30 jours, texte saisi jamais enregistré | `comptes/models.py` |
| Mot de passe d'un administrateur volé | Code à 6 chiffres sur téléphone, à usage unique, avec 8 codes de secours. Obligatoire en production, activable depuis « Mon compte » en développement | `comptes/double_facteur.py` |
| Mot de passe connu de l'administration | Provisoire : à changer à la première connexion | `comptes/securite.py` |
| Ordinateur partagé | Session de 2 heures, fermée avec le navigateur, qui ne garde pas de copie des pages | `settings.py`, `comptes/securite.py` |
| Script injecté dans une page | Seuls les scripts du site s'exécutent (CSP) | `comptes/securite.py` |
| Fichier piégé | Vrai PDF (10 Mo), vraie image PNG/JPG/WEBP (2 Mo), extension contrôlée | `campagnes/validateurs.py` |
| Programme lu avant validation | Fichiers servis après vérification des droits | `campagnes/views.py` |
| Triche par l'administration | Listes et électeurs figés dès l'ouverture, seule la date de fin est modifiable | `*/admin.py` |
| Action contestée | Journal des actions en lecture seule, imports d'électeurs compris (`/admin/` → Entrées d'historique) | `comptes/admin.py` |
| Données personnelles gardées sans fin | Page `/confidentialite/`, et action « Effacer l'identité » une fois les résultats publiés (la participation est conservée) | `comptes/admin.py` |
| Ordre d'arrivée des bulletins | Supprimé de la base SQLite | `vote/migrations/0002` |

**Limites à connaître**
- Une personne qui a un accès direct au serveur ou au fichier de la base peut tout modifier : limiter cet accès.
- Un administrateur peut réinitialiser le mot de passe d'un étudiant et voter à sa place. Le journal en garde la trace.
- PostgreSQL et MySQL gardent des informations internes sur l'ordre des écritures. SQLite est préférable pour le secret du vote.
- Ne pas modifier la structure de `Bulletin` sans refaire l'opération de `vote/migrations/0002` (un test le vérifie).

## 7 ter. Téléphone d'un administrateur perdu

1. Utiliser un des codes de secours à la place du code à 6 chiffres.
2. Sinon, un autre administrateur : `/admin/` → Utilisateurs → cocher la personne → « Effacer le code à 6 chiffres ».
3. Sinon, sur le serveur : `python manage.py reinitialiser_code IDENTIFIANT`.

La personne relie ensuite son nouveau téléphone.

## 8. Points d'attention

- Données personnelles : faire valider par l'école la durée de conservation, l'adresse de contact et les démarches auprès
  de la CDP (Commission de protection des données personnelles du Sénégal) avant d'importer de vrais étudiants.
- Ne jamais ajouter de journalisation qui associe un électeur à son choix (logs, signaux, horodatage sur `Bulletin`).
- Pour retirer un administrateur : changer son rôle suffit, tous ses droits disparaissent aussitôt.
- L'import crée un hash de mot de passe par étudiant : compter quelques secondes pour ~100 comptes.

## 9. Pistes d'amélioration

Réinitialisation de mot de passe par e-mail, double validation de la clôture,
participation par filière, envoi des identifiants par e-mail.
