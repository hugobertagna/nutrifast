import { useMemo, useState } from 'react';
import { ActivityIndicator, FlatList, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import type { SortOrder } from '../../src/api/client';
import { useBrands, useSearch, type SearchFilters } from '../../src/api/hooks';
import { ItemRow } from '../../src/components/ItemRow';
import { Chip, ChipRow, Column, Message, ScreenTitle } from '../../src/components/ui';
import { formatCount } from '../../src/lib/nutrition';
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

  const withData = (brandList.data ?? []).filter((b) => b.product_count > 0);
  const productCount = withData.reduce((sum, b) => sum + b.product_count, 0);

  const header = (
    <Column style={styles.header}>
      <ScreenTitle
        size="xl"
        title="NutriFast"
        subtitle={
          withData.length
            ? `Calories, protéines, glucides et lipides de ${formatCount(productCount)} produits, relevés sur les sites de ${withData.length} enseignes.`
            : "Calories et macros des fast-foods en France, d'après les enseignes."
        }
      />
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
      <View style={styles.filter}>
        <Text style={styles.filterLabel}>Enseigne</Text>
        <ChipRow>
          {withData.map((b) => (
            <Chip
              key={b.slug}
              label={b.name}
              count={b.product_count}
              selected={brands.includes(b.slug)}
              onPress={() => toggleBrand(b.slug)}
            />
          ))}
        </ChipRow>
      </View>
      <View style={styles.filter}>
        <Text style={styles.filterLabel}>Limite</Text>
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
      </View>
      <View style={styles.filter}>
        <Text style={styles.filterLabel}>Trier</Text>
        <ChipRow>
          {SORTS.map((s) => (
            <Chip key={s.value} label={s.label} selected={sort === s.value} onPress={() => setSort(s.value)} />
          ))}
        </ChipRow>
      </View>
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
  header: { paddingTop: space.xxl, gap: space.md, paddingBottom: space.sm },
  input: {
    backgroundColor: colors.surface,
    borderRadius: radius.sm,
    borderWidth: 3,
    borderColor: colors.ink,
    paddingHorizontal: space.lg,
    paddingVertical: 14,
    fontFamily: fonts.bodyMedium,
    fontSize: 19,
    color: colors.ink,
    marginTop: space.sm,
  },
  filter: { flexDirection: 'row', alignItems: 'center', gap: space.sm },
  filterLabel: { width: 64, fontFamily: fonts.bodyBold, fontSize: 13, color: colors.inkSoft },
  count: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft, marginTop: space.xs },
  cell: { paddingVertical: 3 },
});
