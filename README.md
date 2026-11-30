# NutriFast

Valeurs nutritionnelles (calories, protéines, glucides, lipides, sucres, sel) des produits des chaînes de fast-food en France, relevées sur les sources officielles des enseignes.

> **Statut : phase 3 (app web MVP).** 12 enseignes sont collectées (environ 1 500 produits), servies par l'API et consultables dans l'app web, en ligne sur https://hugobertagna.github.io/nutrifast/ (avec les photos des enseignes, par lien direct). 33 autres enseignes connues sont listées sans valeurs, avec la raison (voir la [matrice légale](docs/legal-matrix.md)). Le plan complet est dans [PLAN.md](PLAN.md).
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
| Régénérer le contrat OpenAPI | `uv run python -m nutrifast_api.openapi` puis `cd apps/mobile && npm run gen:api` |
| Image Docker de l'API | `docker build -f services/api/Dockerfile -t nutrifast-api .` |
| Test smoke du schéma | `psql "<DATABASE_URL>" -v ON_ERROR_STOP=1 -f supabase/tests/smoke.sql` |
| App : types / lint | `cd apps/mobile && npm run typecheck && npm run lint` |
| App : lancer | `cd apps/mobile && npx expo start` puis http://localhost:8081 (l'API doit tourner sur le port 8000 ; autre adresse : `EXPO_PUBLIC_API_URL`) |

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
| McDonald's | brochure nutritionnelle officielle (PDF 38 Mo sur le CDN de McDonald's France ; le site est bloqué par DataDome et n'est jamais collecté) | 2 | 124 (158 variantes) | 316 |
| Domino's | pages produit (`changeSize(...)`, valeurs pour 100 g) | ~90 | 0 : le site répond 403 à notre robot depuis le 30/11/2026, donc run `blocked` | – |
| KFC | aucune : les valeurs nutritionnelles ne sont pas publiées en ligne (vérifié dans un navigateur) | – | 0 | – |
| Five Guys | PDF des valeurs par composant (`Crawl-delay: 10`) | 2 | 61 | portion + 100 g |
| O'Tacos | PDF des valeurs par composant (100 g) | 2 | 114 | 100 g |
| Cojean | PDF « Allergènes & valeurs nutritionnelles » (100 g + poids de la portion) | 3 | 155 | portion (calculée) + 100 g |
| Paul | ~430 fiches produit listées dans le sitemap | ~405 | 367 | portion + 100 g |
| La Mie Câline | ~170 fiches produit listées dans le sitemap (100 g + poids net) | ~173 | 143 | portion (calculée) + 100 g |
| Pomme de Pain | ~100 fiches produit listées dans le sitemap | ~99 | 54 | portion + 100 g |
| Prêt A Manger | accueil → catégories → fiches produit (`__NEXT_DATA__`) | ~123 | 105 | portion + 100 g |
| Sushi Daily | carte → fiches produit (100 g) | ~90 | 57 | 100 g |
| Pokawa | page carte (kcal, protéines, lipides, glucides par bol taille MED) | 1 | 52 | portion |

Une page listée qui n'existe plus (404/410) est ignorée ; un blocage arrête toujours le run. Les enseignes connues sans données exploitables (valeurs non publiées, kcal seules, CGU anti-robots) sont dans la base sans scraper et listées dans l'app.

Le client HTTP lit robots.txt (y compris le `Crawl-delay`), attend au moins 3 s entre deux requêtes vers un même hôte et s'identifie avec `NutriFastBot/0.1 (+https://github.com/hugobertagna/nutrifast)`. Ce user-agent se change avec la variable `NUTRIFAST_USER_AGENT`. Un blocage (403, challenge anti-bot) arrête le run en statut `blocked`, sans nouvel essai.

## API

L'API FastAPI est en lecture seule : les connexions du pool sont ouvertes en `default_transaction_read_only`. Documentation interactive : http://127.0.0.1:8000/docs. Le contrat est versionné dans [services/api/openapi.json](services/api/openapi.json) ; l'app en génère ses types (`apps/mobile/src/api/schema.d.ts`) et utilise un client typé (`apps/mobile/src/api/client.ts`).

| Endpoint | Rôle |
|---|---|
| `GET /brands` | Enseignes, nombre de produits, date de dernière mise à jour, `is_stale` (plus de 21 jours) |
| `GET /brands/{slug}/products` | Produits d'une enseigne (variante par défaut), filtre `category`, pagination |
| `GET /search` | Recherche tolérante aux accents et aux fautes (`q`), filtres `brand`, `category`, `max_kcal`, `min_protein_g`, `min_protein_pct`, `max_sugars_g`, `max_salt_g`, `basis` (portion ou 100 g), `default_only`, tri `sort`, pagination par `cursor` |
| `GET /categories` | Nombre de produits par catégorie (option `brand`) |
| `GET /products/{id}` | Fiche produit : variantes, valeurs par base, source, date de relevé, avertissement |
| `GET /products/{id}/history` | Historique des valeurs (actuelles et passées) |
| `GET /meta/freshness` | Fraîcheur par enseigne et texte d'avertissement |
| `GET /health` | Sonde de vie (sans base de données) |

