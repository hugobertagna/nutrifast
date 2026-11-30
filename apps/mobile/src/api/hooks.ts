import { useInfiniteQuery, useQuery } from '@tanstack/react-query';

import { api, type Category, type Item, type Page, type SortOrder } from './client';
import { categoryCounts, loadDataset, searchItems } from './static';

export type SearchFilters = {
  q?: string;
  brand?: string[];
  category?: Category[];
  min_kcal?: number;
  max_kcal?: number;
  min_protein_g?: number;
  min_protein_pct?: number;
  sort?: SortOrder;
  default_only?: boolean;
};

/** Static mode: data exported as JSON with the site, searched in the browser (no API server). */
export const IS_STATIC = process.env.EXPO_PUBLIC_DATA_SOURCE === 'static';

const PAGE_SIZE = 30;

function unwrap<T>(result: { data?: T; error?: unknown }): T {
  if (result.error || result.data === undefined) {
    throw new Error("Le serveur NutriFast ne répond pas. Vérifiez que l'API est démarrée.");
  }
  return result.data;
}

export function useBrands() {
  return useQuery({
    queryKey: ['brands'],
    queryFn: async () => (IS_STATIC ? (await loadDataset()).brands : unwrap(await api.GET('/brands'))),
    staleTime: 5 * 60_000,
  });
}

export function useSearch(filters: SearchFilters) {
  return useInfiniteQuery({
    queryKey: ['search', filters],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }): Promise<Page> => {
      if (IS_STATIC) {
        return searchItems((await loadDataset()).items, filters, Number(pageParam ?? 0), PAGE_SIZE);
      }
      return unwrap<Page>(
        await api.GET('/search', {
          params: { query: { ...filters, q: filters.q || undefined, limit: PAGE_SIZE, cursor: pageParam } },
        }),
      );
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useBrandProducts(slug: string, category?: Category) {
  return useInfiniteQuery({
    queryKey: ['brand-products', slug, category],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }): Promise<Page> => {
      if (IS_STATIC) {
        const filters: SearchFilters = {
          brand: [slug],
          category: category ? [category] : undefined,
          default_only: true,
          sort: 'name_asc',
        };
        return searchItems((await loadDataset()).items, filters, Number(pageParam ?? 0), 50);
      }
      return unwrap<Page>(
        await api.GET('/brands/{slug}/products', {
          params: { path: { slug }, query: { category, limit: 50, cursor: pageParam } },
        }),
      );
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useCategories(brand?: string) {
  return useQuery({
    queryKey: ['categories', brand],
    queryFn: async () =>
      IS_STATIC
        ? categoryCounts((await loadDataset()).products, brand)
        : unwrap(await api.GET('/categories', { params: { query: { brand } } })),
    staleTime: 5 * 60_000,
  });
}

export function useProduct(id: string) {
  return useQuery({
    queryKey: ['product', id],
    queryFn: async () => {
      if (IS_STATIC) {
        const product = (await loadDataset()).products.find((p) => p.id === id);
        if (!product) throw new Error('Produit inconnu');
        return product;
      }
      return unwrap(await api.GET('/products/{product_id}', { params: { path: { product_id: id } } }));
    },
  });
}

/**
 * Every product of a brand, one row each (default variant), per portion when published and
 * per 100 g otherwise. Sorting, rankings and menus are computed from it in the app.
 */
export function useBrandItems(slug: string) {
  return useQuery({
    queryKey: ['brand-items', slug],
    queryFn: async (): Promise<Item[]> => {
      if (IS_STATIC) {
        const items = (await loadDataset()).items.filter((i) => i.brand.slug === slug);
        return pickOnePerProduct(items);
      }
      const fetchAll = async (basis: 'per_serving' | 'per_100g') => {
        const rows: Item[] = [];
        let cursor: string | undefined;
        do {
          const page = unwrap<Page>(
            await api.GET('/brands/{slug}/products', {
              params: { path: { slug }, query: { basis, limit: 100, cursor } },
            }),
          );
          rows.push(...page.items);
          cursor = page.next_cursor ?? undefined;
        } while (cursor);
        return rows;
      };
      const [serving, hundred] = await Promise.all([fetchAll('per_serving'), fetchAll('per_100g')]);
      return pickOnePerProduct([...serving, ...hundred]);
    },
    staleTime: 5 * 60_000,
  });
}

/** Default variant of each product, per portion first. */
export function pickOnePerProduct(items: Item[]): Item[] {
  const rank = (i: Item) => (i.is_default ? 0 : 2) + (i.nutrition.basis === 'per_serving' ? 0 : 1);
  const best = new Map<string, Item>();
  for (const item of items) {
    const current = best.get(item.product_id);
    if (!current || rank(item) < rank(current)) best.set(item.product_id, item);
  }
  return [...best.values()];
}
