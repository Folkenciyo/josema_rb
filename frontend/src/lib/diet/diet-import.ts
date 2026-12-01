import type { Food } from "@/types/diet";
import type { DietImportDraft, ImportedFoodItem } from "@/types/diet-import";

const WEIGHT_UNITS = new Set(["g", "ml"]);

/** Where a food sits in the draft: meal and position. */
export interface ItemPath {
  meal: number;
  item: number;
}

export function updateItem(
  draft: DietImportDraft,
  path: ItemPath,
  update: (item: ImportedFoodItem) => ImportedFoodItem,
): DietImportDraft {
  return {
    ...draft,
    meals: draft.meals.map((meal, m) =>
      m !== path.meal
        ? meal
        : {
            ...meal,
            items: meal.items.map((item, i) =>
              i === path.item ? update(item) : item,
            ),
          },
    ),
  };
}

/**
 * The same amount in the chosen food's unit: kept when the unit is the same,
 * taken from the weight estimate when it is measured by weight, and left at
 * one piece otherwise for the trainer to adjust.
 */
function amountIn(
  item: ImportedFoodItem,
  food: Food,
): { amount: number; unclear: boolean } {
  if (item.quantity_unit === food.unit_type) {
    return { amount: item.quantity_amount, unclear: item.quantity_unclear };
  }
  if (WEIGHT_UNITS.has(food.unit_type) && item.grams) {
    return { amount: item.grams, unclear: false };
  }
  return { amount: food.unit_amount, unclear: true };
}

export function withCatalogFood(
  item: ImportedFoodItem,
  food: Food,
): ImportedFoodItem {
  const { amount, unclear } = amountIn(item, food);
  return {
    ...item,
    food_id: food.id,
    food_name: food.name,
    food_unit_label: food.unit_label,
    new_food: null,
    quantity_amount: amount,
    quantity_unit: food.unit_type,
    quantity_unclear: unclear,
  };
}

export function withAmount(
  item: ImportedFoodItem,
  amount: number,
): ImportedFoodItem {
  return { ...item, quantity_amount: amount, quantity_unclear: false };
}

export function withNewFoodName(
  item: ImportedFoodItem,
  name: string,
): ImportedFoodItem {
  return item.new_food
    ? { ...item, new_food: { ...item.new_food, name } }
    : item;
}

function allItems(draft: DietImportDraft): ImportedFoodItem[] {
  return draft.meals.flatMap((meal) => meal.items);
}

/** Distinct foods to create: the same one in two meals is created once. */
export function newFoodNames(draft: DietImportDraft): string[] {
  const seen = new Map<string, string>();
  for (const item of allItems(draft)) {
    const name = item.food_id === null ? item.new_food?.name.trim() : null;
    if (name && !seen.has(name.toLowerCase())) {
      seen.set(name.toLowerCase(), name);
    }
  }
  return [...seen.values()];
}

/** Why the draft cannot be created yet, or null when it can. */
export function blockingProblem(draft: DietImportDraft): string | null {
  if (!draft.title.trim()) {
    return "Ponle un título a la dieta.";
  }
  const items = allItems(draft);
  if (items.length === 0) {
    return "La IA no ha encontrado ningún alimento en el documento.";
  }
  const unnamed = items.find(
    (item) => item.food_id === null && !item.new_food?.name.trim(),
  );
  if (unnamed) {
    return `Falta el nombre del alimento nuevo «${unnamed.source_text}».`;
  }
  const empty = items.find((item) => !(item.quantity_amount > 0));
  if (empty) {
    return `Falta la cantidad de «${empty.food_name ?? empty.source_text}».`;
  }
  return null;
}

/**
 * New foods the AI gave no calories to. Some are right at zero (a capsule,
 * salt); the rest would add nothing to the totals until someone fills them in.
 */
export function newFoodsWithoutCalories(draft: DietImportDraft): string[] {
  const names = allItems(draft)
    .filter(
      (item) =>
        item.food_id === null && item.new_food && !item.new_food.calories,
    )
    .map((item) => item.new_food?.name.trim() ?? "");
  return [...new Set(names)].filter(Boolean);
}
