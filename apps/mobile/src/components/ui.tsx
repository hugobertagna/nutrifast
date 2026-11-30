import { Image } from 'expo-image';
import type { ReactNode } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View, type ViewStyle } from 'react-native';

import type { Category } from '../api/client';
import { CATEGORY_EMOJI } from '../lib/nutrition';
import { colors, fonts, MAX_WIDTH, radius, space } from '../theme';

/** Centered content column, full width on phones. */
export function Column({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  return <View style={[styles.column, style]}>{children}</View>;
}

export function Chip({
  label,
  selected,
  onPress,
  count,
}: {
  label: string;
  selected?: boolean;
  onPress: () => void;
  count?: number;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed, hovered }: { pressed: boolean; hovered?: boolean }) => [
        styles.chip,
        selected && styles.chipSelected,
        (pressed || hovered) && !selected && styles.chipHover,
      ]}
    >
      <Text style={[styles.chipText, selected && styles.chipTextSelected]}>
        {label}
        {count != null ? <Text style={styles.chipCount}> {count}</Text> : null}
      </Text>
    </Pressable>
  );
}

export function ChipRow({ children }: { children: ReactNode }) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipRow}>
      {children}
    </ScrollView>
  );
}

/** Product picture: the brand's image when available, otherwise a category glyph. */
export function ProductThumb({
  imageUrl,
  category,
  size,
}: {
  imageUrl?: string | null;
  category: Category;
  size: number;
}) {
  if (imageUrl) {
    return (
      <View style={[styles.thumb, { width: size, height: size }]}>
        <Image
          source={{ uri: imageUrl }}
          style={{ width: size * 0.9, height: size * 0.9 }}
          contentFit="contain"
          transition={150}
          accessibilityIgnoresInvertColors
        />
      </View>
    );
  }
  return (
    <View style={[styles.thumb, styles.thumbGlyph, { width: size, height: size }]}>
      <Text style={{ fontSize: size * 0.46 }} accessibilityElementsHidden>
        {CATEGORY_EMOJI[category]}
      </Text>
    </View>
  );
}

/** Screen title with the thick black bar of a nutrition table under it. */
export function ScreenTitle({ title, subtitle, size = 'lg' }: { title: string; subtitle?: string; size?: 'lg' | 'xl' }) {
  return (
    <View style={styles.titleBlock}>
      <Text style={[styles.title, size === 'xl' && styles.titleXl]} accessibilityRole="header">
        {title}
      </Text>
      <View style={styles.titleBar} />
      {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
    </View>
  );
}

/** Calorie figure with a highlighter mark behind it. */
export function Kcal({ value, size = 30, unit }: { value: string; size?: number; unit?: string }) {
  return (
    <View style={styles.kcalWrap}>
      <View>
        <View style={[styles.kcalMark, { height: size * 0.5, bottom: size * 0.1 }]} />
        <Text style={[styles.kcal, { fontSize: size, lineHeight: size * 1.05 }]}>{value}</Text>
      </View>
      {unit ? <Text style={styles.kcalUnit}>{unit}</Text> : null}
    </View>
  );
}

export function Message({ title, body }: { title: string; body?: string }) {
  return (
    <View style={styles.message}>
      <Text style={styles.messageTitle}>{title}</Text>
      {body ? <Text style={styles.messageBody}>{body}</Text> : null}
    </View>
  );
}

export const DISCLAIMER =
  "Valeurs indicatives, issues des informations publiées par l'enseigne. Les recettes peuvent varier. " +
  "Se référer à l'enseigne pour toute information officielle, notamment sur les allergènes.";

const styles = StyleSheet.create({
  column: { width: '100%', maxWidth: MAX_WIDTH, alignSelf: 'center', paddingHorizontal: space.lg },
  chipRow: { gap: space.sm, paddingVertical: space.xs, paddingRight: space.lg },
  chip: {
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.surface,
    borderRadius: radius.pill,
    paddingVertical: 7,
    paddingHorizontal: 14,
  },
  chipHover: { borderColor: colors.inkFaint },
  chipSelected: { backgroundColor: colors.ink, borderColor: colors.ink },
  chipText: { fontFamily: fonts.bodyMedium, fontSize: 14, color: colors.ink },
  chipTextSelected: { color: colors.mustard },
  chipCount: { fontFamily: fonts.body, color: colors.inkFaint },
  titleBlock: { gap: space.sm },
  title: { fontFamily: fonts.display, fontSize: 44, lineHeight: 44, color: colors.ink, letterSpacing: -0.5 },
  titleXl: { fontSize: 68, lineHeight: 64, letterSpacing: -1 },
  titleBar: { height: 8, backgroundColor: colors.ink, borderRadius: 1 },
  subtitle: { fontFamily: fonts.body, fontSize: 15, lineHeight: 21, color: colors.inkSoft, maxWidth: 560 },
  kcalWrap: { alignItems: 'flex-end' },
  kcalMark: {
    position: 'absolute',
    left: -4,
    right: -4,
    backgroundColor: colors.mustard,
    borderRadius: 3,
    transform: [{ rotate: '-2deg' }],
  },
  kcal: { fontFamily: fonts.figure, color: colors.ink },
  kcalUnit: { fontFamily: fonts.body, fontSize: 11, color: colors.inkSoft },
  thumb: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  thumbGlyph: { backgroundColor: colors.tray },
  message: { paddingVertical: space.xxl, alignItems: 'center', gap: space.sm },
  messageTitle: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink, textAlign: 'center' },
  messageBody: { fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft, textAlign: 'center', maxWidth: 420 },
});
