import { Link } from 'expo-router';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import type { Brand } from '../../src/api/client';
import { useBrands } from '../../src/api/hooks';
import { Column, Message, ScreenTitle } from '../../src/components/ui';
import { formatDate } from '../../src/lib/nutrition';
import { colors, fonts, radius, space } from '../../src/theme';

function status(brand: Brand): { text: string; tone: 'ok' | 'warn' | 'off' } {
  if (brand.product_count > 0) {
    return {
      text: brand.is_stale
        ? `Données du ${formatDate(brand.last_updated)}, possiblement obsolètes`
        : `Mis à jour le ${formatDate(brand.last_updated)}`,
      tone: brand.is_stale ? 'warn' : 'ok',
    };
  }
  if (brand.last_run_status === 'blocked') return { text: 'Site inaccessible à notre robot : données non disponibles', tone: 'off' };
  return { text: brand.source_note ?? 'Données bientôt disponibles', tone: 'off' };
}

function BrandCard({ brand }: { brand: Brand }) {
  const s = status(brand);
  const body = (
    <View style={[styles.card, brand.product_count === 0 && styles.cardOff]}>
      <View style={styles.cardTop}>
        <Text style={styles.name}>{brand.name}</Text>
        {brand.product_count > 0 ? <Text style={styles.count}>{brand.product_count}</Text> : null}
      </View>
      <Text style={styles.countLabel}>{brand.product_count > 0 ? 'produits' : 'aucun produit'}</Text>
      <Text style={[styles.status, s.tone === 'warn' && { color: colors.medium }, s.tone === 'off' && { color: colors.inkFaint }]}>
        {s.text}
      </Text>
    </View>
  );
  if (brand.product_count === 0) return <View style={styles.cell}>{body}</View>;
  return (
    <Link href={{ pathname: '/enseigne/[slug]', params: { slug: brand.slug } }} asChild>
      <Pressable style={styles.cell} accessibilityRole="link" accessibilityLabel={`${brand.name}, ${brand.product_count} produits`}>
        {body}
      </Pressable>
    </Link>
  );
}

export default function BrandsScreen() {
  const brands = useBrands();
  const sorted = [...(brands.data ?? [])].sort((a, b) => b.product_count - a.product_count || a.name.localeCompare(b.name));
  return (
    <SafeAreaView style={{ flex: 1 }} edges={['top']}>
      <ScrollView contentContainerStyle={{ paddingBottom: space.xxl }}>
        <Column style={{ paddingTop: space.xxl }}>
          <ScreenTitle
            title="Enseignes"
            subtitle="Les valeurs viennent des sites et documents officiels de chaque enseigne. Touchez une enseigne pour voir sa carte, ses meilleurs choix et des idées de menus."
          />
        </Column>
        <Column style={styles.grid}>
          {brands.isPending ? <ActivityIndicator color={colors.ink} /> : null}
          {brands.isError ? <Message title="Données indisponibles" body={(brands.error as Error).message} /> : null}
          {sorted
            .filter((b) => b.product_count > 0)
            .map((b) => (
              <BrandCard key={b.slug} brand={b} />
            ))}
        </Column>
        {sorted.some((b) => b.product_count === 0) ? (
          <Column style={{ marginTop: space.xxl, gap: space.xs }}>
            <Text style={styles.sectionTitle} accessibilityRole="header">
              Sans valeurs disponibles
            </Text>
            <View style={styles.sectionBar} />
            <Text style={styles.subtitle}>
              Enseignes vérifiées qui ne publient pas leurs valeurs nutritionnelles en ligne, ou pas encore intégrées.
            </Text>
            <View style={styles.list}>
              {sorted
                .filter((b) => b.product_count === 0)
                .map((b) => (
                  <View key={b.slug} style={styles.listRow}>
                    <Text style={styles.listName}>{b.name}</Text>
                    <Text style={styles.listNote}>{status(b).text}</Text>
                  </View>
                ))}
            </View>
          </Column>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  title: { fontFamily: fonts.display, fontSize: 40, color: colors.ink },
  subtitle: { fontFamily: fonts.body, fontSize: 15, color: colors.inkSoft },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: space.md, marginTop: space.lg },
  cell: { flexGrow: 1, flexBasis: 220 },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.sm,
    borderTopWidth: 6,
    borderTopColor: colors.ink,
    padding: space.lg,
    gap: 2,
    minHeight: 140,
  },
  cardOff: { backgroundColor: 'transparent', borderWidth: 1, borderColor: colors.line, borderStyle: 'dashed' },
  cardTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline' },
  name: { fontFamily: fonts.display, fontSize: 26, lineHeight: 28, color: colors.ink, flexShrink: 1 },
  count: { fontFamily: fonts.display, fontSize: 44, lineHeight: 44, color: colors.ink },
  countLabel: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft, textAlign: 'right' },
  status: { fontFamily: fonts.body, fontSize: 13, color: colors.low, marginTop: 'auto', paddingTop: space.md },
  sectionTitle: { fontFamily: fonts.display, fontSize: 30, color: colors.ink },
  sectionBar: { height: 4, backgroundColor: colors.ink, marginBottom: space.xs },
  list: { marginTop: space.md, borderTopWidth: 1, borderTopColor: colors.line },
  listRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: space.sm,
    paddingVertical: space.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.line,
  },
  listName: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink, minWidth: 170 },
  listNote: { flex: 1, minWidth: 220, fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft },
});
