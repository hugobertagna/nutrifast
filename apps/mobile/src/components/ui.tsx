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
  chipTextSelected: { color: colors.surface },
  chipCount: { fontFamily: fonts.body, color: colors.inkFaint },
  thumb: {
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  thumbGlyph: { backgroundColor: colors.mustardSoft },
  message: { paddingVertical: space.xxl, alignItems: 'center', gap: space.sm },
  messageTitle: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink, textAlign: 'center' },
  messageBody: { fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft, textAlign: 'center', maxWidth: 420 },
});
