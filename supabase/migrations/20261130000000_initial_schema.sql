-- NutriFast — initial schema (PLAN.md §5).
--
-- Portable on purpose: runs on Supabase (local `supabase db reset` and hosted) and on a plain
-- PostgreSQL 15+ (CI service container). Allowed values of every CHECK ... IN (...) constraint
-- mirror the enums of packages/core/src/nutrifast_core/models.py (kept in sync by a test).

-- ---------------------------------------------------------------------------
-- Extensions
-- ---------------------------------------------------------------------------
create schema if not exists extensions;
create extension if not exists pg_trgm with schema extensions;
create extension if not exists unaccent with schema extensions;

-- unaccent() is only STABLE; an IMMUTABLE wrapper is needed for generated columns and indexes.
create or replace function public.immutable_unaccent(value text)
returns text
language sql
immutable
parallel safe
strict
set search_path = ''
as $$
  select extensions.unaccent('extensions.unaccent'::regdictionary, value)
$$;

-- ---------------------------------------------------------------------------
-- brands
-- ---------------------------------------------------------------------------
create table public.brands (
  id               uuid primary key default gen_random_uuid(),
  slug             text not null unique,
  name             text not null,
  website          text not null,
  source_kind      text not null
    constraint brands_source_kind_check check (source_kind in ('html', 'json', 'pdf', 'playwright', 'manual')),
  legal_status     text not null
    constraint brands_legal_status_check check (legal_status in ('go', 'go_reserve', 'manual_only', 'no_go')),
  published_fields text[] not null default array['energy_kcal', 'protein_g', 'carbs_g', 'fat_g'],
  source_note      text,
  is_active        boolean not null default true,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint brands_slug_format check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  constraint brands_published_fields_valid check (
    published_fields <@ array['energy_kcal', 'energy_kj', 'protein_g', 'carbs_g', 'sugars_g',
                              'fat_g', 'sat_fat_g', 'fiber_g', 'salt_g']
    and cardinality(published_fields) > 0
  )
);

comment on table public.brands is 'Fast-food chains. One row per scraper module (upserted by the pipeline).';
comment on column public.brands.legal_status is 'Outcome of the legal review, see docs/legal-matrix.md.';
comment on column public.brands.published_fields is 'Nutrition columns this brand publishes; quality rules require exactly these.';

-- ---------------------------------------------------------------------------
-- scrape_runs
-- ---------------------------------------------------------------------------
create table public.scrape_runs (
  id                uuid primary key default gen_random_uuid(),
  brand_id          uuid not null references public.brands (id) on delete cascade,
  status            text not null default 'running'
    constraint scrape_runs_status_check check (status in ('running', 'success', 'partial', 'suspect', 'blocked', 'failed')),
  trigger           text not null
    constraint scrape_runs_trigger_check check (trigger in ('cron', 'manual', 'ci')),
  scraper_version   text not null,
  git_sha           text,
  started_at        timestamptz not null default now(),
  finished_at       timestamptz,
  n_documents       integer not null default 0 check (n_documents >= 0),
  n_parsed          integer not null default 0 check (n_parsed >= 0),
  n_valid           integer not null default 0 check (n_valid >= 0),
  n_new             integer not null default 0 check (n_new >= 0),
  n_changed         integer not null default 0 check (n_changed >= 0),
  n_disappeared     integer not null default 0 check (n_disappeared >= 0),
  raw_snapshot_path text,
  error             text,
  constraint scrape_runs_finished_after_start check (finished_at is null or finished_at >= started_at)
);

create index scrape_runs_brand_started_idx on public.scrape_runs (brand_id, started_at desc);

comment on table public.scrape_runs is 'One row per scraper execution, whatever its outcome (PLAN.md §8.2).';

-- ---------------------------------------------------------------------------
-- products
-- ---------------------------------------------------------------------------
create table public.products (
  id              uuid primary key default gen_random_uuid(),
  brand_id        uuid not null references public.brands (id) on delete cascade,
  external_id     text,
  slug            text not null,
  name            text not null,
  name_normalized text not null,
  category        text not null default 'autre'
    constraint products_category_check check (category in (
      'burger', 'sandwich_wrap', 'poulet', 'tacos', 'pizza', 'salade', 'accompagnement', 'sauce',
      'boisson_froide', 'boisson_chaude', 'dessert', 'glace', 'petit_dejeuner', 'enfant',
      'composant', 'autre')),
  kind            text not null default 'item'
    constraint products_kind_check check (kind in ('item', 'component', 'menu')),
  source_url      text not null,
  first_seen_at   timestamptz not null default now(),
  last_seen_at    timestamptz not null default now(),
  missed_runs     smallint not null default 0 check (missed_runs >= 0),
  is_available    boolean not null default true,
  search_vector   tsvector generated always as (
    to_tsvector('french'::regconfig, public.immutable_unaccent(name))
  ) stored,
  constraint products_brand_slug_key unique (brand_id, slug),
  constraint products_seen_order check (last_seen_at >= first_seen_at)
);

create unique index products_brand_external_id_key
  on public.products (brand_id, external_id) where external_id is not null;
create index products_search_vector_idx on public.products using gin (search_vector);
create index products_name_trgm_idx on public.products using gin (name_normalized extensions.gin_trgm_ops);
create index products_category_idx on public.products (category);

