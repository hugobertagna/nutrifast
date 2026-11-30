# NutriFast

Valeurs nutritionnelles (calories, protéines, glucides, lipides, sucres, sel) des produits des chaînes de fast-food en France, relevées sur les sources officielles des enseignes.

> **Statut : phase 0 (socle).** Aucune donnée n'est encore collectée. Le plan complet est dans [PLAN.md](PLAN.md).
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
| CLI scrapers | `uv run nutri --version` |
| API en local | `uv run uvicorn nutrifast_api.main:app --reload` puis http://127.0.0.1:8000/docs |
| Test smoke du schéma | `psql "<DATABASE_URL>" -v ON_ERROR_STOP=1 -f supabase/tests/smoke.sql` |
| App : types / lint | `cd apps/mobile && npm run typecheck && npm run lint` |
| App : lancer | `cd apps/mobile && npx expo start` (puis `w` pour le web) |

La base locale Supabase écoute sur `postgresql://postgres:postgres@127.0.0.1:54322/postgres`.

## Intégration continue

`.github/workflows/ci.yml`, sur chaque PR et sur `main` :

- **python** : ruff, mypy strict, pytest ;
- **database** : migrations + seed + test smoke sur un PostgreSQL 17 ;
- **mobile** : `tsc --noEmit` + ESLint.

## Cadre légal

Le projet respecte le robots.txt et les CGU de chaque site, limite son débit, s'identifie et ne contourne aucune protection. Le statut par enseigne est tenu dans [docs/legal-matrix.md](docs/legal-matrix.md). Le détail est dans [PLAN.md §9](PLAN.md#9-cadre-légal-et-éthique).

## Feuille de route

| Phase | Contenu | Statut |
|---|---|---|
| 0 | Repo, CI, base de données | en cours |
| 1 | Scrapers Burger King + Quick, pipeline, base remplie | — |
| 2 | API | — |
| 3 | App MVP | — |
| 4 | Toutes les enseignes, cron hebdo, monitoring | — |
| 5 | Fonctionnalités V2 | — |
