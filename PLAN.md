# PLAN.md — App nutrition fast-food France

> Nom de travail : **NutriFast** (provisoire, voir [Questions ouvertes](#12-questions-ouvertes)).
> Statut : **plan à valider — aucun code écrit.**
> Date : 2026-11-30.

## 0. Résumé en 10 lignes

- Des **scrapers Python**, un module par enseigne, héritent tous d'un `BaseScraper` (`fetch → parse → normalize`). Ajouter une enseigne = écrire **un seul fichier** plus ses fixtures de test.
- Toutes les requêtes passent par un **client HTTP « poli » commun** : robots.txt vérifié, débit limité, user-agent identifiable, cache, aucune technique de contournement.
- Un **pipeline** commun garde la réponse brute, normalise les données, lance les contrôles qualité, puis charge en base. La base garde l'historique des valeurs (une nouvelle ligne à chaque changement).
- **PostgreSQL (Supabase)**, une **API FastAPI** en lecture seule, une **app Expo** (iOS, Android, web).
- **GitHub Actions** lance la collecte une fois par semaine. Si un run est suspect, rien n'est publié. Si un scraper casse, une issue GitHub s'ouvre et une alerte part.
- Chaque produit affiche sa **source, sa date de relevé** et l'avertissement « valeurs indicatives ».
- Une **matrice go/no-go légale par enseigne** (robots.txt, CGU) est remplie *avant* d'écrire le scraper concerné.

---

## 1. Architecture globale

```mermaid
flowchart LR
  subgraph SRC["Sources officielles"]
    H["Pages HTML"]
    P["PDF nutrition / allergènes"]
    J["API JSON internes publiques"]
    M["Saisie manuelle depuis PDF public (plan B)"]
  end

  subgraph COL["Collecte — GitHub Actions, cron hebdo, 1 job par enseigne"]
    HC["PoliteHttpClient<br/>robots.txt · rate limit · UA · cache · retries"]
    REG["Registre des scrapers"]
    BS["BaseScraper<br/>fetch → parse → normalize"]
    MODS["brands/mcdonalds.py<br/>brands/kfc.py<br/>brands/… (1 module / enseigne)"]
  end

  subgraph PIPE["Pipeline"]
    RAW[("Snapshots bruts<br/>Supabase Storage")]
    NORM["Normalisation commune<br/>unités · noms · catégories · dédoublonnage"]
    QA["Contrôles qualité<br/>règles produit + règles run"]
    LOAD["Loader<br/>upsert + historique"]
  end

  DB[("PostgreSQL — Supabase")]
  API["FastAPI (lecture seule)<br/>recherche · filtres · fiche"]
  SNAP["Snapshot JSON versionné<br/>(CDN, pour le hors ligne)"]
  APP["App Expo<br/>iOS · Android · Web"]
  MON["Alertes<br/>GitHub Issue + webhook Discord/Telegram"]

  H & P & J --> HC --> BS
  REG --> MODS --> BS
  M --> NORM
  BS -->|"réponses brutes"| RAW
  BS -->|"RawProduct[]"| NORM --> QA
  QA -->|"run OK"| LOAD --> DB
  QA -->|"run suspect / échec"| MON
  DB --> API --> APP
  DB -->|"export après chaque run OK"| SNAP --> APP
```

**Flux d'un run :**
1. Le cron démarre un job par enseigne (matrice). Une enseigne qui casse ne bloque pas les autres.
2. `fetch()` récupère les documents bruts via le client poli. Chaque document est archivé (hash + horodatage).
3. `parse()` transforme chaque document en `RawProduct`, un modèle spécifique à l'enseigne et peu typé.
4. `normalize()` produit des `NormalizedProduct` via les helpers communs (modèle Pydantic strict).
5. Les contrôles qualité attachent des drapeaux à chaque produit, puis décident si le run est publiable.
6. Le loader fait les upserts en une transaction. Il ferme les anciennes valeurs (`valid_to`) et insère les nouvelles.
7. Un snapshot JSON est exporté, puis le run est enregistré dans `scrape_runs`.

---

## 2. Stack technique justifiée

| Couche | Choix | Pourquoi | Alternative écartée |
|---|---|---|---|
| Langage collecte | **Python 3.12** | Meilleur écosystème pour le scraping et les PDF | — |
| Outillage Python | **uv** (workspace), **ruff**, **mypy --strict**, **pytest** | uv gère un monorepo Python en quelques secondes ; un typage strict demandé | Poetry (plus lent, workspaces moins bons) |
| HTTP | **httpx** (sync + async, HTTP/2) | Timeouts, retries via `tenacity`, transport mockable pour les tests | requests (pas d'async) |
| HTML | **selectolax** ou **BeautifulSoup + lxml** | BS4 par défaut (lisible) ; selectolax si la perf compte (peu probable : moins de 1000 pages par semaine) | — |
| Sites JS | **Playwright** (Chromium headless) | Utilisé **seulement** quand les données ne sont ni dans le HTML ni dans une API JSON visible. Sert aussi à *découvrir* les endpoints JSON | Selenium (plus lourd) |
| PDF | **pdfplumber** (+ `extract_tables` avec réglages par enseigne) | Bon sur les tableaux vectoriels. Pas d'OCR prévu ; si un PDF est scanné → plan B | camelot (dépend de Ghostscript) |
| Modèles | **Pydantic v2** | Un seul schéma `NormalizedProduct` partagé par scrapers, loader et API | dataclasses (pas de validation) |
| Base | **PostgreSQL via Supabase** | Postgres managé, Storage pour les snapshots, migrations via la CLI Supabase, `supabase start` en local (Docker) | SQLite (pas multi-clients) |
| Recherche | **Postgres `pg_trgm` + `unaccent` + full-text `french`** | Recherche floue sur environ 2000 produits : pas besoin d'Elasticsearch ni de Meilisearch | Meilisearch (un service de plus) |
| Accès DB | **SQLAlchemy 2 (Core) + psycopg 3**, migrations SQL dans `supabase/migrations` | Le SQL reste la source de vérité ; requêtes typées côté Python | ORM complet (inutile en lecture seule) |
| API | **FastAPI** | Typage Pydantic, OpenAPI auto → **client TypeScript généré** (`openapi-typescript`) pour l'app | Accès direct à PostgREST/Supabase depuis l'app (voir note) |
| App | **React Native + Expo** (Expo Router, TypeScript) | Une base de code pour iOS, Android et web | Flutter (autre langage) |
| État / données app | **TanStack Query** + **expo-sqlite** (hors ligne en V2) | Cache, retries, pagination ; SQLite pour le mode hors ligne | Redux (trop lourd ici) |
| UI | **Tamagui** ou **NativeWind** | Composants cross-platform corrects sur le web — à trancher en phase 3 | — |
| Planification | **GitHub Actions** cron hebdo, matrice par enseigne | Gratuit, logs conservés, Playwright installable | Cron sur VPS (moins traçable) |
| Monitoring | Table `scrape_runs` + issue GitHub auto + webhook | Pas de SaaS au départ ; Sentry pour l'API et l'app en phase 4 | — |

**Note — FastAPI ou Supabase en direct ?** Le jeu de données est petit (environ 2000 produits, moins de 2 Mo). Trois options :
- **A. FastAPI (recommandé, ton choix par défaut)** : la logique métier (recherche, « meilleur choix sous X kcal », agrégats de repas) reste côté serveur et testée en Python. L'app ne dépend pas du schéma SQL.
- B. L'app appelle PostgREST/Supabase directement avec des RPC SQL : moins de code, mais la logique métier part dans le SQL et la sécurité repose sur la RLS.
- C. Snapshot JSON statique seul : zéro serveur, mais filtres et recherche entièrement côté client.

On garde **A + le snapshot de C**, qui servira au mode hors ligne en V2.

---

## 3. Analyse par enseigne

> Vérifié le **2026-11-30** : sites ouverts avec un UA identifiable, robots.txt lu en premier, moins de 15 requêtes par site, aucune protection contournée.
> URLs marquées ✅ = ouvertes et contenu vu ; ⚠️ = vues dans le HTML/JS ou archive, pas ouvertes.
> Open Food Facts était en panne (503) pendant toute la vérification : la couverture n'a pas pu être chiffrée, mais elle paraît quasi nulle pour la restauration (quelques fiches isolées).

### 3.1 Synthèse

| Enseigne | Source réelle | Champs | Base | Produits | Anti-bot | Difficulté | Verdict MVP |
|---|---|---|---|---|---|---|---|
| **Burger King** | HTML Next.js SSR + **JSON-LD** `NutritionInformation` | kcal, L, AGS, P, G, sucres, sel (pas kJ ni fibres) | portion + 100 g | ~134 produits + 62 menus | Akamai, pas de challenge | 🟢 facile | ✅ scraper auto |
| **Quick** | **PDF** texte (URL lue dans `__NEXT_DATA__`) | complets (fibres en portion seulement) | portion + 100 g | ~128 lignes | CloudFront, RAS | 🟢 facile | ✅ scraper auto |
| **Domino's** | HTML SSR (ASP.NET), JSON dans `onclick="changeSize(...)"` | complets | **100 g seulement**, pas de poids | ~85 produits / ~350 variantes | Akamai, pas de challenge sur www | 🟢 facile | ✅ scraper auto |
| **Five Guys** | **PDF** (URL datée sur la page nutrition) | complets | portion + 100 g | ~67 lignes (≈45 composants) | Cloudflare, RAS | 🟡 moyenne | ⏸️ après autorisation écrite |
| **O'Tacos** | **PDF** (URL versionnée, lien dans le menu) | complets | **100 g, par composant**, pas de grammages | ~119 lignes | Cloudflare, RAS | 🟡 moyenne | ✅ composants seulement |
| **Subway** | **PDF** affiche A2 | **kcal + Nutri-Score seulement** | portion (15 cm) | ~26 recettes | aucun | 🟢 tech. / 🔴 données | ⚠️ kcal seuls |
| **McDonald's** | site **bloqué** (403 DataDome, y compris robots.txt) ; brochure PDF officielle sur CDN | à confirmer dans la brochure | portion + 100 g (ancien PDF) | ~110 (non vérifié) | DataDome | 🔴 difficile | ✋ manuel depuis PDF |
| **KFC** | SPA Angular → API `api.kfc.fr/content/nutrition` ; **aucune réponse** (Akamai) | non vus | ? | ~100 (estimation) | Akamai, timeouts | 🔴 difficile | ✋ manuel / partenariat |

### 3.2 Détail par enseigne

#### Burger King — burgerking.fr
- **Sources** : fiches `https://www.burgerking.fr/produit/<slug>` ✅ (ex. `/produit/hamburger`), menus `/menu/<slug>` ✅, inventaire `https://www.burgerking.fr/sitemap.xml` ✅. Le PDF sur Azure Blob ne contient que les allergènes.
- **Format** : Next.js App Router pré-rendu. Le JSON-LD donne les valeurs **par portion**, avec le **sodium**. Le tableau HTML donne la portion **et les 100 g**, avec le **sel**. Les deux sont cohérents : sel = sodium × 2,5. Pages lourdes (~1,9 Mo).
- **Variantes** : chaque taille est une URL distincte (`moyen-frites`, `grd-frites`) → regroupement par regex (§6.2). Les menus affichent un total de la composition par défaut : on les ignore au MVP.
- **robots.txt** : un seul Disallow (`/page/confirmation-reclamation`). `/produit/` et `/menu/` sont autorisés.
- **CGV** (`/page/cgv` ✅) : *« Toute reproduction, représentation, diffusion, utilisation […] de tout ou partie du Site […] est strictement interdite »*.
- **Stratégie** : sitemap → filtrer `/produit/` → httpx (1 req / 3 s, soit ~7 min par run) → JSON-LD via `extruct` + tableau HTML pour les 100 g. kJ dérivés. Plan B si Akamai finit par bloquer : statut `blocked`, puis saisie manuelle.

#### Quick — quick.fr (Quick France, éditeur QUICK GESTION)
- **Sources** : PDF « Déclaration nutritionnelle », valable dès le 10/11/2026 ✅ (`assets.quick.fr/Decl_Nut_QUICK_TF_11_2026_…pdf`, 3 pages). Page `https://www.quick.fr/produits` ✅. API JSON ⚠️ `/api/category/v2/{slug}/products` et `/api/product/v2/{id}`, autorisée par robots.txt (`Allow: /api/*`) mais pas encore testée.
- **Format** : PDF texte propre, colonnes fixes. Son URL change à chaque version, mais elle est publiée dans le champ `nutritional_values` du `__NEXT_DATA__` de `/produits`.
- **Variantes** : frites petite/moyenne/grande, softs 200/350/500 ml, sauces. Les menus ne sont pas agrégés.
- **robots.txt** : `Disallow: /api`, `Allow: /api/*`, `/download/*`, `/order`, `/admin`. Le sitemap déclaré renvoie 500.
- **Mentions légales / CGU** (`/mentions-legales` ✅) : *« toute utilisation effectuée à des fins commerciales ou à toute autre fin de tout ou partie du Site […] est strictement interdite »*.
- **Stratégie** : 2 requêtes par run (page → PDF), pdfplumber avec des colonnes calées sur l'en-tête. On compare le hash du PDF : s'il n'a pas changé, rien à faire. En phase 4, évaluer l'API JSON (données par produit, plus robuste qu'un PDF).

#### Domino's — dominos.fr
- **Sources** : fiches `https://www.dominos.fr/la-carte-pizza/<slug>` ✅ (ex. `4-fromages-p4fr`), sitemap `https://www.dominos.fr/sitemap.aspx` ✅ (1 216 URL). Le PDF Nutri-Score ne contient que des lettres et n'est plus à jour.
- **Format** : chaque variante est sérialisée dans `changeSize('Medium : 28cm Classique','265 kcal','1110 kj',{"Fat":…,"Salt":…},'100g', …)` → regex + `json.loads`.
- **Variantes** : **taille × pâte** (ex. 4 Fromages : 10 variantes de Medium 28 cm à XL 40 cm) → `size_code` + `attributes.pate`.
- **Base** : **100 g uniquement, sans poids** : impossible de calculer une part ou une pizza. L'app affichera clairement « pour 100 g » pour Domino's.
- **robots.txt** : `Disallow:` vide, tout est autorisé. Le site de commande `commande.dominos.fr` (403 Akamai) est **hors périmètre**.
- **CGV** (`/dominos-pizza/conditions-generales-de-vente/` ✅) : *« Il est formellement interdit de collecter, utiliser, copier… reproduire… les éléments figurant sur le Site, notamment à des fins commerciales. »*
- **Stratégie** : sitemap → `/la-carte-*` → httpx → regex. Environ 85 requêtes par run (~5 min).

#### Five Guys — fiveguys.fr
- **Sources** : page `https://www.fiveguys.fr/informations-nutritionnelles-et-allergies/` ✅ → PDF « Guide nutritionnel — France métropolitaine » ✅ (`/wp-content/uploads/sites/32/2026/09/FGFR_FOH_allergen_ingredient_nutrition_…pdf`, 6 pages, 10,7 Mo).
- **Format** : PDF texte. Les pages 5–6 sont des tableaux ; le bloc burgers est en colonnes et mélange « , » et « . » comme séparateur décimal → extraction **par coordonnées**.
- **Granularité** : **par composant** (pains, steak, bacon, chaque topping) **et** par produit de base (Hamburger, Little, avec cheese/bacon), frites en 5 tailles, ingrédients de shakes. C'est le modèle idéal pour le composeur V2.
- **robots.txt** : tout est autorisé, mais **`Crawl-delay: 10`** (notre client poli doit appliquer le max(min_delay, crawl-delay)).
- **CGU** (`/legal/` §3.5 ✅) : *« aucune partie de ce Site ne peut être reproduite ou stockée sur un autre site web […] sans notre autorisation écrite préalable »*.
- **Stratégie** : 2 requêtes par run (page → PDF daté). Le scraper est techniquement simple, mais **la publication attend une autorisation écrite**.

#### O'Tacos — o-tacos.com (⚠️ `otacos.com` est un domaine parqué)
- **Sources** : PDF « Valeurs nutritionnelles » v12 du 03/06/2026 ✅, hébergé sur Cloudflare R2, lien dans le menu de `https://o-tacos.com/fr`. Les pages produit n'ont aucune valeur (`"nutritional-values": []`).
- **Format** : PDF texte, mais les cellules sur plusieurs lignes décalent libellés et valeurs (ex. « SALADE 400 kcal ») → extraction par coordonnées obligatoire, validation manuelle à chaque nouvelle version. Une incohérence est probablement dans la source elle-même (« Vanilla Pecan 1195 kJ / 913 kcal ») ; le contrôle kJ/kcal la signalera.
- **Granularité** : **composants pour 100 g** (tortillas, viandes, sauces, frites, fromages, desserts, boissons). **Aucun grammage par taille M/L/XL** : impossible de calculer un tacos composé.
- **robots.txt** (géré par Cloudflare) : `Allow: /`, `Content-Signal: search=yes, ai-train=no, use=reference`, robots d'IA bloqués (GPTBot, ClaudeBot…). Notre bot n'est pas un robot d'entraînement d'IA, et un usage « référence » (citer la source) est cohérent avec le signal. L'UA du bot ne doit pas usurper un robot listé.
- **Mentions légales** ✅ : aucune clause d'extraction, pas de page CGU trouvée.
- **Stratégie** : page d'accueil → lien PDF → hash → pdfplumber par coordonnées + revue humaine. Au MVP, on affiche les composants « pour 100 g » (catégorie `composant`), sans tacos fini. Demander les grammages à l'enseigne.

#### Subway — subwayfrance.fr (le site FR n'est pas sur subway.com)
- **Sources** : PDF « Nutri-Score / allergènes », affiche A2, novembre 2026 ✅ (`sasubwaystrapiprod.blob.core.windows.net/…/A2_NUTRISCORE_ALLERGENNES_NOVEMBRE_2026_…pdf`). Son lien est dans le footer. L'ancien lien depuis `/notre-demarche-qualite-et-nutrition` renvoie 404.
- **Piège** : le `__NEXT_DATA__` de `/menu` contient un champ `nutrients` rempli pour 5 produits sur 92 seulement, avec des **valeurs fausses** (250 kcal au lieu de 350 dans le PDF) → **ne jamais l'utiliser**.
- **Champs** : **kcal + Nutri-Score par recette (15 cm)**. Le 30 cm est indiqué par la mention « doubler les kcal ». Ni protéines, ni glucides, ni lipides, ni sel. Les données UK/US ne valent pas pour la France.
- **robots.txt** : `Allow: /`, `Disallow: /*?*=`. **CGU** : aucune trouvée.
- **Stratégie** : `__NEXT_DATA__` (lien du PDF uniquement) → pdfplumber. Les produits sont publiés avec `completeness = kcal_only` et l'avertissement « valeurs partielles publiées par l'enseigne ». Pas de composeur.

#### McDonald's — mcdonalds.fr
- **Site** : **403 DataDome sur toutes les URL, robots.txt compris.** Sans robots.txt lisible ni accès normal, **aucun scraping du site**.
- **Source alternative** : brochure nutritionnelle 2025 officielle sur le CDN Contentstack de McDonald's France ✅ (`eu-assets.contentstack.com/…/Web_Accessible_Brochure_Nut_McDo_2025_Digitale_complete.pdf`, **38 Mo**, mise en page Illustrator avec une partie du texte encodée en glyphes → extraction difficile).
- **Stratégie** : **plan B manuel assisté**. Un humain télécharge la brochure (une fois, à chaque nouvelle édition), un script local tente l'extraction et l'humain valide → `source_kind = manual`. Le téléchargement des 38 Mo se fera avec ton accord, en phase 4. En parallèle, demande de données à McDonald's France.

#### KFC — kfc.fr
- **Site** : SPA Angular. D'après le bundle JS archivé (Wayback, 25/10/2026) ⚠️, les valeurs viennent de `https://api.kfc.fr/content/nutrition`. **www, static et api ne répondent pas** à un client automatisé (Akamai, timeouts) → refus, pas d'insistance.
- **robots.txt** (archive de mai 2026) : aucun Disallow. **CGU** : routes connues, contenu non lu.
- **Stratégie** : **hors scraping automatique**. Saisie manuelle des ~30 produits phares depuis le site ou l'appli dans un vrai navigateur, avec la date de relevé, **et** demande officielle de données à KFC France. Ne pas utiliser d'agrégateur tiers (nutriscan mélange FR/US).

### 3.3 Conséquences sur le plan

1. **Phase 1 = Burger King (HTML/JSON-LD) + Quick (PDF)** : deux types de source différents, des données complètes par produit fini (le modèle du MVP), et peu de requêtes. Five Guys est techniquement aussi simple, mais ses CGU exigent une autorisation écrite et ses données par composant servent surtout la V2.
2. **Complétude variable** : le schéma accepte des champs nuls, et chaque enseigne déclare ses champs publiés (`published_fields`). Les contrôles « champs requis » s'appliquent à ces champs-là, pas à une liste fixe (Subway = kcal seuls).
3. **Base 100 g sans poids** (Domino's, O'Tacos) : l'app doit afficher clairement la base. Les filtres « kcal max » n'ont de sens que sur une même base, donc on filtre par base ou on exclut ces produits du filtre « par portion ».
4. **Composants** (Five Guys, O'Tacos) : `kind = component` est confirmé. Le composeur V2 n'est possible que pour Five Guys (grammages connus).
5. **2 enseignes sur 8 en saisie manuelle** (McDo, KFC) : l'outil `nutri import-manual <slug> fichier.csv` (CSV validé par les mêmes règles qualité) entre dans la phase 4.
6. **4 enseignes ont des CGU restrictives** (BK, Quick, Domino's, Five Guys) : les demandes d'autorisation partent **avant la publication publique** de l'app (fin de phase 3), pas après.

---

## 4. Pattern des scrapers

### 4.1 Contrat

Ceci est une **spécification d'interface, pas du code.**

| Élément | Rôle |
|---|---|
| `BaseScraper` (classe abstraite) | Méthode template `run()` qui orchestre `fetch → archive → parse → normalize` et produit un `ScrapeResult` |
| Attributs de classe obligatoires | `slug`, `display_name`, `website`, `country="FR"`, `source_kind` (html / pdf / json / playwright / manual), `scraper_version`, `allowed_hosts`, `min_delay_s` |
| `fetch(client) -> list[RawDocument]` | Récupère les documents bruts : URL, octets, content-type, statut, horodatage, hash. **Seul endroit qui touche le réseau.** |
| `parse(docs) -> list[RawProduct]` | Fonction **pure** (sans réseau) : documents → structures propres à l'enseigne. C'est elle qu'on teste sur les fixtures. |
| `normalize(raw) -> list[NormalizedProduct]` | Fonction pure : mappe vers le schéma commun via les helpers partagés (`units`, `names`, `categories`, `variants`). |
| `category_map: dict[str, Category]` | Correspondance catégories de l'enseigne → nos catégories |
| Fichier `overrides/<slug>.yaml` (optionnel) | Corrections manuelles : renommage, catégorie forcée, produit à exclure |

### 4.2 Composants partagés

- **`PoliteHttpClient`** : il lit et met en cache `robots.txt` (via `urllib.robotparser`) et refuse toute URL interdite ou hors `allowed_hosts`. Il impose un délai minimum par domaine (3 s par défaut, ou le `Crawl-delay` du robots.txt s'il est plus long, par exemple 10 s chez Five Guys) avec **concurrence = 1**, et envoie un UA identifiable (voir §9). Il gère les retries avec backoff exponentiel sur 429/5xx, respecte `Retry-After`, et utilise un cache conditionnel (`ETag` / `If-Modified-Since`). **Il ne fait aucune rotation d'IP ou d'UA.** Sur un challenge anti-bot (403 Cloudflare, page DataDome…), il lève `BlockedError` : le run passe en statut `blocked`, sans nouvel essai.
- **Registre** : un décorateur `@register` plus l'auto-découverte du package `brands/`. Le pipeline crée ou met à jour la ligne `brands` à partir des attributs de classe. **Aucune autre modification n'est nécessaire pour ajouter une enseigne.**
- **`PlaywrightFetcher`** : même politique que le client HTTP (délais, robots.txt, UA). Il bloque images, polices et trackers, et intercepte les réponses XHR JSON plutôt que de lire le DOM quand c'est possible.
- **`PdfTableExtractor`** : enveloppe pdfplumber avec des réglages de table par enseigne et une détection de l'en-tête de colonnes par mots-clés (`kcal`, `protéines`, `glucides`…), pour résister aux changements de mise en page.

### 4.3 CLI

- `nutri scrape <slug> [--dry-run] [--no-load]` : lance un run.
- `nutri scrape --all` : lance toutes les enseignes actives.
- `nutri record <slug>` : enregistre les documents bruts courants comme **nouvelles fixtures**.
- `nutri reparse <slug> --run <id>` : relance `parse` + `normalize` sur un snapshot archivé, sans réseau.
- `nutri check-legal <slug>` : affiche robots.txt pour les URLs du module et le statut CGU enregistré.

### 4.4 Ajouter une enseigne (definition of done)

1. Remplir la ligne go/no-go légale (§9.6).
2. Créer `brands/<slug>.py` (une classe).
3. Lancer `nutri record <slug>` pour créer les fixtures.
4. Écrire `tests/brands/test_<slug>.py` (snapshot du parse + invariants).
5. Ajouter `<slug>` à la matrice du workflow cron, sauf si celle-ci est générée automatiquement depuis le registre (cible : automatique).

---

## 5. Modèle de données

```mermaid
erDiagram
  brands ||--o{ products : a
  brands ||--o{ scrape_runs : a
  products ||--o{ product_variants : a
  product_variants ||--o{ nutrition_facts : "a (historisé)"
  scrape_runs ||--o{ nutrition_facts : produit
  scrape_runs ||--o{ quality_issues : signale

  brands {
    uuid id PK
    text slug UK
    text name
    text website
    text source_kind
    text legal_status "go | go_reserve | manual_only | no_go"
    text[] published_fields "champs publiés par l'enseigne"
    text source_note
    bool is_active
  }
  products {
    uuid id PK
    uuid brand_id FK
    text external_id "id enseigne si dispo"
    text slug "unique par enseigne"
    text name "nom officiel affiché"
    text name_normalized "minuscules, sans accents ni ®"
    text category "enum"
    text kind "item | component | menu"
    text source_url
    timestamptz first_seen_at
    timestamptz last_seen_at
    bool is_available
    tsvector search_vector
  }
  product_variants {
    uuid id PK
    uuid product_id FK
    text label "Moyenne, 30 cm, x9…"
    text size_code "XS S M L XL NA"
    jsonb attributes "pâte, nb pièces…"
    numeric serving_g
    bool is_default
  }
  nutrition_facts {
    uuid id PK
    uuid variant_id FK
    text basis "per_serving | per_100g"
    numeric energy_kcal
    numeric energy_kj
    numeric protein_g
    numeric carbs_g
    numeric sugars_g
    numeric fat_g
    numeric sat_fat_g
    numeric fiber_g
    numeric salt_g
    jsonb flags "derived, lt_bound, atwater_warn…"
    text source_url
    text source_hash
    uuid scrape_run_id FK
    timestamptz valid_from
    timestamptz valid_to "NULL = valeur courante"
  }
  scrape_runs {
    uuid id PK
    uuid brand_id FK
    text status "running success partial suspect blocked failed"
    text trigger "cron | manual | ci"
    text scraper_version
    text git_sha
    timestamptz started_at
    timestamptz finished_at
    int n_documents
    int n_parsed
    int n_valid
    int n_new
    int n_changed
    int n_disappeared
    text raw_snapshot_path
    text error
  }
  quality_issues {
    uuid id PK
    uuid scrape_run_id FK
    uuid variant_id FK
    text rule
    text severity "info warn error"
    jsonb details
  }
```

**Historique (SCD type 2)**
- Clé fonctionnelle : `(variant_id, basis)`. Un index unique partiel `WHERE valid_to IS NULL` garantit **une seule valeur courante**.
- Au chargement, on compare les valeurs normalisées (arrondies à la précision de la source) avec la ligne courante :
  - si elles sont identiques, rien ne change (on met juste à jour `products.last_seen_at`) ;
  - si elles diffèrent, l'ancienne ligne reçoit `valid_to = now()` et une nouvelle ligne est insérée.
- Un produit absent d'un run réussi passe `is_available = false` au bout de **2 runs consécutifs** (pour éviter le bruit d'un site momentanément incomplet). Il n'est jamais supprimé.
- Une vue `current_nutrition` (jointure produit + variante + valeurs courantes) sert l'API.
- Les « menus » (`kind = menu`) sont exclus du MVP ; en V2 ils seront calculés à partir de leurs composants.

---

## 6. Normalisation

### 6.1 Unités et nombres
- **Format FR** : `"12,5"` → 12.5 ; `"< 0,5"` → 0.5 avec le drapeau `lt_bound`. `"traces"`, `"tr"` → 0 avec `trace` ; `"-"` ou vide → `NULL`.
- **Énergie** : on garde kcal **et** kJ. S'il n'y en a qu'un, l'autre est dérivé (1 kcal = 4,184 kJ) avec le drapeau `derived`. Si les deux sont présents, on contrôle le ratio à ±3 %.
- **Sel / sodium** : sel = sodium × 2,5 (règlement INCO), avec le drapeau `derived`. Les mg sont convertis en g.
- **Base** :
  - on stocke `per_serving` et/ou `per_100g`, selon ce que publie la source ;
  - si une seule base est publiée **et** que le poids de la portion est connu, on calcule l'autre avec le drapeau `derived` ;
  - l'app affiche par défaut **la portion** (c'est ce qu'on mange) et propose une bascule vers les 100 g.
- **Arrondis** : on stocke la valeur source ; l'arrondi à l'affichage suit la grille du guide DGCCRF/UE (kcal entier ; g à 0,1 sous 10 g, entier au-dessus).

### 6.2 Noms
- Suppression de `®`, `™`, `©`, normalisation Unicode NFC, espaces compactés, guillemets uniformisés.
- `name` = libellé officiel nettoyé (affiché) ; `name_normalized` = minuscules, sans accents, sans ponctuation (matching et recherche) ; `slug` dérivé de ce dernier.
- **Extraction des variantes** par expressions régulières communes : `Petite|Moyenne|Grande`, `S|M|L|XL`, `\d+ (pièces|pcs)`, `x\d+`, `15|30 cm`, `\d+ ?cl`. Le nom de base est alors identique entre variantes, ce qui les regroupe sous un même `product`.

### 6.3 Catégories (enum fermé)
`burger`, `sandwich_wrap`, `poulet`, `tacos`, `pizza`, `salade`, `accompagnement`, `sauce`, `boisson_froide`, `boisson_chaude`, `dessert`, `glace`, `petit_dejeuner`, `enfant`, `composant`, `autre`.

On applique la première règle qui donne un résultat :
1. override YAML ;
2. `category_map` du module (catégorie de l'enseigne) ;
3. règles par mots-clés communes (`frites` → accompagnement, `sundae|mcflurry|glace` → glace…) ;
4. `autre`, avec un drapeau qui le signale dans le rapport qualité.

### 6.4 Dédoublonnage
- **Dans un même run** : clé = `external_id` s'il existe, sinon `(name_normalized de base, label de variante)`. En cas de doublon exact, on en garde un. Si les valeurs divergent, on garde la source prioritaire (API JSON > HTML > PDF, configurable par module) et on crée une `quality_issue`.
- **D'un run à l'autre** : on rattache à un produit existant par `external_id`, puis par `slug`. Si un produit est renommé (même `external_id`, nouveau nom), on garde le même `product.id`.
- **Entre enseignes** : jamais de fusion (le Coca de McDo et celui de BK restent deux produits ; un lien « produit générique » pourra venir plus tard).

---

## 7. Fonctionnalités de l'app

### MVP (phase 3)
- **Recherche** plein texte floue, tolérante aux accents et aux fautes (« big mak », « tacos poulet »), avec suggestions dès 2 caractères.
- **Navigation par enseigne** : liste des enseignes, puis leurs catégories, puis les produits.
- **Fiche produit** : sélecteur de variante (S/M/L…), tableau nutritionnel (portion / 100 g), barres de macros, % des apports de référence (AR UE : 2000 kcal…). Elle affiche **source + date de relevé** et l'avertissement, plus un lien « signaler une erreur » (mailto ou formulaire).
- **Filtres** : enseigne(s), catégorie, kcal max, protéines min (préréglage « riche en protéines » = au moins 20 % de l'énergie apportée par les protéines, **ou** au moins 25 g par portion — à valider), sucres max, sel max.
- **Tri** : kcal ↑↓, protéines ↓, ratio protéines/kcal ↓, nom.
- Page « À propos / sources / mentions légales ».

### V2 (phase 5)
- **Composer un repas** : panier de produits (même plusieurs enseignes), total en direct, comparaison avec un objectif kcal.
- **Comparer deux produits** côte à côte, avec les écarts mis en évidence.
- **Favoris** stockés **en local** (pas de compte, donc aucune donnée personnelle et pas de RGPD à gérer côté serveur).
- **« Meilleur choix sous X kcal »** par enseigne : endpoint dédié qui classe par densité protéique sous la contrainte de kcal, éventuellement par catégorie.
- **Mode hors ligne** : téléchargement du snapshot JSON (moins de 2 Mo) dans expo-sqlite, synchronisé au lancement via un ETag.
- (Bonus) Historique d'un produit : « valeurs modifiées le … ».

---

## 8. Qualité des données

### 8.1 Règles par produit (drapeaux dans `flags` et dans `quality_issues`)

| Règle | Seuil | Sévérité |
|---|---|---|
| Champs requis = `published_fields` de l'enseigne (par défaut kcal, P, G, L ; kcal seuls pour Subway) | absent | error → produit non publié |
| Champs secondaires (sucres, AGS, sel) | absent | info |
| Bornes physiques | valeur < 0 ; P+G+L > 100 g pour 100 g ; kcal/100 g > 900 | error |
| Bornes de vraisemblance par portion | kcal > 2500 ; sel > 10 g | warn |
| Sucres ≤ glucides, AGS ≤ lipides | tolérance 0,5 g | error |
| **Cohérence Atwater** : kcal ≈ 4×P + 4×G + 9×L (+ 2×fibres si connues) | écart ≤ max(15 %, 15 kcal) OK ; ≤ 30 % warn ; > 30 % error | warn / error |
| Ratio kJ/kcal | 4,184 ± 3 % | warn |
| Variation par rapport à la valeur précédente | > 25 % sur kcal ou un macro | warn (revue manuelle) |
| Catégorie = `autre` | — | info |

### 8.2 Règles par run (disjoncteur)

| Condition | Statut | Effet |
|---|---|---|
| 0 produit parsé, ou exception | `failed` | rien n'est chargé, alerte |
| Challenge anti-bot / 403 | `blocked` | rien n'est chargé, alerte, **pas de nouvel essai automatique** |
| Nombre de produits < 70 % du dernier run réussi | `suspect` | rien n'est chargé, alerte |
| Plus de 20 % des produits avec des valeurs modifiées | `suspect` | rien n'est chargé, alerte (signe probable d'un décalage de colonnes) |
| Plus de 10 % des produits en `error` | `partial` | on charge les produits valides, alerte |
| Sinon | `success` | chargement + export du snapshot |

Un run `suspect` peut être **forcé manuellement** (`nutri publish --run <id>`) après revue humaine, par exemple quand l'enseigne a vraiment changé toute sa carte.

### 8.3 Détection de casse et alertes
- Chaque job de la matrice échoue explicitement (exit ≠ 0) si le statut est `failed`, `blocked` ou `suspect`.
- Un step `on: failure` crée une **issue GitHub** `scraper-broken:<slug>`, ou la commente si elle existe déjà. L'issue contient : statut, extrait d'erreur, comptages comparés, lien vers les logs et vers le snapshot brut.
- Un webhook (Discord ou Telegram, au choix) reçoit un **résumé hebdo** : enseignes OK/KO, produits nouveaux, modifiés ou disparus.
- Un **canari quotidien léger** (optionnel) : une seule requête par enseigne vers la page source pour vérifier qu'un sélecteur clé existe toujours. Il détecte la casse avant le run hebdo.

### 8.4 Fraîcheur visible
- Chaque fiche affiche « Valeurs relevées le JJ/MM/AAAA sur *source* ».
- Si le dernier run réussi de l'enseigne date de **plus de 21 jours**, un badge « données possiblement obsolètes » s'affiche sur l'enseigne et ses produits.

---

## 9. Cadre légal et éthique

> ⚠️ Cette section est une analyse de développeur, **pas un avis juridique**. Si l'app est monétisée ou si une enseigne conteste, il faudra la faire valider par un avocat en propriété intellectuelle.

### 9.1 Règles techniques non négociables
1. **robots.txt** lu et respecté à chaque run (pas une seule fois) ; un chemin interdit n'est jamais appelé, même via Playwright.
2. **CGU lues avant d'écrire le scraper.** Si elles interdisent explicitement l'extraction automatisée → **pas de scraping** : on passe au plan B (§9.5).
3. **Débit** : 1 requête toutes les 3 s minimum par domaine, concurrence 1, **un run par semaine**, cache conditionnel. Ordre de grandeur : quelques dizaines à quelques centaines de requêtes par enseigne et par semaine.
4. **User-agent identifiable**, par exemple `NutriFastBot/1.0 (+https://<domaine>/bot ; contact@<domaine>)`, avec une page publique qui explique le bot et comment demander l'arrêt.
5. **Aucun contournement** : pas de proxys résidentiels, pas de rotation d'IP ou d'UA, pas de résolution de CAPTCHA, pas de navigateur « stealth », pas de spoofing d'empreinte. Un blocage vaut **refus**.
6. On ne collecte **que les valeurs nutritionnelles et le nom du produit**. Ni photos produits (protégées par le droit d'auteur), ni logos (marques), ni textes marketing.
7. **Procédure de retrait** : sur demande d'une enseigne, on désactive son module (`is_active = false`) et on dépublie ses produits sous 48 h.

### 9.2 Droit sui generis des bases de données (UE / France)
- **Textes** : directive 96/9/CE, transposée aux art. **L341-1 à L343-7 du CPI**. Le producteur d'une base est protégé s'il prouve un **investissement substantiel** (financier, matériel ou humain) dans *l'obtention, la vérification ou la présentation* du contenu.
- **Ce qui est interdit** (L342-1 et L342-2) : extraire ou réutiliser une **partie substantielle** de la base (en quantité ou en qualité) ; extraire de façon **répétée et systématique** des parties non substantielles quand cela dépasse une utilisation normale.
- **Points qui jouent en notre faveur** :
  - *CJUE, British Horseracing Board, C-203/02 (2004)* : l'investissement pour **créer** les données (ici, les analyses en laboratoire de l'enseigne) ne compte pas, seul celui pour les **rassembler et les vérifier** compte. Une page nutrition générée à partir des fiches produits internes pourrait donc ne pas être protégée.
  - *CJUE, CV-Online Latvia, C-762/19 (2021)* : l'atteinte suppose un **risque pour l'amortissement de l'investissement** du producteur. Une app d'information nutritionnelle ne concurrence pas la vente de burgers.
  - Les **valeurs nutritionnelles sont des faits** : elles ne sont pas protégeables par le droit d'auteur.
- **Points qui jouent contre nous** :
  - Notre usage reprend **la quasi-totalité** de la base de chaque enseigne, de façon **répétée** (hebdomadaire). Le critère « substantiel » est donc probablement rempli *si* la base est protégée.
  - *CJUE, Ryanair c. PR Aviation, C-30/14 (2015)* : quand une base n'est protégée ni par le droit d'auteur ni par le droit sui generis, **les CGU (contrat) peuvent quand même interdire l'extraction**. Les CGU comptent donc dans tous les cas.
  - **Exception de fouille de textes et de données** (directive 2019/790 art. 4, CPI L122-5-3, et L342-3 pour les bases de données) : l'enseigne peut s'y opposer par un moyen lisible par machine (robots.txt, TDM-Rep). Et cette exception couvre l'*analyse*, pas forcément la **republication** des données. Elle ne suffit pas à elle seule.
- **Conclusion opérationnelle** : le risque est faible à modéré pour une app gratuite et informative qui cite ses sources, et il augmente avec la monétisation. Mesures : respecter robots.txt et CGU, citer la source, ne pas reproduire la présentation (on recompose nos propres fiches), retirer vite sur demande, et **demander un partenariat** dès qu'il y a de la traction.

### 9.3 Autres points juridiques
- **Marques** : utiliser le nom de l'enseigne pour désigner ses produits est un usage informatif admis, à condition de ne pas suggérer de partenariat. Pas de logos sans accord ; mention « NutriFast n'est affilié à aucune des enseignes citées ».
- **INCO (règlement UE 1169/2011)** : pour les denrées non préemballées (restauration), la déclaration nutritionnelle n'est **pas obligatoire**. Les enseignes la publient volontairement et peuvent la retirer → risque de source qui disparaît.
- **Allégations santé** (règlement CE 1924/2006) : ne pas écrire « sain » ou « bon pour la santé ». Les filtres restent factuels (« ≥ 25 g de protéines », pas « healthy »).
- **RGPD** : aucune donnée personnelle au MVP (pas de compte, favoris en local). Analytics éventuelles sans cookies ou avec consentement.
- **Stores** : Apple et Google demandent des sources citées et un avertissement pour les apps à vocation santé. Pas de conseil médical.

### 9.4 Affichage obligatoire dans l'app
- Sur **chaque fiche** : « Source : *URL de l'enseigne* — relevé le *date* ».
- Avertissement permanent (fiche + à propos) : **« Valeurs indicatives, issues des informations publiées par l'enseigne. Les recettes peuvent varier. Se référer à l'enseigne pour toute information officielle, notamment sur les allergènes. »**
- **Les allergènes ne sont pas affichés au MVP** : une erreur pourrait avoir des conséquences graves. Si on les ajoute un jour, ce sera seulement avec un renvoi direct vers le document officiel.

### 9.5 Plans B si une enseigne interdit le scraping (par ordre de préférence)
1. **Demande de partenariat ou d'autorisation** écrite (e-mail type fourni en phase 4) : accès à un flux officiel, ou simple accord écrit.
2. **Saisie manuelle assistée depuis le PDF public** : un humain télécharge le document officiel *comme n'importe quel client*, un script local extrait le tableau, et l'humain vérifie avant import (`source_kind = manual`). Volume faible (une saisie par changement de carte). La question du droit sui generis reste posée pour la réutilisation, mais pas celle des CGU sur l'accès automatisé.
3. **Open Food Facts** (licence **ODbL** : attribution + partage à l'identique de la base dérivée) : couverture probablement très faible pour la restauration, à vérifier par enseigne. Attention, l'ODbL nous imposerait de republier sous ODbL les données dérivées.
4. **Ne pas couvrir l'enseigne**, avec un message « données non disponibles ».

### 9.6 Matrice go/no-go (remplie à partir de la §3, mise à jour avant chaque scraper)

Statuts : **go** = scraping autorisé par robots.txt, aucune clause contraire trouvée · **go_reserve** = robots.txt OK mais clause CGU restrictive : collecte possible en dev, **publication publique conditionnée** à un avis juridique ou à une autorisation · **manual_only** = pas d'accès automatisé possible, saisie manuelle depuis un document public · **no_go** = enseigne non couverte.

| Enseigne | robots.txt | CGU / clause | Anti-bot | Statut | Action avant publication |
|---|---|---|---|---|---|
| Burger King | ✅ autorise `/produit/` | ⚠️ reproduction du site interdite | Akamai (pas de challenge) | **go_reserve** | Demande d'autorisation + avis juridique |
| Quick | ✅ autorise `/produits`, `/api/*` | ⚠️ utilisation « à toute autre fin » interdite | aucun | **go_reserve** | Demande d'autorisation + avis juridique |
| Domino's | ✅ tout autorisé | ⚠️ collecte et reproduction interdites, « notamment à des fins commerciales » | Akamai (www OK) | **go_reserve** | Demande d'autorisation + avis juridique |
| Five Guys | ✅ tout autorisé, `Crawl-delay: 10` | ⛔ reproduction sur un autre site **sans autorisation écrite** interdite | Cloudflare (RAS) | **go_reserve (fort)** | **Autorisation écrite obligatoire** |
| O'Tacos | ✅ `Allow: /`, `use=reference`, `ai-train=no` | aucune clause trouvée | Cloudflare (RAS) | **go** | Citer la source ; demander les grammages |
| Subway | ✅ `Allow: /` | aucune CGU trouvée | aucun | **go** | Citer la source |
| McDonald's | ❌ illisible (403 DataDome) | non lisibles | DataDome | **manual_only** | Saisie depuis la brochure officielle ; demande de données |
| KFC | ⚠️ archive seulement | non lues | Akamai (timeouts) | **manual_only** | Saisie manuelle ; demande de données |

Cette matrice est copiée dans `docs/legal-matrix.md` en phase 0, puis **revérifiée avant chaque scraper** et tous les 6 mois. Une clause CGU peut changer.

---

## 10. Roadmap en phases

Chaque phase se termine par une **démo + ta validation** avant de passer à la suivante.

### Phase 0 — Socle (≈ 1–2 j)
- Monorepo, workspace uv, ruff, mypy strict, pytest, pre-commit ; app Expo vide (`tsc`, eslint).
- CI GitHub Actions : lint + typecheck + tests Python et JS sur chaque PR.
- Projet Supabase ; migrations SQL du schéma §5 ; `supabase start` en local ; seed minimal.
- README : installation, commandes, architecture.
- ✅ **Critères** : CI verte ; `supabase db reset` crée le schéma ; une requête de test passe sur la DB locale et distante.

### Phase 1 — 2 scrapers + pipeline (≈ 4–6 j)
- `core` : `PoliteHttpClient`, `BaseScraper`, registre, helpers de normalisation, règles qualité, loader SCD2, archivage des snapshots, CLI `nutri`.
- **2 scrapers de types de source différents** : **Burger King** (HTML + JSON-LD) et **Quick** (PDF), pour valider l'abstraction (§3.3). Les données restent en base locale ou privée : rien n'est publié avant la levée des réserves de la matrice §9.6.
- Fixtures enregistrées et tests (§11.2).
- ✅ **Critères** :
  - `nutri scrape <a>` et `nutri scrape <b>` remplissent la DB ;
  - un second run sans changement ne crée **aucune** nouvelle ligne `nutrition_facts` ;
  - une fixture modifiée à la main crée bien une nouvelle version ;
  - le rapport qualité est lisible ;
  - couverture de parse et normalize ≥ 90 %.

### Phase 2 — API (≈ 2–3 j)
- Endpoints :
  - `GET /brands`
  - `GET /brands/{slug}/products`
  - `GET /products/{id}` (variantes + valeurs courantes + source + date)
  - `GET /search?q=&brand=&category=&max_kcal=&min_protein=&sort=&page=`
  - `GET /products/{id}/history`
  - `GET /meta/freshness`
- Pagination par curseur, `Cache-Control`/ETag, CORS, rate limit par IP, OpenAPI → génération du client TS.
- Déploiement (hébergeur à choisir, voir questions) + healthcheck.
- ✅ **Critères** : tests API contre Postgres de test ; `p95 < 200 ms` sur la recherche ; OpenAPI publiée.

### Phase 3 — App MVP (≈ 5–8 j)
- Expo Router, onglets Recherche / Enseignes / À propos ; fiche produit ; filtres et tri ; avertissements et sources.
- Build web déployé ; builds iOS et Android testables (Expo Go puis builds de dev EAS).
- ✅ **Critères** : parcours « chercher → filtrer → ouvrir une fiche » sur les 3 plateformes ; tests de composants ; accessibilité de base (tailles dynamiques, contrastes, labels).

### Phase 4 — Toutes les enseignes + cron + monitoring (≈ 5–8 j)
- Les 6 enseignes restantes (ou leur plan B selon la matrice §9.6).
- Workflow cron hebdo (matrice auto-générée depuis le registre), issues automatiques, webhook, canari optionnel.
- Badge de fraîcheur, page bot publique, e-mail type de demande de partenariat.
- ✅ **Critères** : trois runs hebdo consécutifs sans intervention ; une casse simulée (fixture cassée ou URL changée) déclenche bien issue + alerte, sans rien publier.

### Phase 5 — V2 (≈ 6–10 j)
- Composer un repas, comparateur, favoris locaux, « meilleur choix sous X kcal », mode hors ligne (snapshot + SQLite), historique produit.
- ✅ **Critères** : l'app fonctionne en mode avion après une première synchro ; tests e2e (Maestro) sur les parcours V2.

*Les durées sont des ordres de grandeur pour un développeur à temps plein assisté. La phase 4 dépend beaucoup des résultats de la §3.*

---

## 11. Structure du repo, tests, risques

### 11.1 Structure (monorepo)

```text
nutrifast/
├── README.md
├── PLAN.md
├── pyproject.toml                  # workspace uv (racine)
├── packages/
│   └── core/                       # lib Python partagée
│       └── src/nutrifast_core/
│           ├── models.py           # NormalizedProduct, enums (Pydantic)
│           ├── http.py             # PoliteHttpClient, PlaywrightFetcher
│           ├── pdf.py              # PdfTableExtractor
│           ├── normalize/          # units.py, names.py, categories.py, variants.py
│           ├── quality/            # product_rules.py, run_rules.py
│           └── db/                 # loader SCD2, requêtes
├── scrapers/
│   ├── src/nutrifast_scrapers/
│   │   ├── base.py                 # BaseScraper + registre
│   │   ├── pipeline.py             # run, archive, publish
│   │   ├── cli.py                  # commande `nutri`
│   │   ├── brands/                 # 1 module par enseigne
│   │   │   ├── mcdonalds.py
│   │   │   └── …
│   │   └── overrides/              # <slug>.yaml
│   └── tests/
│       ├── fixtures/<slug>/<date>/ # HTML / JSON / PDF enregistrés
│       ├── brands/test_<slug>.py
│       └── core/…
├── services/
│   └── api/                        # FastAPI
│       ├── src/nutrifast_api/
│       └── tests/
├── apps/
│   └── mobile/                     # Expo (iOS / Android / web)
│       ├── app/                    # Expo Router
│       ├── src/api/                # client généré depuis l'OpenAPI
│       └── __tests__/
├── supabase/
│   ├── migrations/                 # SQL versionné
│   └── seed.sql
├── docs/
│   ├── legal-matrix.md             # go/no-go par enseigne (§9.6), daté
│   ├── adding-a-brand.md
│   └── bot.md                      # texte de la page publique du bot
└── .github/workflows/
    ├── ci.yml                      # lint + tests sur PR
    ├── scrape-weekly.yml           # cron, matrice par enseigne
    └── canary.yml                  # optionnel
```

### 11.2 Stratégie de tests

| Niveau | Quoi | Outil | Réseau ? |
|---|---|---|---|
| Parsers | `parse(fixtures)` → **snapshot** du résultat + invariants (nb produits ≥ N, champs requis présents) | pytest + syrupy | ❌ hors ligne |
| Normalisation | Cas unitaires (`"< 0,5"`, kJ → kcal, sodium → sel, regex de variantes) + **tests de propriétés** (idempotence, arrondis) | pytest + hypothesis | ❌ |
| Qualité | Chaque règle produit et run testée avec des cas limites | pytest | ❌ |
| Client poli | robots.txt respecté, délai imposé, `BlockedError` sur un challenge simulé, pas de requête hors `allowed_hosts` | pytest + `respx` (mock httpx) | ❌ |
| Loader SCD2 | Run identique → 0 version ; valeur changée → 1 version ; produit disparu 2 fois → `is_available=false` | pytest + Postgres local (`supabase start`) ou testcontainers | ❌ (DB locale) |
| API | Contrats, filtres, tri, pagination, 404 | pytest + httpx `AsyncClient` | ❌ |
| App | Composants, hooks, formatage nutritionnel | Jest + React Native Testing Library | ❌ |
| E2E app (V2) | Parcours clés | Maestro | ❌ (API mockée) |
| **Live / canari** | Vrai `fetch` sur le site, une fois par semaine, **hors CI des PR** | `pytest -m live` dans `scrape-weekly.yml` | ✅ |

- **Fixtures** : une fixture est créée par `nutri record`, rangée par date, et **jamais modifiée à la main**. Pour un cas limite, on crée une fixture `synthetic_*.html`. On garde l'ancienne fixture quand le site change : les deux versions du parseur restent testées tant que c'est utile.
- **Le repo est public** : on ne redistribue pas les pages et PDF des enseignes.
  - Les fixtures brutes vont dans un dépôt **privé** `nutrifast-fixtures`, monté en sous-module. La CI y accède par un token en secret.
  - Le repo public contient seulement des fixtures **synthétiques réduites**, quelques lignes réécrites à la main avec la même structure, pour que les tests tournent chez n'importe quel contributeur.

### 11.3 Risques et parades

| # | Risque | Proba. | Impact | Parade |
|---|---|---|---|---|
| R1 | Refonte d'un site qui casse le parseur | Haute | Moyen | Disjoncteur (rien de faux publié), issue auto, fixtures pour corriger vite, snapshot brut pour `reparse` |
| R2 | Anti-bot (Akamai, Cloudflare…) qui bloque les IP de GitHub Actions | Moyenne | Haut | Statut `blocked` = refus → plan B (§9.5). **Pas** de proxy ni de contournement. Lancer depuis un VPS n'est acceptable que si le blocage n'est clairement pas dirigé contre nous — décision au cas par cas, avec toi |
| R3 | CGU interdisant l'extraction, ou mise en demeure | Moyenne | Haut | Matrice go/no-go avant de coder, procédure de retrait sous 48 h, partenariat |
| R4 | Valeurs fausses affichées (erreur de parse ou de source) | Moyenne | Haut | Règles Atwater et bornes, variation > 25 % → revue, bouton « signaler », avertissement, source + date |
| R5 | Produits à composer (O'Tacos, Five Guys) mal modélisés | Haute | Moyen | `kind = component` dès le schéma ; composeur V2 pour Five Guys seulement (grammages connus) ; O'Tacos : composants pour 100 g, aucun tacos fini inventé |
| R6 | Mise en page PDF qui change, ou PDF scanné | Moyenne | Moyen | Détection d'en-tête par mots-clés, contrôle du nombre de colonnes, plan B saisie manuelle |
| R7 | Données partielles ou inaccessibles (Subway = kcal seuls ; McDo et KFC bloqués) | **Avérée** | Moyen | `published_fields` par enseigne + avertissement « valeurs partielles » ; saisie manuelle (`nutri import-manual`) ; demande à l'enseigne ; aucune estimation inventée, aucun agrégateur tiers |
| R8 | Différences régionales ou produits éphémères | Moyenne | Faible | `last_seen_at`, `is_available`, règle des 2 runs ; on ne garde que les données France |
| R9 | Offre gratuite Supabase : projet mis en pause après 7 j d'inactivité, quotas | Moyenne | Moyen | Le cron hebdo écrit en base (activité) ; ping de l'API ; plan payant si traction |
| R10 | Rejet sur les stores (contenu santé, marques) | Faible | Moyen | Pas d'allégations, pas de logos, sources citées, mention de non-affiliation |
| R11 | Glissement de périmètre | Moyenne | Moyen | Phases strictes avec validation ; V2 non commencée avant la phase 4 terminée |

---

## 12. Questions ouvertes

Ces points sont à trancher avant ou pendant la phase 0 :

1. **Nom de l'app, domaine et e-mail de contact** : nécessaires pour le user-agent et la page publique du bot. Sans eux, le bot n'est pas « identifiable ».
2. **Modèle économique** : gratuit sans pub, avec pub, ou freemium ? Cela change l'analyse du risque juridique (§9.2) et l'intérêt d'un partenariat.
3. **Hébergement de l'API** : ton VPS existant, Fly.io, Render ou Railway ?
4. **Comptes** : as-tu déjà Supabase, Expo/EAS, Apple Developer (99 $/an) et Google Play (25 $) ? Le web seul suffit pour le MVP si tu veux reporter les stores.
5. ~~Repo GitHub public ou privé ?~~ → **Public** (hugobertagna/nutrifast). Les fixtures brutes iront dans un dépôt privé (§11.2).
8. **Demandes d'autorisation** (BK, Quick, Domino's, Five Guys, McDo, KFC) : depuis quelle adresse et sous quel nom ? Je peux rédiger l'e-mail type, mais c'est toi qui l'envoies.
6. **Langue** : app en français uniquement au MVP ?
7. **Seuil « riche en protéines »** : par portion (≥ 25 g), en % de l'énergie (≥ 20 %), ou les deux ?