comment on column public.products.missed_runs is 'Consecutive successful runs where the product was absent; 2 => is_available = false.';

-- ---------------------------------------------------------------------------
-- product_variants
-- ---------------------------------------------------------------------------
create table public.product_variants (
  id         uuid primary key default gen_random_uuid(),
  product_id uuid not null references public.products (id) on delete cascade,
  label      text not null,
  size_code  text not null default 'NA'
    constraint product_variants_size_code_check check (size_code in ('XS', 'S', 'M', 'L', 'XL', 'NA')),
  attributes jsonb not null default '{}'::jsonb check (jsonb_typeof(attributes) = 'object'),
  serving_g  numeric(7, 1) check (serving_g > 0),
  is_default boolean not null default false,
  constraint product_variants_product_label_key unique (product_id, label)
);

-- At most one default variant per product.
create unique index product_variants_one_default_idx
  on public.product_variants (product_id) where is_default;

comment on column public.product_variants.attributes is 'Brand-specific variant dimensions, e.g. {"pate": "fine"} or {"pieces": 9}.';

-- ---------------------------------------------------------------------------
-- nutrition_facts (history kept as SCD type 2)
-- ---------------------------------------------------------------------------
create table public.nutrition_facts (
  id            uuid primary key default gen_random_uuid(),
  variant_id    uuid not null references public.product_variants (id) on delete cascade,
  basis         text not null
    constraint nutrition_facts_basis_check check (basis in ('per_serving', 'per_100g')),
  energy_kcal   numeric(7, 1) check (energy_kcal >= 0),
  energy_kj     numeric(7, 1) check (energy_kj >= 0),
  protein_g     numeric(6, 2) check (protein_g >= 0),
  carbs_g       numeric(6, 2) check (carbs_g >= 0),
  sugars_g      numeric(6, 2) check (sugars_g >= 0),
  fat_g         numeric(6, 2) check (fat_g >= 0),
  sat_fat_g     numeric(6, 2) check (sat_fat_g >= 0),
  fiber_g       numeric(6, 2) check (fiber_g >= 0),
  salt_g        numeric(6, 2) check (salt_g >= 0),
  flags         jsonb not null default '{}'::jsonb check (jsonb_typeof(flags) = 'object'),
  source_url    text not null,
  source_hash   text,
  scrape_run_id uuid references public.scrape_runs (id) on delete set null,
  valid_from    timestamptz not null default now(),
  valid_to      timestamptz,
  constraint nutrition_facts_validity_order check (valid_to is null or valid_to > valid_from)
);

-- Exactly one current row per (variant, basis).
create unique index nutrition_facts_current_key
  on public.nutrition_facts (variant_id, basis) where valid_to is null;
create index nutrition_facts_variant_history_idx
  on public.nutrition_facts (variant_id, basis, valid_from desc);

comment on table public.nutrition_facts is
  'Nutrition values. A change closes the current row (valid_to) and inserts a new one; rows are never updated otherwise.';

-- ---------------------------------------------------------------------------
-- quality_issues
-- ---------------------------------------------------------------------------
create table public.quality_issues (
  id            uuid primary key default gen_random_uuid(),
  scrape_run_id uuid not null references public.scrape_runs (id) on delete cascade,
  variant_id    uuid references public.product_variants (id) on delete cascade,
  rule          text not null,
  severity      text not null
    constraint quality_issues_severity_check check (severity in ('info', 'warn', 'error')),
  details       jsonb not null default '{}'::jsonb,
  created_at    timestamptz not null default now()
);

create index quality_issues_run_idx on public.quality_issues (scrape_run_id);

-- ---------------------------------------------------------------------------
-- updated_at trigger for brands
-- ---------------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger brands_set_updated_at
  before update on public.brands
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- current_nutrition view (what the API serves)
-- ---------------------------------------------------------------------------
create view public.current_nutrition
with (security_invoker = true)
as
select
  b.slug          as brand_slug,
  b.name          as brand_name,
  p.id            as product_id,
  p.slug          as product_slug,
  p.name          as product_name,
  p.category,
  p.kind,
  p.is_available,
  v.id            as variant_id,
  v.label         as variant_label,
  v.size_code,
  v.attributes    as variant_attributes,
  v.serving_g,
  v.is_default,
  n.basis,
  n.energy_kcal,
  n.energy_kj,
  n.protein_g,
  n.carbs_g,
  n.sugars_g,
  n.fat_g,
  n.sat_fat_g,
  n.fiber_g,
  n.salt_g,
  n.flags,
  n.source_url,
  n.valid_from    as measured_at
from public.nutrition_facts n
join public.product_variants v on v.id = n.variant_id
join public.products p on p.id = v.product_id
join public.brands b on b.id = p.brand_id
where n.valid_to is null
  and b.is_active;

-- ---------------------------------------------------------------------------
-- Row Level Security
-- ---------------------------------------------------------------------------
-- Supabase exposes every public table through PostgREST. The app reads through FastAPI only,
-- so RLS is enabled with NO policy: anon/authenticated roles get nothing, the API's database
-- role (table owner / service role) bypasses RLS.
alter table public.brands           enable row level security;
alter table public.scrape_runs      enable row level security;
alter table public.products         enable row level security;
alter table public.product_variants enable row level security;
alter table public.nutrition_facts  enable row level security;
alter table public.quality_issues   enable row level security;
