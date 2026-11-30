-- Schema smoke test. Runs inside a transaction that is rolled back.
-- Usage: psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f supabase/tests/smoke.sql
begin;

do $$
declare
  v_brand   uuid;
  v_product uuid;
  v_variant uuid;
  v_count   integer;
begin
  select id into v_brand from public.brands where slug = 'burger-king';
  if v_brand is null then
    raise exception 'seed missing: burger-king';
  end if;

  insert into public.products (brand_id, slug, name, name_normalized, category, source_url)
  values (v_brand, 'whopper', 'Whopper®', 'whopper', 'burger', 'https://www.burgerking.fr/produit/whopper')
  returning id into v_product;

  insert into public.product_variants (product_id, label, is_default)
  values (v_product, 'Standard', true)
  returning id into v_variant;

  insert into public.nutrition_facts (variant_id, basis, energy_kcal, protein_g, carbs_g, fat_g, source_url, valid_from)
  values (v_variant, 'per_serving', 650, 28, 50, 37, 'https://example.test', now() - interval '7 days');

  -- A second *current* row for the same (variant, basis) must be rejected.
  begin
    insert into public.nutrition_facts (variant_id, basis, energy_kcal, source_url)
    values (v_variant, 'per_serving', 660, 'https://example.test');
    raise exception 'expected unique violation on current nutrition row';
  exception when unique_violation then
    null;
  end;

  -- SCD2 change: close the current row, insert the new one.
  update public.nutrition_facts set valid_to = now()
  where variant_id = v_variant and basis = 'per_serving' and valid_to is null;
  insert into public.nutrition_facts (variant_id, basis, energy_kcal, protein_g, carbs_g, fat_g, source_url, valid_from)
  values (v_variant, 'per_serving', 660, 28, 51, 37, 'https://example.test', now() + interval '1 second');

  select count(*) into v_count from public.current_nutrition where variant_id = v_variant;
  if v_count <> 1 then
    raise exception 'current_nutrition should expose 1 row, got %', v_count;
  end if;

  select count(*) into v_count from public.nutrition_facts where variant_id = v_variant;
  if v_count <> 2 then
    raise exception 'history should keep 2 rows, got %', v_count;
  end if;

  -- Accent-insensitive full-text search.
  select count(*) into v_count from public.products
  where search_vector @@ plainto_tsquery('french', public.immutable_unaccent('whopper'));
  if v_count <> 1 then
    raise exception 'full-text search failed, got % rows', v_count;
  end if;

  -- Fuzzy (trigram) search tolerates typos.
  select count(*) into v_count from public.products
  where extensions.similarity(name_normalized, 'woper') > 0.2;
  if v_count <> 1 then
    raise exception 'trigram search failed, got % rows', v_count;
  end if;

  -- CHECK constraints reject unknown enum values.
  begin
    insert into public.products (brand_id, slug, name, name_normalized, category, source_url)
    values (v_brand, 'bad', 'Bad', 'bad', 'not-a-category', 'https://example.test');
    raise exception 'expected check violation on category';
  exception when check_violation then
    null;
  end;

  raise notice 'smoke test OK';
end;
$$;

rollback;
