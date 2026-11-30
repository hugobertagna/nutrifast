import { useInfiniteQuery, useQuery } from '@tanstack/react-query';

import { api, type Category, type Page, type SortOrder } from './client';

export type SearchFilters = {
  q?: string;
  brand?: string[];
  category?: Category[];
  max_kcal?: number;
  min_protein_pct?: number;
  sort?: SortOrder;
  default_only?: boolean;
};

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
    queryFn: async () => unwrap(await api.GET('/brands')),
    staleTime: 5 * 60_000,
  });
}

export function useSearch(filters: SearchFilters) {
  return useInfiniteQuery({
    queryKey: ['search', filters],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) =>
      unwrap<Page>(
        await api.GET('/search', {
          params: { query: { ...filters, q: filters.q || undefined, limit: PAGE_SIZE, cursor: pageParam } },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useBrandProducts(slug: string, category?: Category) {
  return useInfiniteQuery({
    queryKey: ['brand-products', slug, category],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) =>
      unwrap<Page>(
        await api.GET('/brands/{slug}/products', {
          params: { path: { slug }, query: { category, limit: 50, cursor: pageParam } },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useCategories(brand?: string) {
  return useQuery({
    queryKey: ['categories', brand],
    queryFn: async () => unwrap(await api.GET('/categories', { params: { query: { brand } } })),
    staleTime: 5 * 60_000,
  });
}

export function useProduct(id: string) {
  return useQuery({
    queryKey: ['product', id],
    queryFn: async () => unwrap(await api.GET('/products/{product_id}', { params: { path: { product_id: id } } })),
  });
}
