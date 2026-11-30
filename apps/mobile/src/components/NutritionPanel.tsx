import { StyleSheet, Text, View } from 'react-native';

import type { Category, Nutrition } from '../api/client';
import {
  formatValue,
  hasFlag,
  LEVEL_LABEL,
  LEVEL_NUTRIENTS,
  levelOf,
  percentOfIntake,
  REFERENCE_INTAKES,
  type Level,
} from '../lib/nutrition';
import { colors, fonts, radius, space } from '../theme';

const ROWS: { key: keyof Nutrition; label: string; kind: 'g' | 'salt'; indent?: boolean; ri?: keyof typeof REFERENCE_INTAKES }[] = [
  { key: 'fat_g', label: 'Matières grasses', kind: 'g', ri: 'fat_g' },
  { key: 'sat_fat_g', label: 'dont acides gras saturés', kind: 'g', indent: true, ri: 'sat_fat_g' },
  { key: 'carbs_g', label: 'Glucides', kind: 'g', ri: 'carbs_g' },
  { key: 'sugars_g', label: 'dont sucres', kind: 'g', indent: true, ri: 'sugars_g' },
  { key: 'fiber_g', label: 'Fibres', kind: 'g' },
  { key: 'protein_g', label: 'Protéines', kind: 'g', ri: 'protein_g' },
  { key: 'salt_g', label: 'Sel', kind: 'salt', ri: 'salt_g' },
];

const MACROS = [
  { key: 'protein_g', label: 'Protéines', color: colors.protein, ri: 'protein_g' },
  { key: 'carbs_g', label: 'Glucides', color: colors.carbs, ri: 'carbs_g' },
  { key: 'fat_g', label: 'Lipides', color: colors.fat, ri: 'fat_g' },
] as const;

function shown(n: Nutrition, key: keyof Nutrition, kind: 'g' | 'salt'): string {
  const value = n[key] as number | null;
  const prefix = hasFlag(n, 'lt_bound', key) ? '< ' : '';
  return value == null ? '–' : `${prefix}${formatValue(value, kind)} g`;
}

/** Big energy figure, macro bars and the full label-style table for one basis. */
export function NutritionPanel({
  nutrition: n,
  servingG,
  servingEstimated,
}: {
  nutrition: Nutrition;
  servingG?: number | null;
  servingEstimated?: boolean;
}) {
  const perServing = n.basis === 'per_serving';
  const energyRi = perServing ? percentOfIntake(n.energy_kcal, 'energy_kcal') : null;
  return (
    <View style={styles.panel}>
      <View style={styles.energy}>
        <View>
          <View style={styles.kcalMark} />
          <Text style={styles.kcal} accessibilityLabel={`${formatValue(n.energy_kcal, 'kcal')} kilocalories`}>
            {formatValue(n.energy_kcal, 'kcal')}
          </Text>
        </View>
        <View>
          <Text style={styles.kcalUnit}>kcal {perServing ? 'par portion' : 'pour 100 g'}</Text>
          <Text style={styles.kj}>
            {formatValue(n.energy_kj, 'kcal')} kJ
            {energyRi != null ? `  ·  ${energyRi} % des apports de référence` : ''}
          </Text>
          {perServing && servingG ? (
            <Text style={styles.kj}>
              {servingEstimated
                ? `Portion d'environ ${Math.round(servingG)} g (estimée)`
                : `Portion de ${Math.round(servingG)} g`}
            </Text>
          ) : null}
        </View>
      </View>

      <View style={styles.macros}>
        {MACROS.map((m) => {
          const value = n[m.key];
          const pct = perServing ? percentOfIntake(value, m.ri) : null;
          return (
            <View key={m.key} style={styles.macro}>
              <Text style={styles.macroValue}>{shown(n, m.key, 'g')}</Text>
              <Text style={styles.macroLabel}>{m.label}</Text>
              <View style={styles.track}>
                <View
                  style={[
                    styles.fill,
                    { backgroundColor: m.color, width: `${Math.min(100, pct ?? Math.min(100, (value ?? 0) * 2))}%` },
                  ]}
                />
              </View>
              {pct != null ? <Text style={styles.macroPct}>{pct} % AR</Text> : null}
            </View>
          );
        })}
      </View>

      <View style={styles.table} accessibilityRole="summary">
        <View style={[styles.tr, styles.thead]}>
          <Text style={[styles.th, { flex: 1 }]}>{perServing ? 'Par portion' : 'Pour 100 g'}</Text>
          {perServing ? <Text style={[styles.th, styles.pctCol]}>% AR*</Text> : null}
        </View>
        {ROWS.map((row) => (
          <View key={row.key} style={styles.tr}>
            <Text style={[styles.td, row.indent && styles.tdIndent]}>{row.label}</Text>
            <Text style={styles.tdValue}>{shown(n, row.key, row.kind)}</Text>
            {perServing ? (
              <Text style={[styles.tdValue, styles.pctCol]}>
                {row.ri ? `${percentOfIntake(n[row.key] as number | null, row.ri) ?? '–'} %` : ''}
              </Text>
            ) : null}
          </View>
        ))}
        {perServing ? (
          <Text style={styles.footnote}>*Apports de référence pour un adulte type (8400 kJ / 2000 kcal).</Text>
        ) : null}
        {n.flags?.derived?.length ? (
          <Text style={styles.footnote}>
            Calculé par NutriFast à partir des valeurs publiées : {n.flags.derived.map(fieldLabel).join(', ')}.
          </Text>
        ) : null}
      </View>
    </View>
  );
}

