import { Link, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import type { Nutrition, Product, Variant } from '../src/api/client';
import { useProduct } from '../src/api/hooks';
import { Chip, Column, Message, ProductThumb } from '../src/components/ui';
import { formatValue, sortVariants } from '../src/lib/nutrition';
import { colors, fonts, radius, space } from '../src/theme';

type Basis = Nutrition['basis'];
type Better = 'lower' | 'higher' | null;

const ROWS: {
  key: keyof Nutrition | 'protein_pct';
  label: string;
  unit: string;
  kind: 'kcal' | 'g' | 'salt';
  better: Better;
}[] = [
  {
    key: 'energy_kcal',
    label: 'Énergie',
    unit: 'kcal',
    kind: 'kcal',
    better: 'lower',
  },
  {
    key: 'protein_g',
    label: 'Protéines',
    unit: 'g',
    kind: 'g',
    better: 'higher',
  },
  {
    key: 'protein_pct',
    label: 'Calories venant des protéines',
    unit: '%',
    kind: 'g',
    better: 'higher',
  },
  { key: 'carbs_g', label: 'Glucides', unit: 'g', kind: 'g', better: null },
  {
    key: 'sugars_g',
    label: 'dont sucres',
    unit: 'g',
    kind: 'g',
    better: 'lower',
  },
  {
    key: 'fat_g',
    label: 'Matières grasses',
    unit: 'g',
    kind: 'g',
    better: 'lower',
  },
  {
    key: 'sat_fat_g',
    label: 'dont saturées',
    unit: 'g',
    kind: 'g',
    better: 'lower',
  },
  { key: 'fiber_g', label: 'Fibres', unit: 'g', kind: 'g', better: 'higher' },
  { key: 'salt_g', label: 'Sel', unit: 'g', kind: 'salt', better: 'lower' },
];

function valueOf(n: Nutrition | undefined, key: (typeof ROWS)[number]['key']): number | null {
  if (!n) return null;
  if (key === 'protein_pct') {
    const kcal = n.energy_kcal ?? 0;
    return kcal >= 50 && n.protein_g != null ? Math.round((400 * n.protein_g) / kcal) : null;
  }
  const v = n[key];
  return typeof v === 'number' ? v : null;
}

function defaultVariant(p: Product | undefined): Variant | undefined {
  const variants = sortVariants(p?.variants ?? []);
  return variants.find((v) => v.is_default) ?? variants[0];
}

function ProductHeader({
  product,
  variant,
  onVariant,
}: {
  product: Product;
  variant: Variant;
  onVariant: (id: string) => void;
}) {
  const variants = sortVariants(product.variants);
  return (
    <View style={styles.head}>
      <ProductThumb imageUrl={product.image_url} category={product.category} size={72} />
      <Text style={styles.brand}>{product.brand.name}</Text>
      <Link href={{ pathname: '/produit/[id]', params: { id: product.id } }} style={styles.name}>
        {product.name}
      </Link>
      {variants.length > 1 ? (
        <View style={styles.variants}>
          {variants.map((v) => (
            <Chip key={v.id} label={v.label} selected={v.id === variant.id} onPress={() => onVariant(v.id)} />
          ))}
        </View>
      ) : null}
    </View>
  );
}

export default function CompareScreen() {
  const { a, b } = useLocalSearchParams<{ a: string; b: string }>();
  const first = useProduct(String(a));
  const second = useProduct(String(b));
  const [variantIds, setVariantIds] = useState<[string | null, string | null]>([null, null]);
  const [basis, setBasis] = useState<Basis | null>(null);

  if (first.isPending || second.isPending)
    return <ActivityIndicator color={colors.ink} style={{ marginTop: space.xxl }} />;
  if (!first.data || !second.data)
    return <Message title="Comparaison impossible" body="Un des deux produits est introuvable." />;

  const products = [first.data, second.data];
  const variants = products.map((p, i) => p.variants.find((v) => v.id === variantIds[i]) ?? defaultVariant(p)) as [
    Variant | undefined,
    Variant | undefined,
  ];
  const shared = (['per_serving', 'per_100g'] as Basis[]).filter((x) =>
    variants.every((v) => v?.nutrition.some((n) => n.basis === x)),
  );
  const current = basis && shared.includes(basis) ? basis : shared[0];
  const values = variants.map((v) => v?.nutrition.find((n) => n.basis === current));

  const setVariant = (i: 0 | 1) => (id: string) => setVariantIds((ids) => (i === 0 ? [id, ids[1]] : [ids[0], id]));

  return (
    <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
      <Stack.Screen options={{ title: 'Comparaison' }} />
      <Column style={styles.columns}>
        <View style={styles.spacer} />
        {products.map((p, i) =>
          variants[i] ? (
            <ProductHeader key={p.id} product={p} variant={variants[i]} onVariant={setVariant(i as 0 | 1)} />
          ) : null,
        )}
      </Column>

      {shared.length > 1 ? (
        <Column style={{ marginTop: space.lg }}>
          <View style={styles.toggle} accessibilityRole="tablist">
            {shared.map((x) => (
              <Pressable
                key={x}
                accessibilityRole="tab"
                accessibilityState={{ selected: x === current }}
                onPress={() => setBasis(x)}
                style={[styles.toggleItem, x === current && styles.toggleItemOn]}
              >
                <Text style={[styles.toggleText, x === current && styles.toggleTextOn]}>
                  {x === 'per_serving' ? 'Par portion' : 'Pour 100 g'}
                </Text>
              </Pressable>
            ))}
          </View>
        </Column>
      ) : null}

      {current ? (
        <Column style={styles.table}>
          <Text style={styles.basisNote}>
            {current === 'per_serving' ? 'Valeurs par portion' : 'Valeurs pour 100 g'}. En vert : le meilleur des deux.
          </Text>
          {ROWS.map((row) => {
            const [x, y] = values.map((n) => valueOf(n, row.key));
            const win =
              row.better && x != null && y != null && x !== y ? ((row.better === 'lower') === x < y ? 0 : 1) : null;
            return (
              <View key={row.key} style={styles.row}>
                <Text style={[styles.rowLabel, row.label.startsWith('dont') && styles.rowLabelSub]}>{row.label}</Text>
                {[x, y].map((v, i) => (
                  <View key={i} style={[styles.cell, win === i && styles.cellWin]}>
                    <Text style={[styles.cellValue, win === i && styles.cellValueWin]}>
                      {row.key === 'protein_pct' ? (v == null ? '–' : `${v}`) : formatValue(v, row.kind)}
                      <Text style={styles.cellUnit}> {row.unit}</Text>
                    </Text>
                  </View>
                ))}
              </View>
            );
          })}
        </Column>
      ) : (
        <Message
          title="Bases différentes"
          body="Ces deux produits ne sont pas publiés sur la même base (portion ou 100 g) : leurs valeurs ne sont pas comparables."
        />
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  columns: {
    flexDirection: 'row',
    gap: space.sm,
    paddingTop: space.lg,
    paddingHorizontal: space.lg,
  },
  spacer: { flex: 1.2 },
  head: { flex: 1, gap: 4, alignItems: 'flex-start' },
  brand: {
    fontFamily: fonts.bodyMedium,
    fontSize: 13,
    color: colors.inkSoft,
    marginTop: space.sm,
  },
  name: {
    fontFamily: fonts.display,
    fontSize: 22,
    lineHeight: 24,
    color: colors.ink,
  },
  variants: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: space.xs,
    marginTop: space.xs,
  },
  toggle: {
    flexDirection: 'row',
    alignSelf: 'flex-start',
    backgroundColor: colors.surface,
    borderRadius: radius.pill,
    padding: 3,
    borderWidth: 1,
    borderColor: colors.line,
  },
  toggleItem: {
    paddingVertical: 6,
    paddingHorizontal: 14,
    borderRadius: radius.pill,
  },
  toggleItemOn: { backgroundColor: colors.mustard },
  toggleText: {
    fontFamily: fonts.bodyMedium,
    fontSize: 14,
    color: colors.inkSoft,
  },
  toggleTextOn: { color: colors.ink, fontFamily: fonts.bodyBold },
  table: {
    marginTop: space.lg,
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    padding: space.lg,
  },
  basisNote: {
    fontFamily: fonts.body,
    fontSize: 13,
    color: colors.inkSoft,
    marginBottom: space.sm,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    borderTopWidth: 1,
    borderTopColor: colors.line,
    paddingVertical: space.sm,
    gap: space.sm,
  },
  rowLabel: {
    flex: 1.2,
    fontFamily: fonts.bodyBold,
    fontSize: 14,
    color: colors.ink,
  },
  rowLabelSub: {
    fontFamily: fonts.body,
    paddingLeft: space.md,
    color: colors.inkSoft,
  },
  cell: {
    flex: 1,
    alignItems: 'flex-end',
    paddingVertical: 4,
    paddingHorizontal: space.sm,
    borderRadius: radius.sm,
  },
  cellWin: { backgroundColor: colors.lowSoft },
  cellValue: { fontFamily: fonts.figure, fontSize: 22, color: colors.ink },
  cellValueWin: { color: colors.low },
  cellUnit: { fontFamily: fonts.body, fontSize: 12, color: colors.inkSoft },
});
