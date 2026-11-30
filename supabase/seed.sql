-- Local development seed: the 8 MVP brands with their legal status (docs/legal-matrix.md).
-- source_note is shown to users for brands without data: keep it in plain French.
-- In production the pipeline upserts brands from the scraper registry; this file only makes a
-- fresh local database usable before phase 1.

insert into public.brands (slug, name, website, source_kind, legal_status, published_fields, source_note)
values
  ('burger-king', 'Burger King', 'https://www.burgerking.fr', 'html', 'go_reserve',
   array['energy_kcal', 'protein_g', 'carbs_g', 'sugars_g', 'fat_g', 'sat_fat_g', 'salt_g'],
   'Fiches /produit/ : JSON-LD (portion) + tableau HTML (100 g). CGV : reproduction interdite.'),
  ('quick', 'Quick', 'https://www.quick.fr', 'pdf', 'go_reserve',
   array['energy_kcal', 'energy_kj', 'protein_g', 'carbs_g', 'sugars_g', 'fat_g', 'sat_fat_g', 'fiber_g', 'salt_g'],
   'PDF « Déclaration nutritionnelle » (URL dans __NEXT_DATA__ de /produits). CGU restrictives.'),
  ('dominos', 'Domino''s Pizza', 'https://www.dominos.fr', 'html', 'go_reserve',
   array['energy_kcal', 'energy_kj', 'protein_g', 'carbs_g', 'sugars_g', 'fat_g', 'sat_fat_g', 'fiber_g', 'salt_g'],
   'Valeurs pour 100 g par taille x pâte dans changeSize(...). CGV : collecte interdite.'),
  ('five-guys', 'Five Guys', 'https://www.fiveguys.fr', 'pdf', 'go_reserve',
   array['energy_kcal', 'energy_kj', 'protein_g', 'carbs_g', 'sugars_g', 'fat_g', 'sat_fat_g', 'fiber_g', 'salt_g'],
   'Bientôt : en attente de l''autorisation écrite de l''enseigne.'),
  ('otacos', 'O''Tacos', 'https://o-tacos.com', 'pdf', 'go',
   array['energy_kcal', 'energy_kj', 'protein_g', 'carbs_g', 'sugars_g', 'fat_g', 'sat_fat_g', 'fiber_g', 'salt_g'],
   'Bientôt : l''enseigne publie ses valeurs par ingrédient, sans le poids des portions.'),
  ('subway', 'Subway', 'https://subwayfrance.fr', 'pdf', 'go',
   array['energy_kcal'],
   'Bientôt : l''enseigne ne publie que les calories de ses recettes.'),
  ('mcdonalds', 'McDonald''s', 'https://www.mcdonalds.fr', 'manual', 'manual_only',
   array['energy_kcal', 'protein_g', 'carbs_g', 'fat_g'],
   'Site bloqué (DataDome). Saisie manuelle depuis la brochure nutritionnelle officielle.'),
  ('kfc', 'KFC', 'https://www.kfc.fr', 'manual', 'manual_only',
   array['energy_kcal', 'protein_g', 'carbs_g', 'fat_g'],
   'Valeurs nutritionnelles non publiées en ligne par l''enseigne (vérifié le 30/11/2026).')
on conflict (slug) do nothing;
