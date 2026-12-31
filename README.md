# GetAJob

Outil Python personnel d'automatisation de veille d'offres d'emploi, de scoring par LLM et de rédaction de lettres de motivation, adossé à une base SQLite.

## Fonctionnement

Le pipeline s'exécute actuellement en **2 étapes manuelles** :

1. **Collecte et évaluation (`main.py`)**
   - Collecte les offres depuis :
     - **Flux RSS** (`RssJobCollector`) : 6 flux LinkedIn via une stack externe RSSHub + Full-Text RSS (`http://localhost:8081` → `rsshub:1200`), pour *Ingénieur DevOps*, *Science des données* et *data scientist* sur les 7 derniers jours (`geoId=90009886` : **Genève**, `geoId=90009889` : **Lausanne**).
     - **Pages HTML** (`SimpleHtmlJobCollector`) : recherches `jobup.ch` (Genève et Lausanne, *data scientist*, 7 derniers jours), avec récupération de la page de détail de chaque annonce.
     - **API JSON** (`JsonApiJobCollector`) : supporté et prêt à être configuré (`json_sources` dans `config/settings.py`).
   - Déduplique les offres par hash SHA-256 de l'URL nettoyée (suppression du fragment `#` et des paramètres `utm_*`, `ref`, `fbclid`, `gclid`).
   - Évalue chaque nouvelle offre (`decision = 'new'`) via **Google Gemini** (`google-genai`) en sortie structurée Pydantic (`JobScoringResult`), à partir de votre profil (`data/profile/cv.md` et `data/profile/context.md`).
   - Classe chaque offre en `shortlisted` si `match_score >= score_threshold` (`70` par défaut) et sans `constraint_alert`, sinon `rejected`. En cas d'erreur API, l'offre reste en `new` pour être retentée au prochain lancement.

2. **Génération des lettres de motivation (`generate_letters.py`)**
   - Récupère les offres `shortlisted` (score `>= 70`) qui n'ont pas encore de lettre.
   - Pour chaque offre :
     - Effectue une recherche web sur l'entreprise via **Google Search grounding** de Gemini (désactivée pour le reste du lot si indisponible/quota atteint).
     - Rédige une lettre de 250 à 350 mots dans la langue de l'offre en s'inspirant du style des exemples présents dans `data/profile/letters/`.
   - Enregistre `lettre.md` et `recherche.md` dans `data/letters/<id>_<entreprise>_<poste>/`, sauvegarde le chemin dans la table `applications` et régénère `data/letters/INDEX.md`.

## Structure du projet

```text
GetAJob/
├── config/
│   └── settings.py          # Configuration (chemins, sources, seuil, modèle LLM)
├── src/
│   ├── models.py            # Modèles JobOfferInput et JobScoringResult
│   ├── collectors/          # Collecteurs RSS, HTML et API JSON
│   ├── llm/                 # Client Gemini, scorer d'offres et rédacteur de lettres
│   └── tracker/             # Dépôt SQLite (job_offers, applications)
├── tests/                   # Tests unitaires pytest
├── main.py                  # Étape 1 : collecte et scoring
├── generate_letters.py      # Étape 2 : recherche entreprise et lettres
└── requirements.txt
```

Le dossier `data/` (base SQLite, profil, lettres générées) et le fichier `.env` sont ignorés par Git.

## Prérequis

- Python 3.11+
- Un conteneur externe **RSSHub + Full-Text RSS** démarré et accessible sur `http://localhost:8081` (nécessaire pour les flux RSS LinkedIn).
- Une clé API **Google Gemini** (`LLM_API_KEY`).

## Installation

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configuration

Créez un fichier `.env` à la racine :

```env
LLM_API_KEY=votre_cle_api_gemini
LLM_MODEL=gemini-2.5-flash
```

> **Note :** La valeur par défaut de `LLM_MODEL` dans `config/settings.py` est encore `"gpt-4o-mini"`, mais le client actuel ([client.py](src/llm/client.py)) utilise exclusivement le SDK Google Gemini (`google-genai`). Pensez donc à définir explicitement un modèle Gemini dans `.env`.

Préparez les fichiers de profil (non versionnés) :

- `data/profile/cv.md` : votre CV en Markdown.
- `data/profile/context.md` : vos contraintes, préférences et contexte de recherche.
- `data/profile/letters/` *(optionnel)* : exemples de lettres (`.md` ou `.txt`) pour guider le style rédactionnel.

## Utilisation

Lancer la collecte et le scoring :

```powershell
python main.py
```

Générer les lettres pour les offres retenues :

```powershell
python generate_letters.py
```

Exécuter les tests :

```powershell
pytest
```

## Roadmap

- **Séparation des fournisseurs LLM** : utiliser `gpt-4o-mini` (OpenAI) pour le scoring et la rédaction des lettres, et réserver Gemini uniquement à la recherche web afin d'économiser le quota Gemini.
- **Suivi des candidatures et relances** : exploiter les colonnes déjà présentes dans la table `applications` (`applied_at`, `last_followup_at`, `followup_count`, `next_followup_due`, `draft_followup_path`, `notes`).
- **Automatisation** : planifier l'exécution quotidienne (tâche planifiée / cron) au lieu du lancement manuel.
- **Généralisation** : externaliser les éléments codés en dur (ex. signature dans `src/llm/letter_writer.py`, sources de veille dans `config/settings.py`) afin de rendre l'outil réutilisable.
- **Interface web** : exposer la configuration, le suivi des offres et les lettres générées via une interface web.
