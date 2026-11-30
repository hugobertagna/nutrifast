import { Stack, useLocalSearchParams } from 'expo-router';
import { useMemo, useState } from 'react';

import { ActivityIndicator, Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import type { Variant } from '../../src/api/client';
import { useProduct } from '../../src/api/hooks';
import { LevelChips, NutritionPanel } from '../../src/components/NutritionPanel';
import { Chip, ChipRow, Column, DISCLAIMER, Message, ProductThumb } from '../../src/components/ui';
import { CATEGORY_LABEL, formatDate } from '../../src/lib/nutrition';
import { colors, fonts, radius, space } from '../../src/theme';

const REPORT_URL = 'https://github.com/hugobertagna/nutrifast/issues/new';
const SIZE_ORDER = ['XS', 'S', 'M', 'L', 'XL', 'NA'];

/** Smallest to largest: size code, then volume / piece count / diameter. */
function sortVariants(variants: Variant[]): Variant[] {
  const amount = (v: Variant) => Number(v.attributes.volume_cl ?? v.attributes.pieces ?? v.attributes.diametre_cm ?? 0);
  return [...variants].sort(
    (a, b) =>
      SIZE_ORDER.indexOf(a.size_code) - SIZE_ORDER.indexOf(b.size_code) ||
      amount(a) - amount(b) ||
      a.label.localeCompare(b.label),
  );
}

export default function ProductScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const product = useProduct(String(id));
  const [variantId, setVariantId] = useState<string | null>(null);
  const [basis, setBasis] = useState<'per_serving' | 'per_100g' | null>(null);

  const variants: Variant[] = useMemo(() => sortVariants(product.data?.variants ?? []), [product.data]);
  const variant: Variant | undefined =
    variants.find((v) => v.id === variantId) ?? variants.find((v) => v.is_default) ?? variants[0];

  if (product.isPending) return <ActivityIndicator color={colors.ink} style={{ marginTop: space.xxl }} />;
  if (product.isError || !product.data || !variant) {
    return <Message title="Fiche introuvable" body="Ce produit n'existe pas ou n'est plus disponible." />;
  }
  const p = product.data;
  const bases = variant.nutrition.map((n) => n.basis);
  const currentBasis = basis && bases.includes(basis) ? basis : bases[0];
  const nutrition = variant.nutrition.find((n) => n.basis === currentBasis) ?? variant.nutrition[0];
  const per100 = variant.nutrition.find((n) => n.basis === 'per_100g');
  const reportUrl = `${REPORT_URL}?title=${encodeURIComponent(`Erreur de valeurs : ${p.brand.name} – ${p.name}`)}`;

  return (
    <ScrollView contentContainerStyle={{ paddingBottom: space.xxl }}>
      <Stack.Screen options={{ title: p.name }} />
      <Column style={styles.hero}>
        <ProductThumb imageUrl={p.image_url} category={p.category} size={150} />
        <View style={styles.heroText}>
          <Text style={styles.brand}>
            {p.brand.name}  —  {CATEGORY_LABEL[p.category]}
          </Text>
          <Text style={styles.name} accessibilityRole="header">
            {p.name}
          </Text>
          {!p.is_available ? <Text style={styles.gone}>N'apparaît plus sur le site de l'enseigne</Text> : null}
        </View>
      </Column>

      <Column style={styles.section}>
        {variants.length > 1 ? (
          <>
            <Text style={styles.label}>Taille</Text>
            <ChipRow>
              {variants.map((v) => (
                <Chip key={v.id} label={v.label} selected={v.id === variant.id} onPress={() => setVariantId(v.id)} />
              ))}
            </ChipRow>
          </>
        ) : null}
        {bases.length > 1 ? (
          <View style={styles.toggle} accessibilityRole="tablist">
            {bases.map((b) => (
              <Pressable
                key={b}
                accessibilityRole="tab"
                accessibilityState={{ selected: b === currentBasis }}
                onPress={() => setBasis(b)}
                style={[styles.toggleItem, b === currentBasis && styles.toggleItemOn]}
              >
                <Text style={[styles.toggleText, b === currentBasis && styles.toggleTextOn]}>
                  {b === 'per_serving' ? 'Par portion' : 'Pour 100 g'}
                </Text>
              </Pressable>
            ))}
          </View>
        ) : null}
      </Column>

      <Column style={styles.card}>
        <NutritionPanel
          nutrition={nutrition}
          servingG={variant.serving_g}
          servingEstimated={Boolean(variant.attributes.serving_g_estimated)}
        />
      </Column>

      {per100 ? (
        <Column style={styles.section}>
          <Text style={styles.label}>Teneurs pour 100 g</Text>
          <LevelChips per100={per100} category={p.category} />
        </Column>
      ) : null}

      <Column style={styles.section}>
        <Text style={styles.source}>
          Source :{' '}
          <Text style={styles.link} accessibilityRole="link" onPress={() => Linking.openURL(p.source.url)}>
            {p.brand.name}
          </Text>
          , valeurs relevées le {formatDate(p.source.measured_at)}.
        </Text>
        <Text style={styles.disclaimer}>{DISCLAIMER}</Text>
        <Text style={styles.link} accessibilityRole="link" onPress={() => Linking.openURL(reportUrl)}>
          Signaler une erreur sur cette fiche
        </Text>
      </Column>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  hero: { flexDirection: 'row', alignItems: 'center', gap: space.lg, paddingTop: space.lg, flexWrap: 'wrap' },
  heroText: { flex: 1, minWidth: 200, gap: 4 },
  brand: { fontFamily: fonts.bodyMedium, fontSize: 14, color: colors.inkSoft },
  name: { fontFamily: fonts.display, fontSize: 40, lineHeight: 42, color: colors.ink },
  gone: { fontFamily: fonts.bodyMedium, fontSize: 13, color: colors.high },
  section: { marginTop: space.lg, gap: space.sm },
  label: { fontFamily: fonts.bodyBold, fontSize: 14, color: colors.ink },
  toggle: {
    flexDirection: 'row',
    alignSelf: 'flex-start',
    backgroundColor: colors.surface,
    borderRadius: radius.pill,
    padding: 3,
    borderWidth: 1,
    borderColor: colors.line,
  },
  toggleItem: { paddingVertical: 6, paddingHorizontal: 14, borderRadius: radius.pill },
  toggleItemOn: { backgroundColor: colors.mustard },
  toggleText: { fontFamily: fonts.bodyMedium, fontSize: 14, color: colors.inkSoft },
  toggleTextOn: { color: colors.ink, fontFamily: fonts.bodyBold },
  card: {
    marginTop: space.lg,
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    paddingVertical: space.xl,
  },
  source: { fontFamily: fonts.body, fontSize: 14, color: colors.ink, lineHeight: 20 },
  link: { fontFamily: fonts.bodyBold, fontSize: 14, color: colors.protein, textDecorationLine: 'underline' },
  disclaimer: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft, lineHeight: 19 },
});
