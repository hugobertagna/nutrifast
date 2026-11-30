# NutriFast

Valeurs nutritionnelles (calories, protéines, glucides, lipides, sucres, sel) des produits des chaînes de fast-food en France, relevées sur les sources officielles des enseignes.

> **Statut : phase 1 (scrapers Burger King + Quick).** Les données sont collectées dans une base locale uniquement : rien n'est publié tant que les réserves de la [matrice légale](docs/legal-matrix.md) ne sont pas levées. Le plan complet est dans [PLAN.md](PLAN.md).
>
> Valeurs indicatives, issues des informations publiées par chaque enseigne. Se référer à l'enseigne pour toute information officielle. NutriFast n'est affilié à aucune des enseignes citées.

## Architecture

```text
scrapers (Python) ──► pipeline (normalisation + qualité) ──► PostgreSQL (Supabase) ──► API FastAPI ──► app Expo (iOS / Android / web)
```

Détails : [PLAN.md §1](PLAN.md#1-architecture-globale).

| Dossier | Contenu |
|---|---|
| `packages/core` | Modèles partagés (Pydantic), énumérations alignées sur les contraintes SQL |
| `scrapers` | Scrapers par enseigne, pipeline, CLI `nutri` |
| `services/api` | API FastAPI en lecture seule |
| `apps/mobile` | App Expo (React Native, TypeScript) |
| `supabase` | Config Supabase, migrations SQL, seed, test smoke du schéma |
| `docs` | Matrice légale par enseigne, guides |

## Prérequis

- [uv](https://docs.astral.sh/uv/) ≥ 0.5 (gère aussi Python ≥ 3.12)
- Node.js ≥ 22 et npm
- Docker Desktop (pour la base locale Supabase)
- CLI Supabase : utilisée via `npx supabase@3.4.0` (pas d'installation globale nécessaire)

## Démarrage

```bash
# Python : installe les 3 paquets du workspace + outils de dev
uv sync --all-packages

# App mobile
cd apps/mobile && npm install && cd ../..

# Base locale (Docker doit tourner) : applique migrations + seed
npx supabase@3.4.0 start
npx supabase@3.4.0 db reset
```

## Commandes utiles

| Action | Commande |
|---|---|
| Lint Python | `uv run ruff check .` |
| Formatage Python | `uv run ruff format .` |
| Types Python (strict) | `uv run mypy` |
| Tests Python (hors réseau) | `uv run pytest -m "not live and not db"` |
| Tests base de données (Supabase local démarré) | `uv run pytest -m db` |
| Lister les scrapers | `uv run nutri brands` |
| Collecter et charger en base | `uv run nutri scrape burger-king quick` (ou `--all`) |
| Collecter sans écrire en base | `uv run nutri scrape quick --dry-run --issues` |
| Rejouer un snapshot archivé (sans réseau) | `uv run nutri reparse quick snapshots/quick/<horodatage>` |
| Enregistrer des fixtures locales | `uv run nutri record quick` (non commitées : dépôt public) |
| API en local | `uv run uvicorn nutrifast_api.main:app --reload` puis http://127.0.0.1:8000/docs |
| Test smoke du schéma | `psql "<DATABASE_URL>" -v ON_ERROR_STOP=1 -f supabase/tests/smoke.sql` |
| App : types / lint | `cd apps/mobile && npm run typecheck && npm run lint` |
| App : lancer | `cd apps/mobile && npx expo start` (puis `w` pour le web) |

La base locale Supabase écoute sur `postgresql://postgres:postgres@127.0.0.1:54322/postgres`.

## Scrapers

Chaque enseigne est **un module** dans `scrapers/src/nutrifast_scrapers/brands/`. Il contient une sous-classe de `BaseScraper` décorée par `@register`, avec trois méthodes :

- `fetch()` : seule méthode qui accède au réseau, toujours via `PoliteHttpClient` ;
- `parse()` : fonction pure qui transforme les documents bruts en enregistrements propres à l'enseigne ;
- `normalize()` : fonction pure qui produit le schéma commun.

Le pipeline s'occupe du reste :

1. archiver les réponses brutes dans `snapshots/` (dossier ignoré par git) ;
2. appliquer les contrôles qualité, puis écarter les lignes en erreur ;
3. décider si le run est publiable (le run est rejeté s'il est suspect) ;
4. charger en base avec l'historique des valeurs.

| Enseigne | Source | Requêtes / run | Produits | Lignes nutrition |
|---|---|---|---|---|
| Burger King | catalogue JSON embarqué dans une page `/produit/` + sitemap | 3 | 108 (134 variantes) | 268 (portion + 100 g) |
| Quick | PDF « Déclaration nutritionnelle » (lien lu sur l'accueil) | 4 | 156 (186 variantes) | 368 (4 écartées par le contrôle qualité) |

Le client HTTP lit robots.txt (y compris le `Crawl-delay`), attend au moins 3 s entre deux requêtes vers un même hôte et s'identifie avec `NutriFastBot/0.1 (+https://github.com/hugobertagna/nutrifast)`. Ce user-agent se change avec la variable `NUTRIFAST_USER_AGENT`. Un blocage (403, challenge anti-bot) arrête le run en statut `blocked`, sans nouvel essai.

## Intégration continue

`.github/workflows/ci.yml`, sur chaque PR et sur `main` :

- **python** : ruff, mypy strict, pytest ;
- **database** : migrations + seed + test smoke sur un PostgreSQL 17, puis tests du loader (historique, disjoncteur) ;
- **mobile** : `tsc --noEmit` + ESLint.

## Cadre légal

Le projet respecte le robots.txt et les CGU de chaque site, limite son débit, s'identifie et ne contourne aucune protection. Le statut par enseigne est tenu dans [docs/legal-matrix.md](docs/legal-matrix.md). Le détail est dans [PLAN.md §9](PLAN.md#9-cadre-légal-et-éthique).

## Feuille de route

| Phase | Contenu | Statut |
|---|---|---|
| 0 | Repo, CI, base de données | fait |
| 1 | Scrapers Burger King + Quick, pipeline, base remplie | fait (en validation) |
| 2 | API | — |
| 3 | App MVP | — |
| 4 | Toutes les enseignes, cron hebdo, monitoring | — |
| 5 | Fonctionnalités V2 | — |
