import { router, usePathname } from 'expo-router';
import { Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import { useCompare, type Picked } from '../lib/compare';
import { colors, fonts, MAX_WIDTH, radius, space, WIDE } from '../theme';

/** Toggle that adds a product to the comparison (or removes it). */
export function CompareToggle({ product, label = false }: { product: Picked; label?: boolean }) {
  const { isPicked, toggle } = useCompare();
  const on = isPicked(product.id);
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityState={{ checked: on }}
      accessibilityLabel={on ? `Retirer ${product.name} de la comparaison` : `Comparer ${product.name}`}
      onPress={() => toggle(product)}
      hitSlop={8}
      style={({ hovered }: { pressed: boolean; hovered?: boolean }) => [
        styles.toggle,
        label && styles.toggleWide,
        on && styles.toggleOn,
        hovered && !on && styles.toggleHover,
      ]}
    >
      <Text style={[styles.toggleGlyph, on && styles.toggleGlyphOn]}>{on ? '✓' : '⇄'}</Text>
      {label ? (
        <Text style={[styles.toggleText, on && styles.toggleGlyphOn]}>{on ? 'Sélectionné' : 'Comparer'}</Text>
      ) : null}
    </Pressable>
  );
}

/** Floating bar shown while products are picked; opens the comparison once two are. */
export function CompareBar() {
  const { picked, clear } = useCompare();
  const pathname = usePathname();
  const { width } = useWindowDimensions();
  // Clear the tab bar: under the content on phones, beside the sidebar on wide screens.
  const onTab = ['/', '/top', '/enseignes', '/a-propos'].includes(pathname);
  const offset = !onTab ? { left: 0, bottom: 24 } : width >= WIDE ? { left: 180, bottom: 24 } : { left: 0, bottom: 74 };
  if (picked.length === 0 || pathname.startsWith('/comparer')) return null;
  const ready = picked.length === 2;
  return (
    <View style={[styles.barWrap, offset]} pointerEvents="box-none">
      <View style={styles.bar}>
        <View style={{ flex: 1 }}>
          <Text style={styles.barTitle}>{ready ? 'Prêt à comparer' : 'Choisissez un 2e produit'}</Text>
          <Text style={styles.barNames} numberOfLines={1}>
            {picked.map((p) => p.name).join('  vs  ')}
          </Text>
        </View>
        <Pressable accessibilityRole="button" onPress={clear} hitSlop={8} style={styles.barGhost}>
          <Text style={styles.barGhostText}>Vider</Text>
        </Pressable>
        <Pressable
          accessibilityRole="button"
          disabled={!ready}
          onPress={() =>
            router.push({
              pathname: '/comparer',
              params: { a: picked[0].id, b: picked[1].id },
            })
          }
          style={[styles.barCta, !ready && { opacity: 0.4 }]}
        >
          <Text style={styles.barCtaText}>Comparer</Text>
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  toggle: {
    minWidth: 36,
    height: 36,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.line,
    alignItems: 'center',
    justifyContent: 'center',
    flexDirection: 'row',
    gap: space.xs,
    backgroundColor: colors.surface,
  },
  toggleWide: { paddingHorizontal: space.md, alignSelf: 'flex-start' },
  toggleOn: { backgroundColor: colors.ink, borderColor: colors.ink },
  toggleHover: { borderColor: colors.ink },
  toggleGlyph: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink },
  toggleGlyphOn: { color: colors.mustard },
  toggleText: { fontFamily: fonts.bodyBold, fontSize: 14, color: colors.ink },
  barWrap: {
    position: 'absolute',
    right: 0,
    alignItems: 'center',
    paddingHorizontal: space.md,
  },
  bar: {
    width: '100%',
    maxWidth: MAX_WIDTH,
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    backgroundColor: colors.ink,
    borderRadius: radius.md,
    borderWidth: 3,
    borderColor: colors.mustard,
    paddingVertical: space.md,
    paddingHorizontal: space.lg,
    shadowColor: '#000',
    shadowOpacity: 0.2,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  barTitle: { fontFamily: fonts.bodyBold, fontSize: 14, color: colors.mustard },
  barNames: { fontFamily: fonts.body, fontSize: 13, color: '#FFFFFF' },
  barGhost: { paddingHorizontal: space.sm, paddingVertical: space.sm },
  barGhostText: {
    fontFamily: fonts.bodyMedium,
    fontSize: 14,
    color: '#C9D1D9',
  },
  barCta: {
    backgroundColor: colors.mustard,
    borderRadius: radius.pill,
    paddingHorizontal: space.lg,
    paddingVertical: space.sm,
  },
  barCtaText: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink },
});
