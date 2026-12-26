# 🗳️ BDE-Vote — Directives

Application Django de gestion des élections du Bureau des Étudiants.
Python 3.12 · Django 5.2 · Bootstrap 5 · SQLite (dev) / PostgreSQL / MySQL

## 1. Installation

**Windows (PowerShell)** :
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # données de test (ou : createsuperuser)
python manage.py runserver 8123
```
**Linux / Mac** : `source venv/bin/activate` à la place de `venv\Scripts\Activate.ps1`.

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
| 2. Importer les étudiants (CSV/Excel) | Admin | `/import/` (colonnes : `matricule, nom, prenom, email, filiere`) → télécharger le CSV des identifiants (affichés **une seule fois**) |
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
- **Partir d'une base vide.** Le serveur refuse de démarrer si un compte de démonstration accepte encore son mot de passe public, et ces mots de passe ne permettent jamais de se connecter en production.
- **Sauvegardes** : copier la base chaque jour, dans un endroit protégé. Elle contient des données personnelles.
- **Mises à jour** : `pip install -U -r requirements.txt` puis `python manage.py test`, régulièrement.

## 7 bis. Protections en place

| Risque | Protection | Fichier |
|---|---|---|
| Deviner un mot de passe | 5 essais par identifiant et par adresse, puis blocage de 15 minutes | `comptes/securite.py` |
| Attaque inaperçue | Connexions ratées et blocages visibles dans `/admin/`, alerte sur l'accueil si un compte administrateur est bloqué. Adresse Internet conservée 30 jours, texte saisi jamais enregistré | `comptes/models.py` |
| Mot de passe connu de l'administration | Provisoire : à changer à la première connexion | `comptes/securite.py` |
| Ordinateur partagé | Session de 2 heures, fermée avec le navigateur | `settings.py` |
| Script injecté dans une page | Seuls les scripts du site s'exécutent (CSP) | `comptes/securite.py` |
| Fichier piégé | Vrai PDF (10 Mo), vraie image PNG/JPG/WEBP (2 Mo) | `campagnes/validateurs.py` |
| Programme lu avant validation | Fichiers servis après vérification des droits | `campagnes/views.py` |
| Triche par l'administration | Listes et électeurs figés dès l'ouverture, seule la date de fin est modifiable | `*/admin.py` |
| Action contestée | Journal des actions en lecture seule, imports d'électeurs compris (`/admin/` → Entrées d'historique) | `comptes/admin.py` |
| Ordre d'arrivée des bulletins | Supprimé de la base SQLite | `vote/migrations/0002` |

**Limites à connaître**
- Une personne qui a un accès direct au serveur ou au fichier de la base peut tout modifier : limiter cet accès.
- Un administrateur peut réinitialiser le mot de passe d'un étudiant et voter à sa place. Le journal en garde la trace.
- PostgreSQL et MySQL gardent des informations internes sur l'ordre des écritures. SQLite est préférable pour le secret du vote.
- Ne pas modifier la structure de `Bulletin` sans refaire l'opération de `vote/migrations/0002` (un test le vérifie).

## 8. Points d'attention

- Ne jamais ajouter de journalisation qui associe un électeur à son choix (logs, signaux, horodatage sur `Bulletin`).
- Pour retirer un administrateur : changer son rôle suffit, tous ses droits disparaissent aussitôt.
- L'import crée un hash de mot de passe par étudiant : compter quelques secondes pour ~100 comptes.

## 9. Pistes d'amélioration

Réinitialisation de mot de passe par e-mail, journal d'audit des actions admin, double validation de la clôture,
participation par filière, envoi des identifiants par e-mail.