function fieldLabel(field: string): string {
  return ({ energy_kj: 'énergie en kJ', energy_kcal: 'énergie en kcal', salt_g: 'sel (depuis le sodium)' } as Record<string, string>)[field] ?? field;
}

const LEVEL_STYLE: Record<Level, { bg: string; fg: string }> = {
  low: { bg: colors.lowSoft, fg: colors.low },
  medium: { bg: colors.mediumSoft, fg: colors.medium },
  high: { bg: colors.highSoft, fg: colors.high },
};

/** Traffic-light levels computed per 100 g (UK FSA thresholds). */
export function LevelChips({ per100, category }: { per100: Nutrition; category: Category }) {
  const levels = LEVEL_NUTRIENTS.map((n) => ({ ...n, level: levelOf(n.key, per100[n.key], category) })).filter(
    (n) => n.level != null,
  );
  if (!levels.length) return null;
  return (
    <View style={styles.levels}>
      {levels.map(({ key, label, level }) => {
        const s = LEVEL_STYLE[level as Level];
        return (
          <View key={key} style={[styles.level, { backgroundColor: s.bg }]}>
            <View style={[styles.dot, { backgroundColor: s.fg }]} />
            <Text style={[styles.levelText, { color: s.fg }]}>
              {label} <Text style={styles.levelStrong}>{LEVEL_LABEL[level as Level]}</Text>
            </Text>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { gap: space.lg },
  energy: { flexDirection: 'row', alignItems: 'flex-end', gap: space.md },
  kcal: { fontFamily: fonts.display, fontSize: 80, lineHeight: 80, color: colors.ink },
  kcalMark: {
    position: 'absolute',
    left: -6,
    right: -6,
    bottom: 8,
    height: 38,
    borderRadius: 4,
    backgroundColor: colors.mustard,
    transform: [{ rotate: '-2deg' }],
  },
  kcalUnit: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink },
  kj: { fontFamily: fonts.body, fontSize: 13, color: colors.inkSoft },
  macros: { flexDirection: 'row', gap: space.md },
  macro: { flex: 1, gap: 4 },
  macroValue: { fontFamily: fonts.figure, fontSize: 26, color: colors.ink },
  macroLabel: { fontFamily: fonts.bodyMedium, fontSize: 13, color: colors.inkSoft },
  track: { height: 6, backgroundColor: colors.bg, borderRadius: radius.pill, overflow: 'hidden' },
  fill: { height: 6, borderRadius: radius.pill },
  macroPct: { fontFamily: fonts.body, fontSize: 12, color: colors.inkFaint },
  table: { borderTopWidth: 3, borderTopColor: colors.ink, paddingTop: space.xs },
  thead: { borderBottomWidth: 1, borderBottomColor: colors.ink },
  tr: {
    flexDirection: 'row',
    alignItems: 'baseline',
    paddingVertical: 8,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.line,
  },
  th: { fontFamily: fonts.bodyBold, fontSize: 13, color: colors.ink },
  td: { flex: 1, fontFamily: fonts.bodyMedium, fontSize: 15, color: colors.ink },
  tdIndent: { paddingLeft: space.lg, fontFamily: fonts.body, color: colors.inkSoft },
  tdValue: { fontFamily: fonts.figureMedium, fontSize: 17, color: colors.ink, minWidth: 70, textAlign: 'right' },
  pctCol: { minWidth: 56, textAlign: 'right' },
  footnote: { fontFamily: fonts.body, fontSize: 12, color: colors.inkFaint, marginTop: space.sm },
  levels: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  level: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 6, paddingHorizontal: 10, borderRadius: radius.pill },
  dot: { width: 8, height: 8, borderRadius: 4 },
  levelText: { fontFamily: fonts.body, fontSize: 13 },
  levelStrong: { fontFamily: fonts.bodyBold },
});
