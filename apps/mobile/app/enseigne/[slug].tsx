import { Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, FlatList, StyleSheet, Text } from 'react-native';

import type { Category } from '../../src/api/client';
import { useBrandProducts, useBrands, useCategories } from '../../src/api/hooks';
import { ItemRow } from '../../src/components/ItemRow';
import { Chip, ChipRow, Column, Message } from '../../src/components/ui';
import { CATEGORY_LABEL, formatDate } from '../../src/lib/nutrition';
import { colors, fonts, space } from '../../src/theme';

export default function BrandScreen() {
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const [category, setCategory] = useState<Category | undefined>();
  const brand = useBrands().data?.find((b) => b.slug === slug);
  const categories = useCategories(String(slug));
  const products = useBrandProducts(String(slug), category);
  const items = products.data?.pages.flatMap((p) => p.items) ?? [];

  const header = (
    <Column style={styles.header}>
      <Stack.Screen options={{ title: brand?.name ?? 'Enseigne' }} />
      <Text style={styles.title} accessibilityRole="header">
        {brand?.name}
      </Text>
      {brand ? (
        <Text style={styles.note}>
          {brand.product_count} produits{brand.last_updated ? `, mis à jour le ${formatDate(brand.last_updated)}` : ''}
        </Text>
      ) : null}
      <ChipRow>
        <Chip label="Tout" selected={!category} onPress={() => setCategory(undefined)} />
        {(categories.data ?? []).map((c) => (
          <Chip
            key={c.category}
            label={CATEGORY_LABEL[c.category]}
            count={c.product_count}
            selected={category === c.category}
            onPress={() => setCategory(c.category)}
          />
        ))}
      </ChipRow>
    </Column>
  );

  return (
    <FlatList
      data={items}
      keyExtractor={(item) => item.product_id}
      ListHeaderComponent={header}
      renderItem={({ item }) => (
        <Column style={{ paddingVertical: 3 }}>
          <ItemRow item={item} showBrand={false} />
        </Column>
      )}
      onEndReached={() => products.hasNextPage && !products.isFetchingNextPage && products.fetchNextPage()}
      ListEmptyComponent={
        products.isPending ? (
          <ActivityIndicator color={colors.ink} style={{ marginTop: space.xl }} />
        ) : (
          <Message title="Aucun produit dans cette catégorie" />
        )
      }
      contentContainerStyle={{ paddingBottom: space.xxl }}
    />
  );
}

const styles = StyleSheet.create({
  header: { paddingTop: space.md, gap: space.sm, paddingBottom: space.sm },
  title: { fontFamily: fonts.display, fontSize: 40, color: colors.ink },
  note: { fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft },
});
