"""A diet read from a document, shown to the trainer before anything is saved.

Same round trip as a routine: the preview goes out, comes back corrected, and
only then are the missing foods, the meals, the menu and the plan created.
"""

import uuid
from datetime import time

from pydantic import BaseModel, Field, model_validator

from app.schemas.food import NutritionFacts


class NewFood(NutritionFacts):
    """A food the catalog lacks, with nutrition the AI estimated per reference."""

    name: str = Field(min_length=1, max_length=255)
    unit_amount: float = Field(gt=0)
    unit_type: str = Field(min_length=1, max_length=30)


class ImportedFoodItem(BaseModel):
    # As the document wrote it ("120gramos de avena").
    source_text: str
    # The saved food it matched; null means `new_food` gets created.
    food_id: uuid.UUID | None = None
    food_name: str | None = None
    # The matched food's reference quantity ("100 g", "1 unidad").
    food_unit_label: str | None = None
    new_food: NewFood | None = None
    # In the food's own unit: 120 for a food measured per 100 g.
    quantity_amount: float = Field(gt=0)
    # That unit ("g", "unidad"), for display; the food decides it on save.
    quantity_unit: str | None = None
    # The document's amount did not convert to the food's unit: a placeholder
    # the trainer has to check.
    quantity_unclear: bool = False
    quantity_label: str | None = None
    # The AI's estimate of the weight, so a food swapped for one measured by
    # weight can take its amount from it.
    grams: float | None = None
    # Items sharing it are "o"/"or" options of one another.
    alternative_group: str | None = None

    @model_validator(mode="after")
    def check_food_or_new_food(self) -> "ImportedFoodItem":
        if self.food_id is None and self.new_food is None:
            raise ValueError("An item needs a saved food or a new one")
        if self.food_id is not None:
            self.new_food = None
        return self


class ImportedMeal(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    time_of_day: time | None = None
    notes: str | None = None
    # Meals sharing it are alternatives for the same moment of the day
    # (the pre-workout meal on training days, another one on rest days).
    alternative_group: str | None = None
    items: list[ImportedFoodItem] = Field(min_length=1)


class DietImportDraft(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    notes: str | None = None
    meals: list[ImportedMeal] = Field(min_length=1)
