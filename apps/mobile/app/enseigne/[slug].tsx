import { Link, Stack, useLocalSearchParams } from 'expo-router';
import { useMemo, useState } from 'react';
import { ActivityIndicator, FlatList, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import type { Category, Item } from '../../src/api/client';
import { useBrandItems, useBrands } from '../../src/api/hooks';
import { ItemRow } from '../../src/components/ItemRow';
import { Chip, ChipRow, Column, Message } from '../../src/components/ui';
import { type Menu, PROTEIN_MENU_MAX_KCAL, rankings, suggestMenus } from '../../src/lib/menus';
import { CATEGORY_EMOJI, CATEGORY_LABEL, formatDate, formatValue } from '../../src/lib/nutrition';
import { colors, fonts, radius, space } from '../../src/theme';

type View_ = 'products' | 'best' | 'menus';
type Sort = 'name' | 'kcal_asc' | 'kcal_desc' | 'protein_desc' | 'ratio_desc';

const SORTS: { key: Sort; label: string }[] = [
  { key: 'kcal_asc', label: 'Moins caloriques' },
  { key: 'kcal_desc', label: 'Plus caloriques' },
  { key: 'protein_desc', label: 'Plus de protéines' },
  { key: 'ratio_desc', label: 'Protéines / calories' },
  { key: 'name', label: 'A → Z' },
];

const num = (v: number | null | undefined, fallback: number) => (v == null ? fallback : v);

function sortItems(items: Item[], sort: Sort): Item[] {
  const byName = (a: Item, b: Item) => a.product_name.localeCompare(b.product_name, 'fr');
  const key: Record<Sort, (a: Item, b: Item) => number> = {
    name: byName,
    kcal_asc: (a, b) => num(a.nutrition.energy_kcal, Infinity) - num(b.nutrition.energy_kcal, Infinity) || byName(a, b),
    kcal_desc: (a, b) => num(b.nutrition.energy_kcal, -1) - num(a.nutrition.energy_kcal, -1) || byName(a, b),
    protein_desc: (a, b) => num(b.nutrition.protein_g, -1) - num(a.nutrition.protein_g, -1) || byName(a, b),
    ratio_desc: (a, b) => num(b.protein_pct, -1) - num(a.protein_pct, -1) || byName(a, b),
  };
  // Per-portion and per-100 g figures are not comparable: keep each basis in its own block.
  const basisRank = (i: Item) => (i.nutrition.basis === 'per_serving' ? 0 : 1);
  return [...items].sort((a, b) => basisRank(a) - basisRank(b) || key[sort](a, b));
}

function Segments({
  value,
  onChange,
  menusEnabled,
}: {
  value: View_;
  onChange: (v: View_) => void;
  menusEnabled: boolean;
}) {
  const options: { key: View_; label: string }[] = [
    { key: 'products', label: 'Produits' },
    { key: 'best', label: 'Meilleurs choix' },
    ...(menusEnabled ? [{ key: 'menus' as View_, label: 'Menus' }] : []),
  ];
  return (
    <View style={styles.segments} accessibilityRole="tablist">
      {options.map((o) => (
        <Pressable
          key={o.key}
          accessibilityRole="tab"
          accessibilityState={{ selected: o.key === value }}
          onPress={() => onChange(o.key)}
          style={[styles.segment, o.key === value && styles.segmentOn]}
        >
          <Text style={[styles.segmentText, o.key === value && styles.segmentTextOn]}>{o.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

function MenuCard({ menu, rank }: { menu: Menu; rank: number }) {
  return (
    <View style={styles.menu}>
      <View style={styles.menuTop}>
        <Text style={styles.menuRank}>#{rank}</Text>
        <View style={styles.menuTotals}>
          <Text style={styles.menuKcal}>
            {formatValue(menu.kcal, 'kcal')}
            <Text style={styles.menuUnit}> kcal</Text>
          </Text>
          <Text style={styles.menuMacros}>
            <Text
              style={{ color: colors.protein, fontFamily: fonts.bodyBold }}
            >{`Prot. ${formatValue(menu.protein_g, 'g')} g`}</Text>
            {`   Gluc. ${formatValue(menu.carbs_g, 'g')} g   Lip. ${formatValue(menu.fat_g, 'g')} g`}
          </Text>
        </View>
      </View>
      {menu.items.map((i) => (
        <Link key={i.product_id} href={{ pathname: '/produit/[id]', params: { id: i.product_id } }} asChild>
          <Pressable accessibilityRole="link" style={styles.menuLine}>
            <Text style={styles.menuEmoji}>{CATEGORY_EMOJI[i.category]}</Text>
            <Text style={styles.menuName} numberOfLines={1}>
              {i.product_name}
              {i.variant_label !== 'Standard' ? <Text style={styles.menuVariant}>{`  ${i.variant_label}`}</Text> : null}
            </Text>
            <Text style={styles.menuLineKcal}>{formatValue(i.nutrition.energy_kcal, 'kcal')} kcal</Text>
          </Pressable>
        </Link>
      ))}
    </View>
  );
}

export default function BrandScreen() {
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const [view, setView] = useState<View_>('products');
  const [category, setCategory] = useState<Category | undefined>();
  const [sort, setSort] = useState<Sort>('kcal_asc');
  const brand = useBrands().data?.find((b) => b.slug === slug);
  const query = useBrandItems(String(slug));
  const all = useMemo(() => query.data ?? [], [query.data]);

  const categories = useMemo(() => {
    const counts = new Map<Category, number>();
    for (const i of all) counts.set(i.category, (counts.get(i.category) ?? 0) + 1);
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [all]);
  const products = useMemo(
    () => sortItems(category ? all.filter((i) => i.category === category) : all, sort),
    [all, category, sort],
  );
  const best = useMemo(() => rankings(all), [all]);
  const menus = useMemo(() => suggestMenus(all), [all]);
  const hasMenus = menus.light.length > 0 || menus.protein.length > 0;
  const per100Only = all.length > 0 && all.every((i) => i.nutrition.basis === 'per_100g');

  const header = (
    <Column style={styles.header}>
      <Stack.Screen options={{ title: brand?.name ?? 'Enseigne' }} />
      <Text style={styles.title} accessibilityRole="header">
        {brand?.name}
      </Text>
      {brand ? (
        <Text style={styles.note}>
          {brand.product_count} produits
          {brand.last_updated ? `, mis à jour le ${formatDate(brand.last_updated)}` : ''}
          {per100Only ? '. Valeurs publiées pour 100 g uniquement.' : ''}
        </Text>
      ) : null}
      <Segments value={view} onChange={setView} menusEnabled={hasMenus} />
      {view === 'products' ? (
        <>
          <ChipRow>
            <Chip label="Tout" selected={!category} onPress={() => setCategory(undefined)} />
            {categories.map(([c, count]) => (
              <Chip
                key={c}
                label={CATEGORY_LABEL[c]}
                count={count}
                selected={category === c}
                onPress={() => setCategory(c)}
              />
            ))}
          </ChipRow>
          <View style={styles.sortRow}>
            <Text style={styles.sortLabel}>Trier</Text>
            <ChipRow>
              {SORTS.map((s) => (
                <Chip key={s.key} label={s.label} selected={sort === s.key} onPress={() => setSort(s.key)} />
              ))}
            </ChipRow>
          </View>
        </>
      ) : null}
    </Column>
  );

  if (view === 'products') {
    return (
      <FlatList
        data={products}
        keyExtractor={(item) => item.product_id}
        ListHeaderComponent={header}
        renderItem={({ item }) => (
          <Column style={{ paddingVertical: 3 }}>
            <ItemRow item={item} showBrand={false} />
          </Column>
        )}
        initialNumToRender={20}
        ListEmptyComponent={
          query.isPending ? (
            <ActivityIndicator color={colors.ink} style={{ marginTop: space.xl }} />
          ) : query.isError ? (
            <Message title="Données indisponibles" body={(query.error as Error).message} />
          ) : (
            <Message title="Aucun produit dans cette catégorie" />
          )
        }
        contentContainerStyle={{ paddingBottom: 140 }}
      />
    );
  }

  return (
    <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
      {header}
      {view === 'best' ? (
        best.length > 0 ? (
          best.map((r) => (
            <Column key={r.key} style={styles.block}>
              <Text style={styles.blockTitle}>{r.title}</Text>
              <Text style={styles.blockCaption}>{r.caption}</Text>
              {r.items.map((item) => (
                <View key={item.product_id} style={{ paddingVertical: 3 }}>
                  <ItemRow item={item} showBrand={false} />
                </View>
              ))}
            </Column>
          ))
        ) : (
          <Message
            title="Pas de classement"
            body="Les classements utilisent les valeurs par portion, que cette enseigne ne publie pas."
          />
        )
      ) : (
        <>
          <Column style={styles.block}>
            <Text style={styles.blockTitle}>Menus légers</Text>
            <Text style={styles.blockCaption}>
              Un plat (au moins 250 kcal et 15 g de protéines), l'accompagnement et la boisson les moins caloriques de
              la carte.
            </Text>
            {menus.light.map((m, i) => (
              <MenuCard key={m.items[0].product_id} menu={m} rank={i + 1} />
            ))}
          </Column>
          <Column style={styles.block}>
            <Text style={styles.blockTitle}>Menus protéinés</Text>
            <Text style={styles.blockCaption}>
              Beaucoup de protéines pour peu de calories (au plus {PROTEIN_MENU_MAX_KCAL} kcal), avec la boisson la moins
              calorique.
            </Text>
            {menus.protein.map((m, i) => (
              <MenuCard key={m.items[0].product_id} menu={m} rank={i + 1} />
            ))}
          </Column>
          <Column style={styles.block}>
            <Text style={styles.blockCaption}>
              Suggestions calculées à partir des valeurs publiées par l'enseigne, par portion et pour la taille par
              défaut. Les sauces ne sont pas comptées.
            </Text>
          </Column>
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  header: { paddingTop: space.md, gap: space.sm, paddingBottom: space.sm },
  title: { fontFamily: fonts.display, fontSize: 40, color: colors.ink },
  note: { fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft },
  segments: {
    flexDirection: 'row',
    alignSelf: 'flex-start',
    backgroundColor: colors.surface,
    borderRadius: radius.pill,
    padding: 3,
    borderWidth: 1,
    borderColor: colors.line,
    marginVertical: space.xs,
  },
  segment: {
    paddingVertical: 7,
    paddingHorizontal: 16,
    borderRadius: radius.pill,
  },
  segmentOn: { backgroundColor: colors.ink },
  segmentText: {
    fontFamily: fonts.bodyMedium,
    fontSize: 14,
    color: colors.inkSoft,
  },
  segmentTextOn: { color: colors.mustard, fontFamily: fonts.bodyBold },
  sortRow: { flexDirection: 'row', alignItems: 'center', gap: space.sm },
  sortLabel: {
    fontFamily: fonts.bodyBold,
    fontSize: 13,
    color: colors.inkSoft,
  },
  block: { marginTop: space.xl, gap: space.xs },
  blockTitle: { fontFamily: fonts.display, fontSize: 28, color: colors.ink },
  blockCaption: {
    fontFamily: fonts.body,
    fontSize: 14,
    color: colors.inkSoft,
    marginBottom: space.sm,
    lineHeight: 20,
  },
  menu: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    padding: space.lg,
    marginBottom: space.md,
    gap: space.xs,
  },
  menuTop: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    marginBottom: space.sm,
  },
  menuRank: { fontFamily: fonts.display, fontSize: 28, color: colors.mustard },
  menuTotals: { flex: 1 },
  menuKcal: {
    fontFamily: fonts.figure,
    fontSize: 32,
    lineHeight: 34,
    color: colors.ink,
  },
  menuUnit: { fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft },
  menuMacros: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft },
  menuLine: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.sm,
    paddingVertical: space.xs,
    borderTopWidth: 1,
    borderTopColor: colors.line,
  },
  menuEmoji: { fontSize: 18, width: 26 },
  menuName: {
    flex: 1,
    fontFamily: fonts.bodyMedium,
    fontSize: 15,
    color: colors.ink,
  },
  menuVariant: { fontFamily: fonts.body, color: colors.inkSoft },
  menuLineKcal: {
    fontFamily: fonts.figureMedium,
    fontSize: 17,
    color: colors.ink,
  },
});
