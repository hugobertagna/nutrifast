/**
 * Server-less data source: the whole dataset is exported as JSON (`nutrifast_api.export_static`)
 * and searched in the browser with the same rules as the API (filters, sorts, pagination).
 * Enabled with EXPO_PUBLIC_DATA_SOURCE=static.
 */
import type { Brand, Category, Item, Page, Product, SortOrder } from './client';
import type { SearchFilters } from './hooks';

const BASE = (process.env.EXPO_BASE_URL ?? '').replace(/\/$/, '');
const MIN_KCAL_FOR_RATIO = 50;

type Dataset = { products: Product[]; brands: Brand[]; items: Item[] };
let dataset: Promise<Dataset> | null = null;

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${BASE}/data/${path}`);
  if (!response.ok) throw new Error(`Données indisponibles (${response.status}).`);
  return (await response.json()) as T;
}

export function normalize(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

function toItems(products: Product[]): Item[] {
  const items: Item[] = [];
  for (const p of products) {
    for (const v of p.variants) {
      for (const n of v.nutrition) {
        const kcal = n.energy_kcal ?? 0;
        items.push({
          product_id: p.id,
          product_slug: p.slug,
          product_name: p.name,
          variant_id: v.id,
          variant_label: v.label,
          size_code: v.size_code,
          is_default: v.is_default,
          category: p.category,
          brand: p.brand,
          serving_g: v.serving_g,
          image_url: p.image_url ?? null,
          nutrition: n,
          protein_pct:
            kcal >= MIN_KCAL_FOR_RATIO && n.protein_g != null ? Math.round((4000 * n.protein_g) / kcal) / 10 : null,
          source: p.source,
        });
      }
    }
  }
  return items;
}

export function loadDataset(): Promise<Dataset> {
  dataset ??= Promise.all([getJson<Product[]>('products.json'), getJson<Brand[]>('brands.json')]).then(
    ([products, brands]) => ({ products, brands, items: toItems(products) }),
  );
  return dataset;
}

/** Levenshtein distance capped at 2 (enough for typo tolerance on words). */
function closeEnough(a: string, b: string): boolean {
  if (Math.abs(a.length - b.length) > 1) return false;
  let previous = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const current = [i];
    for (let j = 1; j <= b.length; j++) {
      current[j] = Math.min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    previous = current;
  }
  return previous[b.length] <= 1;
}

/** 0 = no match; higher is more relevant. */
export function relevance(name: string, query: string): number {
  const n = normalize(name);
  const q = normalize(query);
  if (!q) return 1;
  if (n === q) return 4;
  if (n.startsWith(q)) return 3;
  if (n.includes(q)) return 2;
  const words = n.split(' ');
  const ok = q
    .split(' ')
    .every((token) => words.some((w) => w.startsWith(token) || (token.length >= 4 && closeEnough(w, token))));
  return ok ? 1 : 0;
}

const byName = (a: Item, b: Item) =>
  a.product_name.localeCompare(b.product_name, 'fr') || a.variant_label.localeCompare(b.variant_label, 'fr');
const desc = (key: (i: Item) => number | null | undefined) => (a: Item, b: Item) =>
  (key(b) ?? -Infinity) - (key(a) ?? -Infinity) || byName(a, b);
const asc = (key: (i: Item) => number | null | undefined) => (a: Item, b: Item) =>
  (key(a) ?? Infinity) - (key(b) ?? Infinity) || byName(a, b);

export function searchItems(items: Item[], filters: SearchFilters, offset: number, limit: number): Page {
  const scored: { item: Item; score: number }[] = [];
  for (const item of items) {
    const n = item.nutrition;
    if (n.basis !== 'per_serving') continue;
    if (filters.brand?.length && !filters.brand.includes(item.brand.slug)) continue;
    if (filters.category?.length && !filters.category.includes(item.category)) continue;
    if (filters.min_kcal != null && (n.energy_kcal == null || n.energy_kcal < filters.min_kcal)) continue;
    if (filters.max_kcal != null && (n.energy_kcal == null || n.energy_kcal > filters.max_kcal)) continue;
    if (filters.min_protein_g != null && (n.protein_g == null || n.protein_g < filters.min_protein_g)) continue;
    if (filters.min_protein_pct != null && (item.protein_pct == null || item.protein_pct < filters.min_protein_pct)) continue;
    const score = filters.q ? relevance(item.product_name, filters.q) : 1;
    if (score > 0) scored.push({ item, score });
  }
  let rows = scored;
  if (filters.default_only) {
    const best = new Map<string, { item: Item; score: number }>();
    for (const row of rows) {
      const current = best.get(row.item.product_id);
      if (!current || (row.item.is_default && !current.item.is_default)) best.set(row.item.product_id, row);
    }
    rows = [...best.values()];
  }
  const sort: SortOrder = filters.sort ?? 'relevance';
  const compare: Record<SortOrder, (a: { item: Item; score: number }, b: { item: Item; score: number }) => number> = {
    relevance: (a, b) => (filters.q ? b.score - a.score : 0) || byName(a.item, b.item),
    kcal_asc: (a, b) => asc((i) => i.nutrition.energy_kcal)(a.item, b.item),
    kcal_desc: (a, b) => desc((i) => i.nutrition.energy_kcal)(a.item, b.item),
    protein_desc: (a, b) => desc((i) => i.nutrition.protein_g)(a.item, b.item),
    protein_ratio_desc: (a, b) => desc((i) => i.protein_pct)(a.item, b.item),
    name_asc: (a, b) => byName(a.item, b.item),
  };
  rows.sort(compare[sort]);
  const page = rows.slice(offset, offset + limit).map((r) => r.item);
  const next = offset + limit;
  return { items: page, total: rows.length, next_cursor: next < rows.length ? String(next) : null };
}

export function categoryCounts(products: Product[], brand?: string): { category: Category; product_count: number }[] {
  const counts = new Map<Category, number>();
  for (const p of products) {
    if (brand && p.brand.slug !== brand) continue;
    counts.set(p.category, (counts.get(p.category) ?? 0) + 1);
  }
  return [...counts.entries()]
    .map(([category, product_count]) => ({ category, product_count }))
    .sort((a, b) => b.product_count - a.product_count || a.category.localeCompare(b.category));
}
