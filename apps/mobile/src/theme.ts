/**
 * Design tokens. The look borrows from the regulatory nutrition table (black ink, a thick bar
 * under each title) and from a highlighter pen run over the number people look for first, the
 * calories. Colour otherwise only encodes meaning: nutrient levels and macronutrients.
 */
export const colors = {
  /** Page: a cool tray grey-green, so white product cards and photos stand out. */
  bg: '#F1F2EC',
  surface: '#FFFFFF',
  /** Recessed areas inside a white card (photo wells, ticket backgrounds). */
  tray: '#E7E9E0',
  ink: '#000000',
  inkSoft: '#4B5057',
  inkFaint: '#868C93',
  line: '#D9DCD2',
  /** Highlighter yellow, reserved for calorie figures and the current selection. */
  mustard: '#FFD60A',
  mustardSoft: '#FFF3B0',
  low: '#1E8A4C',
  lowSoft: '#DDF1E4',
  medium: '#B87503',
  mediumSoft: '#FBEDCF',
  high: '#E0361C',
  highSoft: '#FBE1DB',
  protein: '#1F4FD1',
  carbs: '#B87503',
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
export const MAX_WIDTH = 820;

/** Width from which layouts switch to their desktop arrangement. */
export const WIDE = 900;
