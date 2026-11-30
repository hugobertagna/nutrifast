/**
 * Design tokens. The look borrows from the regulatory nutrition label: ink on a cool paper
 * background, condensed figures, and colour used only to encode nutrient levels.
 */
export const colors = {
  bg: '#EEF1F4',
  surface: '#FFFFFF',
  ink: '#16202B',
  inkSoft: '#56626F',
  inkFaint: '#8A95A1',
  line: '#D8DEE4',
  mustard: '#F2B705',
  mustardSoft: '#FFF4CC',
  low: '#2E8B57',
  lowSoft: '#E1F3E8',
  medium: '#C98204',
  mediumSoft: '#FCEFD3',
  high: '#C23B3B',
  highSoft: '#F9E0E0',
  protein: '#2B5DAA',
  carbs: '#C98204',
  fat: '#8C4FB0',
} as const;

export const fonts = {
  figure: 'BarlowCondensed_700Bold',
  figureMedium: 'BarlowCondensed_600SemiBold',
  display: 'BarlowCondensed_800ExtraBold',
  body: 'Barlow_400Regular',
  bodyMedium: 'Barlow_500Medium',
  bodyBold: 'Barlow_600SemiBold',
} as const;

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const;

export const radius = { sm: 6, md: 10, lg: 16, pill: 999 } as const;

/** Content column width on large screens. */
export const MAX_WIDTH = 760;
