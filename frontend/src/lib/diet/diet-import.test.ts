import type { Food } from "@/types/diet";
import type { DietImportDraft, ImportedFoodItem } from "@/types/diet-import";
import {
  blockingProblem,
  newFoodNames,
  newFoodsWithoutCalories,
  updateItem,
  withAmount,
  withCatalogFood,
} from "./diet-import";

function item(overrides: Partial<ImportedFoodItem> = {}): ImportedFoodItem {
  return {
    source_text: "1 unidad · Plátano",
    food_id: null,
    food_name: null,
    food_unit_label: null,
    new_food: {
      name: "Plátano",
      unit_amount: 1,
      unit_type: "unidad",
      calories: 107,
      protein_g: 1.3,
      carbs_g: 27,
      fat_g: 0.4,
    },
    quantity_amount: 1,
    quantity_unit: "unidad",
    quantity_unclear: false,
    quantity_label: "1 unidad",
    grams: 120,
    alternative_group: null,
    ...overrides,
  };
}

function food(overrides: Partial<Food> = {}): Food {
  return {
    id: "banana",
    name: "Plátano",
    category: "Fruta",
    subcategory: null,
    unit_amount: 100,
    unit_type: "g",
    unit_label: "100 g",
    slug: null,
    source: "seed",
    calories: 89,
    protein_g: 1.1,
    carbs_g: 22.8,
    sugars_g: 12,
    fat_g: 0.3,
    saturated_fat_g: 0.1,
    fiber_g: 2.6,
    salt_g: 0,
    ...overrides,
  };
}

function draft(...items: ImportedFoodItem[]): DietImportDraft {
  return {
    title: "Dieta enero",
    notes: null,
    meals: [
      {
        name: "Desayuno",
        time_of_day: null,
        notes: null,
        alternative_group: null,
        items,
      },
    ],
  };
}

describe("withCatalogFood", () => {
  it("takes the weight estimate for a food measured by weight", () => {
    const updated = withCatalogFood(item(), food());

    expect(updated.food_id).toBe("banana");
    expect(updated.new_food).toBeNull();
    expect(updated.quantity_amount).toBe(120);
    expect(updated.quantity_unit).toBe("g");
  });

  it("keeps the amount when the unit is the same", () => {
    const updated = withCatalogFood(
      item({ quantity_amount: 2 }),
      food({ unit_amount: 1, unit_type: "unidad", unit_label: "1 unidad" }),
    );

    expect(updated.quantity_amount).toBe(2);
  });

  it("falls back to one reference quantity when nothing converts", () => {
    const updated = withCatalogFood(
      item({ grams: null }),
      food({ unit_amount: 1, unit_type: "cazo", unit_label: "1 cazo" }),
    );

    expect(updated.quantity_amount).toBe(1);
    expect(updated.quantity_unclear).toBe(true);
  });

  it("an amount typed by the trainer is no longer in doubt", () => {
    const updated = withAmount(item({ quantity_unclear: true }), 2);

    expect(updated.quantity_unclear).toBe(false);
  });
});

describe("updateItem", () => {
  it("changes only the item at the path", () => {
    const original = draft(item(), item({ quantity_amount: 3 }));

    const updated = updateItem(original, { meal: 0, item: 1 }, (i) =>
      withAmount(i, 5),
    );

    expect(updated.meals[0].items.map((i) => i.quantity_amount)).toEqual([
      1, 5,
    ]);
    expect(original.meals[0].items[1].quantity_amount).toBe(3);
  });
});

describe("newFoodNames", () => {
  it("lists each new food once and skips the matched ones", () => {
    const names = newFoodNames(
      draft(item(), item(), item({ food_id: "x", new_food: null })),
    );

    expect(names).toEqual(["Plátano"]);
  });
});

describe("blockingProblem", () => {
  it("is null for a draft ready to create", () => {
    expect(blockingProblem(draft(item()))).toBeNull();
  });

  it("asks for an amount", () => {
    expect(blockingProblem(draft(item({ quantity_amount: 0 })))).toContain(
      "cantidad",
    );
  });
});

describe("newFoodsWithoutCalories", () => {
  it("lists the new foods the AI left at zero calories", () => {
    const empty = item({
      new_food: {
        name: "Viena de pan",
        unit_amount: 100,
        unit_type: "g",
        calories: 0,
        protein_g: 0,
        carbs_g: 0,
        fat_g: 0,
      },
    });

    expect(newFoodsWithoutCalories(draft(item(), empty, empty))).toEqual([
      "Viena de pan",
    ]);
  });
});
