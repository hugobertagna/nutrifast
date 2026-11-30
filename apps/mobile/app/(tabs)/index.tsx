import { useMemo, useState } from 'react';
import { ActivityIndicator, FlatList, StyleSheet, Text, TextInput } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import type { SortOrder } from '../../src/api/client';
import { useBrands, useSearch, type SearchFilters } from '../../src/api/hooks';
import { ItemRow } from '../../src/components/ItemRow';
import { Chip, ChipRow, Column, Message } from '../../src/components/ui';
import { useDebounced } from '../../src/lib/useDebounced';
import { colors, fonts, radius, space } from '../../src/theme';

const KCAL_LIMITS = [300, 500, 800];
const SORTS: { value: SortOrder; label: string }[] = [
  { value: 'relevance', label: 'Pertinence' },
  { value: 'kcal_asc', label: 'Moins caloriques' },
  { value: 'protein_desc', label: 'Plus de protéines' },
  { value: 'protein_ratio_desc', label: 'Meilleur ratio protéines' },
];

export default function SearchScreen() {
  const [text, setText] = useState('');
  const [brands, setBrands] = useState<string[]>([]);
  const [maxKcal, setMaxKcal] = useState<number | undefined>();
  const [highProtein, setHighProtein] = useState(false);
  const [sort, setSort] = useState<SortOrder>('relevance');
  const q = useDebounced(text.trim(), 250);

  const filters: SearchFilters = useMemo(
    () => ({
      q: q || undefined,
      brand: brands.length ? brands : undefined,
      max_kcal: maxKcal,
      min_protein_pct: highProtein ? 25 : undefined,
      sort,
    }),
    [q, brands, maxKcal, highProtein, sort],
  );
  const brandList = useBrands();
  const search = useSearch(filters);
  const items = search.data?.pages.flatMap((p) => p.items) ?? [];
  const total = search.data?.pages[0]?.total ?? 0;

  const toggleBrand = (slug: string) =>
    setBrands((current) => (current.includes(slug) ? current.filter((b) => b !== slug) : [...current, slug]));

  const header = (
    <Column style={styles.header}>
      <Text style={styles.wordmark} accessibilityRole="header">
        NutriFast
      </Text>
      <Text style={styles.tagline}>Calories et macros des fast-foods en France, d'après les enseignes.</Text>
      <TextInput
        value={text}
        onChangeText={setText}
        placeholder="Big Mac, frites, wrap poulet…"
        placeholderTextColor={colors.inkFaint}
        style={styles.input}
        accessibilityLabel="Rechercher un produit"
        returnKeyType="search"
        autoCorrect={false}
      />
      <ChipRow>
        {(brandList.data ?? [])
          .filter((b) => b.product_count > 0)
          .map((b) => (
            <Chip
              key={b.slug}
              label={b.name}
              count={b.product_count}
              selected={brands.includes(b.slug)}
              onPress={() => toggleBrand(b.slug)}
            />
          ))}
      </ChipRow>
      <ChipRow>
        {KCAL_LIMITS.map((limit) => (
          <Chip
            key={limit}
            label={`≤ ${limit} kcal`}
            selected={maxKcal === limit}
            onPress={() => setMaxKcal(maxKcal === limit ? undefined : limit)}
          />
        ))}
        <Chip label="Riche en protéines" selected={highProtein} onPress={() => setHighProtein(!highProtein)} />
      </ChipRow>
      <ChipRow>
        {SORTS.map((s) => (
          <Chip key={s.value} label={s.label} selected={sort === s.value} onPress={() => setSort(s.value)} />
        ))}
      </ChipRow>
      <Text style={styles.count}>
        {search.isPending ? 'Recherche…' : `${total} résultat${total > 1 ? 's' : ''}, valeurs par portion`}
      </Text>
    </Column>
  );

  return (
    <SafeAreaView style={styles.screen} edges={['top']}>
      <FlatList
        data={items}
        keyExtractor={(item) => item.variant_id}
        ListHeaderComponent={header}
        renderItem={({ item }) => (
          <Column style={styles.cell}>
            <ItemRow item={item} />
          </Column>
        )}
        onEndReached={() => search.hasNextPage && !search.isFetchingNextPage && search.fetchNextPage()}
        onEndReachedThreshold={0.5}
        ListEmptyComponent={
          search.isError ? (
            <Message title="Données indisponibles" body={(search.error as Error).message} />
          ) : search.isPending ? (
            <ActivityIndicator color={colors.ink} style={{ marginTop: space.xl }} />
          ) : (
            <Message
              title="Aucun produit ne correspond"
              body="Essayez un autre mot, ou retirez un filtre (enseigne, calories, protéines)."
            />
          )
        }
        ListFooterComponent={
          search.isFetchingNextPage ? <ActivityIndicator color={colors.ink} style={{ margin: space.lg }} /> : undefined
        }
        contentContainerStyle={{ paddingBottom: space.xxl }}
        keyboardShouldPersistTaps="handled"
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  header: { paddingTop: space.xl, gap: space.sm, paddingBottom: space.sm },
  wordmark: { fontFamily: fonts.display, fontSize: 44, lineHeight: 46, color: colors.ink, letterSpacing: -0.5 },
  tagline: { fontFamily: fonts.body, fontSize: 15, color: colors.inkSoft, marginBottom: space.sm },
  input: {
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 2,
    borderColor: colors.ink,
    paddingHorizontal: space.lg,
    paddingVertical: 12,
    fontFamily: fonts.bodyMedium,
    fontSize: 17,
    color: colors.ink,
    marginBottom: space.xs,
  },
  count: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft, marginTop: space.sm },
  cell: { paddingVertical: 3 },
});
