/** A food the catalog lacks, with nutrition the AI estimated per reference. */
export interface NewFood {
  name: string;
  unit_amount: number;
  unit_type: string;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  sugars_g?: number;
  saturated_fat_g?: number;
  fiber_g?: number;
  salt_g?: number;
}

export interface ImportedFoodItem {
  /** Amount, unit and food as the AI read them. */
  source_text: string;
  /** The saved food it matched; null means `new_food` gets created. */
  food_id: string | null;
  food_name: string | null;
  food_unit_label: string | null;
  new_food: NewFood | null;
  /** In the food's own unit: 120 for a food measured per 100 g. */
  quantity_amount: number;
  quantity_unit: string | null;
  /** The document's amount did not convert: a placeholder to check. */
  quantity_unclear: boolean;
  quantity_label: string | null;
  /** The AI's weight estimate, to convert when the food is swapped. */
  grams: number | null;
  /** Items sharing it are options of one another ("arroz o pasta"). */
  alternative_group: string | null;
}

export interface ImportedMeal {
  name: string;
  /** "HH:MM:SS" */
  time_of_day: string | null;
  notes: string | null;
  /** Meals sharing it are versions of the same moment of the day. */
  alternative_group: string | null;
  items: ImportedFoodItem[];
}

/** Goes out as the preview and comes back, corrected, as the confirmation. */
export interface DietImportDraft {
  title: string;
  notes: string | null;
  meals: ImportedMeal[];
}
