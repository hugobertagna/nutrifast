import { Link } from 'expo-router';
import { Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import type { Item } from '../api/client';
import { formatValue } from '../lib/nutrition';
import { colors, fonts, radius, space } from '../theme';
import { CompareToggle } from './Compare';
import { Kcal, ProductThumb } from './ui';

/** Two en spaces: survives whitespace collapsing on the web. */
const GAP = '  ';
/** Non-breaking space: keeps "Prot. 16 g" on one line. */
const NB = ' ';

/** One search result: picture, name, brand, and the figures people compare first. */
export function ItemRow({ item, showBrand = true }: { item: Item; showBrand?: boolean }) {
  const n = item.nutrition;
  const { width } = useWindowDimensions();
  const variant = item.variant_label !== 'Standard' ? item.variant_label : null;
  return (
    <View style={styles.row}>
      <Link href={{ pathname: '/produit/[id]', params: { id: item.product_id } }} asChild>
        <Pressable
          accessibilityRole="link"
          accessibilityLabel={`${item.product_name}${variant ? ` ${variant}` : ''}, ${item.brand.name}, ${formatValue(n.energy_kcal, 'kcal')} kilocalories`}
          style={styles.link}
        >
          <ProductThumb imageUrl={item.image_url} category={item.category} size={width < 480 ? 52 : 68} />
          <View style={styles.main}>
            {showBrand ? <Text style={styles.brand}>{item.brand.name}</Text> : null}
            <Text style={styles.name} numberOfLines={2}>
              {item.product_name}
            </Text>
            <Text style={styles.macros}>
              {variant ? <Text style={styles.variant}>{`${variant}${GAP}`}</Text> : null}
              <Text style={{ color: colors.protein, fontFamily: fonts.bodyBold }}>
                {`Prot.${NB}${formatValue(n.protein_g, 'g')}${NB}g`}
              </Text>
              {`${GAP}Gluc.${NB}${formatValue(n.carbs_g, 'g')}${NB}g${GAP}Lip.${NB}${formatValue(n.fat_g, 'g')}${NB}g`}
            </Text>
          </View>
          <View style={styles.energy}>
            <Kcal value={formatValue(n.energy_kcal, 'kcal')} unit={n.basis === 'per_100g' ? 'kcal / 100 g' : 'kcal'} />
          </View>
        </Pressable>
      </Link>
      <CompareToggle product={{ id: item.product_id, name: item.product_name, brand: item.brand.name }} />
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.sm,
    paddingRight: space.md,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
  },
  link: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    paddingVertical: space.sm,
    paddingLeft: space.sm,
  },
  main: { flex: 1, gap: 2 },
  brand: { fontFamily: fonts.bodyMedium, fontSize: 12, color: colors.inkSoft },
  name: { fontFamily: fonts.bodyBold, fontSize: 16.5, color: colors.ink, lineHeight: 21 },
  variant: { fontFamily: fonts.bodyMedium, color: colors.ink },
  macros: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft },
  energy: { alignItems: 'flex-end', minWidth: 64, paddingRight: space.xs },
});
