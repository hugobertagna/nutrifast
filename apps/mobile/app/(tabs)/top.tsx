import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { type SearchFilters, useSearch } from '../../src/api/hooks';
import { ItemRow } from '../../src/components/ItemRow';
import { Column } from '../../src/components/ui';
import { MAIN_CATEGORIES, MIN_MAIN_KCAL, MIN_MAIN_PROTEIN_G } from '../../src/lib/menus';
import { colors, fonts, space } from '../../src/theme';

const COUNT = 10;

/** Same "real dish" floor as the brand rankings and menus. */
const DISH: SearchFilters = {
  category: MAIN_CATEGORIES,
  min_kcal: MIN_MAIN_KCAL,
  min_protein_g: MIN_MAIN_PROTEIN_G,
  default_only: true,
};

const LISTS: { key: string; title: string; caption: string; filters: SearchFilters }[] = [
  {
    key: 'lean',
    title: 'Plats légers et protéinés',
    caption: 'Plats de moins de 500 kcal, classés par quantité de protéines.',
    filters: { ...DISH, max_kcal: 500, sort: 'protein_desc' },
  },
  {
    key: 'ratio',
    title: 'Le plus de protéines par calorie',
    caption: 'Plats classés par part des calories venant des protéines.',
    filters: { ...DISH, sort: 'protein_ratio_desc' },
  },
  {
    key: 'light',
    title: 'Les plats les plus légers',
    caption: `Plats d'au moins ${MIN_MAIN_KCAL} kcal et ${MIN_MAIN_PROTEIN_G} g de protéines, du moins calorique au plus calorique.`,
    filters: { ...DISH, sort: 'kcal_asc' },
  },
  {
    key: 'dessert',
    title: 'Les desserts les plus légers',
    caption: "Desserts et glaces d'au moins 50 kcal (hors sachets de sucre), du moins calorique au plus calorique.",
    filters: { category: ['dessert', 'glace'], min_kcal: 50, sort: 'kcal_asc', default_only: true },
  },
];

function Ranking({ title, caption, filters }: { title: string; caption: string; filters: SearchFilters }) {
  const query = useSearch(filters);
  const items = (query.data?.pages[0]?.items ?? []).slice(0, COUNT);
  return (
    <Column style={styles.block}>
      <Text style={styles.blockTitle} accessibilityRole="header">
        {title}
      </Text>
      <Text style={styles.caption}>{caption}</Text>
      {query.isPending ? <ActivityIndicator color={colors.ink} /> : null}
      {items.map((item, i) => (
        <View key={item.variant_id} style={styles.line}>
          <Text style={styles.rank}>{i + 1}</Text>
          <View style={{ flex: 1 }}>
            <ItemRow item={item} />
          </View>
        </View>
      ))}
    </Column>
  );
}

export default function TopScreen() {
  return (
    <SafeAreaView style={{ flex: 1 }} edges={['top']}>
      <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
        <Column style={{ paddingTop: space.xl, gap: space.xs }}>
          <Text style={styles.title} accessibilityRole="header">
            Meilleurs choix
          </Text>
          <Text style={styles.subtitle}>
            Classements par portion, toutes enseignes confondues. Les menus conseillés de chaque enseigne sont sur sa
            page (onglet Enseignes).
          </Text>
        </Column>
        {LISTS.map((l) => (
          <Ranking key={l.key} title={l.title} caption={l.caption} filters={l.filters} />
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  title: { fontFamily: fonts.display, fontSize: 40, color: colors.ink },
  subtitle: { fontFamily: fonts.body, fontSize: 15, color: colors.inkSoft, lineHeight: 21 },
  block: { marginTop: space.xl, gap: space.xs },
  blockTitle: { fontFamily: fonts.display, fontSize: 28, color: colors.ink },
  caption: { fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft, marginBottom: space.sm },
  line: { flexDirection: 'row', alignItems: 'center', gap: space.sm, paddingVertical: 3 },
  rank: { width: 28, textAlign: 'right', fontFamily: fonts.display, fontSize: 24, color: colors.mustard },
});
