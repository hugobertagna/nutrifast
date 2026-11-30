/**
 * Menu suggestions and rankings computed from a brand's products (per-portion values only:
 * per-100 g figures cannot be added up into a meal).
 */
import type { Category, Item } from '../api/client';

export const MAIN_CATEGORIES: Category[] = ['burger', 'sandwich_wrap', 'poulet', 'tacos', 'pizza', 'salade', 'autre'];
const SIDE_CATEGORIES: Category[] = ['accompagnement'];
const DRINK_CATEGORIES: Category[] = ['boisson_froide'];

/** A main dish must look like a meal: enough energy and protein to stand on its own. */
export const MIN_MAIN_KCAL = 250;
export const MIN_MAIN_PROTEIN_G = 15;
/** Energy cap of a "protein" menu, and how much energy one gram of protein is worth trading. */
export const PROTEIN_MENU_MAX_KCAL = 900;
const KCAL_PER_PROTEIN_G = 25;

export type MenuKind = 'light' | 'protein';

export type Menu = {
  kind: MenuKind;
  items: Item[];
  kcal: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
};

const kcal = (i: Item) => i.nutrition.energy_kcal ?? 0;
const protein = (i: Item) => i.nutrition.protein_g ?? 0;

function usable(items: Item[]): Item[] {
  return items.filter(
    (i) => i.nutrition.basis === 'per_serving' && i.nutrition.energy_kcal != null && i.nutrition.protein_g != null,
  );
}

function total(kind: MenuKind, items: Item[]): Menu {
  const sum = (f: (i: Item) => number | null | undefined) =>
    Math.round(items.reduce((acc, i) => acc + (f(i) ?? 0), 0) * 10) / 10;
  return {
    kind,
    items,
    kcal: Math.round(sum((i) => i.nutrition.energy_kcal)),
    protein_g: sum((i) => i.nutrition.protein_g),
    carbs_g: sum((i) => i.nutrition.carbs_g),
    fat_g: sum((i) => i.nutrition.fat_g),
  };
}

function lightest(items: Item[]): Item | undefined {
  return [...items].sort((a, b) => kcal(a) - kcal(b) || a.product_name.localeCompare(b.product_name))[0];
}

export function mains(items: Item[]): Item[] {
  return usable(items).filter(
    (i) => MAIN_CATEGORIES.includes(i.category) && kcal(i) >= MIN_MAIN_KCAL && protein(i) >= MIN_MAIN_PROTEIN_G,
  );
}

/**
 * Up to `count` menus of each kind, each with a different main dish.
 * - light: main + lightest side + lightest drink, lowest total energy first;
 * - protein: main + optional side + lightest drink under the energy cap, best protein for the energy.
 */
export function suggestMenus(items: Item[], count = 3): { light: Menu[]; protein: Menu[] } {
  const ok = usable(items);
  const mainDishes = mains(items);
  const sides = ok.filter((i) => SIDE_CATEGORIES.includes(i.category));
  const drink = lightest(ok.filter((i) => DRINK_CATEGORIES.includes(i.category)));
  const side = lightest(sides);
  const extras = (list: (Item | undefined)[]) => list.filter((i): i is Item => i !== undefined);

  const light = mainDishes
    .map((m) => total('light', extras([m, side, drink])))
    .sort((a, b) => a.kcal - b.kcal || b.protein_g - a.protein_g)
    .slice(0, count);

  const score = (m: Menu) => m.protein_g - m.kcal / KCAL_PER_PROTEIN_G;
  const protein = mainDishes
    .map((m) => {
      const options = [undefined, ...sides].map((s) => total('protein', extras([m, s, drink])));
      const fitting = options.filter((o) => o.kcal <= PROTEIN_MENU_MAX_KCAL);
      return fitting.sort((a, b) => score(b) - score(a))[0];
    })
    .filter((m): m is Menu => m !== undefined)
    .sort((a, b) => score(b) - score(a))
    .slice(0, count);

  return { light, protein };
}

export type Ranking = {
  key: string;
  title: string;
  caption: string;
  items: Item[];
};

/** Short "best of" lists for a brand. */
export function rankings(items: Item[], count = 5): Ranking[] {
  const ok = usable(items);
  const mainDishes = mains(items);
  const ratio = (i: Item) => i.protein_pct ?? 0;
  const lists: Ranking[] = [
    {
      key: 'protein',
      title: 'Les plus protéinés',
      caption: 'Plats classés par part des calories venant des protéines.',
      items: [...mainDishes].sort((a, b) => ratio(b) - ratio(a)).slice(0, count),
    },
    {
      key: 'light',
      title: 'Les plats les plus légers',
      caption: `Plats d'au moins ${MIN_MAIN_KCAL} kcal et ${MIN_MAIN_PROTEIN_G} g de protéines, du moins calorique au plus calorique.`,
      items: [...mainDishes].sort((a, b) => kcal(a) - kcal(b)).slice(0, count),
    },
    {
      key: 'dessert',
      title: 'Les desserts les plus légers',
      caption: 'Desserts et glaces, du moins calorique au plus calorique.',
      items: ok
        .filter((i) => i.category === 'dessert' || i.category === 'glace')
        .sort((a, b) => kcal(a) - kcal(b))
        .slice(0, count),
    },
  ];
  return lists.filter((l) => l.items.length > 0);
}
