# Matrice légale par enseigne

> Dernière vérification : **2026-11-30**. Revérifier **avant d'écrire chaque scraper** et **tous les 6 mois**, car robots.txt et CGU changent.
> Analyse de développeur, pas un avis juridique. Contexte et sources : [PLAN.md §3 et §9](../PLAN.md#3-analyse-par-enseigne).

## Statuts

| Statut | Signification |
|---|---|
| `go` | robots.txt l'autorise, aucune clause contraire trouvée. |
| `go_reserve` | robots.txt l'autorise, mais une clause CGU est restrictive. La collecte est possible en développement. La **publication publique** attend un avis juridique ou une autorisation. |
| `manual_only` | Aucun accès automatisé possible. Saisie manuelle depuis un document public. |
| `no_go` | Enseigne non couverte. |

Ce statut est stocké dans `brands.legal_status`, voir `supabase/seed.sql`.

## Matrice

| Enseigne | robots.txt | CGU / clause | Anti-bot | Statut | Action avant publication |
|---|---|---|---|---|---|
| Burger King | ✅ autorise `/produit/` | ⚠️ reproduction du site interdite (`/page/cgv`) | Akamai, sans challenge | `go_reserve` | Demande d'autorisation + avis juridique |
| Quick | ✅ autorise `/produits` et `/api/*` | ⚠️ utilisation « à toute autre fin » interdite (`/mentions-legales`) | aucun | `go_reserve` | Demande d'autorisation + avis juridique |
| Domino's | ✅ tout autorisé | ⚠️ collecte et reproduction interdites, « notamment à des fins commerciales » (CGV) | Akamai : **403 sur notre robot depuis le 30/11/2026** | `go_reserve` (bloqué) | Aucune collecte tant que le site nous refuse ; demande d'autorisation |
| Five Guys | ✅ tout autorisé, `Crawl-delay: 10` | ⛔ reproduction sur un autre site interdite **sans autorisation écrite** (`/legal/` §3.5) | Cloudflare, rien de bloquant | `go_reserve` (fort) | **Autorisation écrite obligatoire** |
| O'Tacos | ✅ `Allow: /` ; `use=reference`, `ai-train=no` | aucune clause trouvée | Cloudflare, rien de bloquant | `go` | Citer la source ; demander les grammages |
| Subway | ✅ `Allow: /` | aucune CGU trouvée | aucun | `go` | Citer la source |
| McDonald's | ❌ illisible (403 DataDome) ; ✅ CDN `eu-assets.contentstack.com` autorisé | non lisibles | DataDome (site) | `manual_only` | Site jamais collecté ; brochure officielle téléchargée depuis le CDN (une fois par édition) ; demande de données |
| KFC | ⚠️ copie archivée seulement | non lues | Akamai, délais dépassés | `manual_only` | Valeurs **non publiées en ligne** (vérifié dans un navigateur le 30/11/2026) : demande de données |
| Cojean | ✅ PDF sur `minio.cojean.fr` (pas de robots.txt : aucune règle) | ⚠️ reproduction du contenu interdite (CGV) | aucun | `go_reserve` | Demande d'autorisation |
| Paul | ✅ seules les URL avec paramètres sont interdites | ⚠️ reproduction hors usage personnel interdite (CGU) | aucun | `go_reserve` | Demande d'autorisation |
| La Mie Câline | ✅ autorise `/produits/` | ⛔ reproduction interdite **sans accord écrit** | Cloudflare, rien de bloquant | `go_reserve` (fort) | **Autorisation écrite obligatoire** |
| Pomme de Pain | ✅ autorise `/produit/` | ⚠️ reproduction interdite (mentions légales) | aucun | `go_reserve` | Demande d'autorisation |
| Prêt A Manger | ✅ n'interdit que `/en-GB/pret-delivers` | aucune clause de reproduction trouvée | aucun | `go` | Citer la source |
| Sushi Daily | ✅ agents génériques autorisés (robots d'entraînement IA bloqués) | ⚠️ copie du site interdite (CGU art. 5.2) | aucun | `go_reserve` | Demande d'autorisation |
| Pokawa | ✅ autorise `/notre-carte/` | ⛔ reproduction interdite **sans accord écrit** | aucun | `go_reserve` (fort) | **Autorisation écrite obligatoire** |

### Enseignes connues sans données exploitables

Ces enseignes figurent dans la base (statut `manual_only`, aucun scraper) et sont listées dans l'app sous « Sans valeurs disponibles » :

| Raison | Enseignes |
|---|---|
| Valeurs non publiées en ligne (vérifié le 30/11/2026) | Brioche Dorée, Marie Blachère, Feuillette, Ange, Bagelstein, Big Fernand, B Chef, Black & White Burger, Jour, Columbus Café, French Coffee Shop, Sushi Shop, Côté Sushi, Pitaya, Speed Rabbit Pizza, Pizza Cosy, Basilic & Co, Chamas Tacos, Tacos Avenue, Fresh Burritos, Mezzo di Pasta, Popeyes, Chipotle, Krispy Kreme |
| CGU interdisant les robots | Starbucks |
| Données présentes mais chargées en JavaScript (navigateur automatisé requis, non fait) | Del Arte |
| Kcal seulement, ou données à confirmer pour la France | Pizza Hut, Boulangerie Louise, Exki, Class'Croûte, Subway |
| Fermées ou absentes de France (non ajoutées) | Taco Bell, Steak 'n Shake, Planet Sushi, Pizza Sprint, Nabab Kebab |

## Règles qui s'appliquent à toutes les enseignes

1. Un blocage (403, challenge, délai dépassé répété) est traité comme un **refus**. Le run passe en `blocked` et on ne retente pas.
2. On ne fait aucune rotation d'IP ou de user-agent, on n'utilise aucun proxy et on ne résout aucun CAPTCHA.
3. robots.txt est interprété selon la RFC 9309 : la règle la plus longue l'emporte, jokers `*` et `$`, et `Allow` gagne en cas d'égalité.
4. Les photos produits sont affichées par lien depuis le site de l'enseigne, jamais copiées. Depuis le 30/11/2026 elles sont aussi affichées sur le site public, à la demande du propriétaire du projet, sans accord des enseignes à ce jour. Elles se masquent avec `NUTRIFAST_SHOW_IMAGES=false` (API) ou un export sans `--with-images`, à faire sur toute demande d'une enseigne.
5. Une demande de retrait d'une enseigne est appliquée sous 48 h : `is_active = false` et ses produits sont dépubliés.

## Journal des vérifications

| Date | Enseigne | Changement constaté |
|---|---|---|
| 2026-11-30 | toutes | Photos produits publiées sur le site public (liens directs) ; Pokawa : photos lues dans la feuille de style de la page carte |
| 2026-11-30 | top 50 | Revue des enseignes françaises connues : 9 modules ajoutés, 30 enseignes sans données listées |
| 2026-11-30 | Domino's | Le sitemap répond 403 à NutriFastBot : run `blocked`, aucune nouvelle tentative |
| 2026-11-30 | KFC | Site consulté dans un navigateur : aucune valeur nutritionnelle affichée (fiches et page allergènes) |
| 2026-11-30 | McDonald's | Brochure 2025 téléchargée depuis le CDN (robots.txt du CDN : autorisé) |
| 2026-11-30 | toutes | Vérification initiale |
