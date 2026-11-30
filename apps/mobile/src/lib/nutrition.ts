import type { Category, Nutrition, Variant } from '../api/client';

/** EU reference intakes for an average adult (Regulation 1169/2011, annex XIII). */
export const REFERENCE_INTAKES = {
  energy_kcal: 2000,
  fat_g: 70,
  sat_fat_g: 20,
  carbs_g: 260,
  sugars_g: 90,
  protein_g: 50,
  salt_g: 6,
} as const;

export type Level = 'low' | 'medium' | 'high';

type Thresholds = { low: number; high: number };

/** UK FSA front-of-pack thresholds, per 100 g (food) or per 100 ml (drinks). */
const FOOD: Record<'fat_g' | 'sat_fat_g' | 'sugars_g' | 'salt_g', Thresholds> = {
  fat_g: { low: 3, high: 17.5 },
  sat_fat_g: { low: 1.5, high: 5 },
  sugars_g: { low: 5, high: 22.5 },
  salt_g: { low: 0.3, high: 1.5 },
};
const DRINK: typeof FOOD = {
  fat_g: { low: 1.5, high: 8.75 },
  sat_fat_g: { low: 0.75, high: 2.5 },
  sugars_g: { low: 2.5, high: 11.25 },
  salt_g: { low: 0.3, high: 0.75 },
};

export const LEVEL_NUTRIENTS = [
  { key: 'fat_g', label: 'Matières grasses' },
  { key: 'sat_fat_g', label: 'Acides gras saturés' },
  { key: 'sugars_g', label: 'Sucres' },
  { key: 'salt_g', label: 'Sel' },
] as const;

export function levelOf(
  key: keyof typeof FOOD,
  per100: number | null | undefined,
  category: Category,
): Level | null {
  if (per100 == null) return null;
  const table = category === 'boisson_froide' || category === 'boisson_chaude' ? DRINK : FOOD;
  const { low, high } = table[key];
  if (per100 <= low) return 'low';
  if (per100 > high) return 'high';
  return 'medium';
}

export const LEVEL_LABEL: Record<Level, string> = { low: 'faible', medium: 'moyen', high: 'élevé' };

/** French number formatting with label-style rounding (EU guidance on nutrition labelling). */
export function formatValue(value: number | null | undefined, kind: 'kcal' | 'g' | 'salt'): string {
  if (value == null) return '–';
  let rounded: number;
  if (kind === 'kcal') rounded = Math.round(value);
  else if (kind === 'salt') rounded = value < 1 ? Math.round(value * 100) / 100 : Math.round(value * 10) / 10;
  else rounded = value < 10 ? Math.round(value * 10) / 10 : Math.round(value);
  return String(rounded).replace('.', ',');
}

export function percentOfIntake(value: number | null | undefined, key: keyof typeof REFERENCE_INTAKES): number | null {
  if (value == null) return null;
  return Math.round((value / REFERENCE_INTAKES[key]) * 100);
}

export function hasFlag(n: Nutrition, flag: string, field: string): boolean {
  return (n.flags?.[flag] ?? []).includes(field);
}

export const CATEGORY_LABEL: Record<Category, string> = {
  burger: 'Burgers',
  sandwich_wrap: 'Wraps & sandwichs',
  poulet: 'Poulet',
  tacos: 'Tacos',
  pizza: 'Pizzas',
  salade: 'Salades',
  accompagnement: 'Accompagnements',
  sauce: 'Sauces',
  boisson_froide: 'Boissons fraîches',
  boisson_chaude: 'Boissons chaudes',
  dessert: 'Desserts',
  glace: 'Glaces',
  petit_dejeuner: 'Petit-déjeuner',
  enfant: 'Enfant',
  composant: 'Composants',
  autre: 'Plats & autres',
};

export const CATEGORY_EMOJI: Record<Category, string> = {
  burger: '🍔',
  sandwich_wrap: '🌯',
  poulet: '🍗',
  tacos: '🌮',
  pizza: '🍕',
  salade: '🥗',
  accompagnement: '🍟',
  sauce: '🥫',
  boisson_froide: '🥤',
  boisson_chaude: '☕',
  dessert: '🍩',
  glace: '🍦',
  petit_dejeuner: '🥐',
  enfant: '🧸',
  composant: '🧩',
  autre: '🍽️',
};

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return 'date inconnue';
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`;
}

const SIZE_ORDER = ['XS', 'S', 'M', 'L', 'XL', 'NA'];

/** Smallest to largest: size code, then volume / piece count / diameter. */
export function sortVariants(variants: Variant[]): Variant[] {
  const amount = (v: Variant) => Number(v.attributes.volume_cl ?? v.attributes.pieces ?? v.attributes.diametre_cm ?? 0);
  return [...variants].sort(
    (a, b) =>
      SIZE_ORDER.indexOf(a.size_code) - SIZE_ORDER.indexOf(b.size_code) ||
      amount(a) - amount(b) ||
      a.label.localeCompare(b.label),
  );
}

/** "1496" -> "1 496" (French thousands separator, a plain space every font has). */
export function formatCount(n: number): string {
  return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
}
