import { Link } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { Item } from '../api/client';
import { formatValue } from '../lib/nutrition';
import { colors, fonts, radius, space } from '../theme';
import { CompareToggle } from './Compare';
import { ProductThumb } from './ui';

/** Two en spaces: survives whitespace collapsing on the web. */
const GAP = '  ';

/** One search result: picture, name, brand, and the figures people compare first. */
export function ItemRow({ item, showBrand = true }: { item: Item; showBrand?: boolean }) {
  const n = item.nutrition;
  const variant = item.variant_label !== 'Standard' ? item.variant_label : null;
  return (
    <View style={styles.row}>
      <Link href={{ pathname: '/produit/[id]', params: { id: item.product_id } }} asChild>
        <Pressable
          accessibilityRole="link"
          accessibilityLabel={`${item.product_name}${variant ? ` ${variant}` : ''}, ${item.brand.name}, ${formatValue(n.energy_kcal, 'kcal')} kilocalories`}
          style={styles.link}
        >
          <ProductThumb imageUrl={item.image_url} category={item.category} size={56} />
          <View style={styles.main}>
            {showBrand ? <Text style={styles.brand}>{item.brand.name}</Text> : null}
            <Text style={styles.name} numberOfLines={2}>
              {item.product_name}
            </Text>
            <Text style={styles.macros}>
              {variant ? <Text style={styles.variant}>{`${variant}${GAP}`}</Text> : null}
              <Text style={{ color: colors.protein, fontFamily: fonts.bodyBold }}>
                {`Prot. ${formatValue(n.protein_g, 'g')} g`}
              </Text>
              {`${GAP}Gluc. ${formatValue(n.carbs_g, 'g')} g${GAP}Lip. ${formatValue(n.fat_g, 'g')} g`}
            </Text>
          </View>
          <View style={styles.energy}>
            <Text style={styles.kcal}>{formatValue(n.energy_kcal, 'kcal')}</Text>
            <Text style={styles.kcalUnit}>{n.basis === 'per_100g' ? 'kcal / 100 g' : 'kcal'}</Text>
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
    paddingVertical: space.md,
    paddingLeft: space.md,
  },
  main: { flex: 1, gap: 2 },
  brand: { fontFamily: fonts.bodyMedium, fontSize: 12, color: colors.inkSoft },
  name: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink, lineHeight: 20 },
  variant: { fontFamily: fonts.bodyMedium, color: colors.ink },
  macros: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft },
  energy: { alignItems: 'flex-end', minWidth: 64 },
  kcal: { fontFamily: fonts.figure, fontSize: 30, lineHeight: 32, color: colors.ink },
  kcalUnit: { fontFamily: fonts.body, fontSize: 11, color: colors.inkSoft },
});