Réponses `GET` en `Cache-Control: public, max-age=300` avec `ETag` (304 si inchangé), CORS en GET seulement, limite de 120 requêtes par minute et par IP. Recherche mesurée en local : p95 ≈ 20 ms.

Variables d'environnement :

| Variable | Défaut | Rôle |
|---|---|---|
| `DATABASE_URL` | base Supabase locale | Connexion PostgreSQL |
| `NUTRIFAST_HIDDEN_LEGAL_STATUSES` | vide | Statuts légaux masqués, séparés par des virgules |
| `NUTRIFAST_CORS_ORIGINS` | `*` | Origines autorisées |
| `NUTRIFAST_RATE_LIMIT_PER_MINUTE` | `120` | `0` désactive la limite |
| `NUTRIFAST_CACHE_MAX_AGE_S` | `300` | Durée de cache HTTP |
| `NUTRIFAST_STALE_AFTER_DAYS` | `21` | Seuil « données possiblement obsolètes » |

> ⚠️ **Déploiement public : `NUTRIFAST_HIDDEN_LEGAL_STATUSES=go_reserve` est obligatoire** tant que Burger King, Quick, Domino's et Five Guys n'ont pas donné leur accord (voir la [matrice légale](docs/legal-matrix.md)). Derrière un reverse proxy, définissez `FORWARDED_ALLOW_IPS` pour que la limite par IP voie les vraies adresses clientes.

## Images produits

L'app affiche les photos hébergées par l'enseigne, par lien direct : rien n'est copié chez nous. La colonne `products.image_url` n'accepte que des URL `https`. Couverture actuelle : Burger King, Paul, La Mie Câline, Pomme de Pain, Prêt A Manger, Sushi Daily et Pokawa (toutes leurs fiches). McDonald's (site bloqué par DataDome), Quick, Five Guys, O'Tacos et Cojean (sources PDF) n'ont pas d'image ; une icône de catégorie s'affiche à la place. Les photos appartiennent aux enseignes. Depuis le 30/11/2026, le site public les affiche (choix du propriétaire du projet) ; `NUTRIFAST_SHOW_IMAGES=false` et un export sans `--with-images` les masquent à nouveau, par exemple sur demande d'une enseigne.

## Site en ligne

**https://hugobertagna.github.io/nutrifast/** : version statique, sans serveur, hébergée sur GitHub Pages (branche `gh-pages`).

- Les données sont exportées en JSON avec le site. La recherche, les filtres et les tris tournent dans le navigateur, avec les mêmes règles que l'API (`apps/mobile/src/api/static.ts`).
- Les photos des enseignes sont publiées par lien direct : l'export est fait avec `--with-images`.
- Mise à jour : relancer les scrapers, puis l'export et le build, puis pousser `dist/` sur la branche `gh-pages`.

```bash
uv run nutri scrape burger-king quick
uv run python -m nutrifast_api.export_static --out apps/mobile/public/data --with-images
cd apps/mobile && npm run build:pages   # dist/ servi sous /nutrifast, 404.html = fallback SPA
```

## Intégration continue

`.github/workflows/ci.yml`, sur chaque PR et sur `main` :

- **python** : ruff, mypy strict, pytest (dont la vérification que `openapi.json` est à jour) ;
- **database** : migrations + seed + test smoke sur un PostgreSQL 17, puis tests du loader et de l'API ;
- **mobile** : `tsc --noEmit` + ESLint + vérification que les types générés correspondent à `openapi.json`.

## Cadre légal

Le projet respecte le robots.txt et les CGU de chaque site, limite son débit, s'identifie et ne contourne aucune protection. Le statut par enseigne est tenu dans [docs/legal-matrix.md](docs/legal-matrix.md). Le détail est dans [PLAN.md §9](PLAN.md#9-cadre-légal-et-éthique).

## Feuille de route

| Phase | Contenu | Statut |
|---|---|---|
| 0 | Repo, CI, base de données | fait |
| 1 | Scrapers Burger King + Quick, pipeline, base remplie | fait |
| 2 | API | fait (déploiement en attente du choix d'hébergeur) |
| 3 | App MVP (web) | fait, en ligne sur GitHub Pages (statique, avec photos par lien direct) |
| 4 | Toutes les enseignes, cron hebdo, monitoring | — |
| 5 | Fonctionnalités V2 | — |
