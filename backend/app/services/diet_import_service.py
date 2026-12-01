"""Diet documents into diet plans: read, match, show, then create.

A diet document is one day of eating repeated: meals at set times, each a list
of foods with amounts, with "o" between interchangeable options. It becomes a
menu of meal templates assigned to every day of a draft diet plan.
"""

import uuid
from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Client,
    DayOfWeek,
    DietDay,
    DietPlan,
    DietWeek,
    Food,
    MealTemplate,
    MealTemplateItem,
    Menu,
    MenuMeal,
    PlanStatus,
    Trainer,
)
from app.models.food import format_unit_label
from app.repositories import diet_plan_repository
from app.schemas.diet_import import (
    DietImportDraft,
    ImportedFoodItem,
    ImportedMeal,
    NewFood,
)
from app.schemas.food import UNCLASSIFIED_CATEGORY
from app.schemas.meal_template import MealTemplateItemCreate
from app.services import ai_client, meal_template_service
from app.services.name_matching import NameIndex, normalize

# Foods created here carry this source, so the catalog can tell estimated
# nutrition from a label someone actually read.
AI_FOOD_SOURCE = "ai"

WEIGHT_UNITS = frozenset({"g", "ml"})
# "1 Omega 3" is one capsule: counted pieces, whatever the catalog calls them.
COUNT_UNITS = frozenset({"unidad", "cápsula"})
# How documents and the model write units, to the catalog's own words.
UNIT_SYNONYMS = {
    "gr": "g",
    "gramo": "g",
    "gramos": "g",
    "kg": "g",
    "mililitro": "ml",
    "mililitros": "ml",
    "l": "ml",
    "litro": "ml",
    "unidades": "unidad",
    "ud": "unidad",
    "uds": "unidad",
    "pieza": "unidad",
    "piezas": "unidad",
    "envase": "unidad",
    "envases": "unidad",
    "huevo": "unidad",
    "capsula": "cápsula",
    "cápsulas": "cápsula",
    "pastilla": "cápsula",
    "comprimido": "cápsula",
    "scoop": "cazo",
    "cazos": "cazo",
    "cucharadas": "cucharada",
    "cucharaditas": "cucharadita",
    "vasos": "vaso",
    "tazas": "taza",
    "rebanadas": "rebanada",
    "latas": "lata",
}
# What the model writes when the document gives no unit ("al gusto").
MISSING_UNITS = frozenset({"", "null", "none", "-"})
# Kilos and litres arrive as kilos and litres: the amount has to follow.
UNIT_FACTORS = {"kg": 1000, "l": 1000, "litro": 1000}

SYSTEM_PROMPT = """Eres un asistente que pasa dietas escritas por un entrenador \
personal a datos estructurados. La dieta describe un día tipo de comidas. Extrae \
SOLO lo que dice el documento; no inventes alimentos ni cantidades. Responde con \
JSON compacto, sin espacios ni saltos de línea.

Tomas (meals):
- Cada toma del día en orden (desayuno, media mañana, comida, intra-entreno, \
post-entreno, cena, pre-cama…). name: corto ("1ª comida", "Post-entreno"). \
time: "HH:MM" si lo indica.
- Si una toma tiene versiones según el día (entreno / descanso), cada versión \
es una toma aparte con el mismo slot y option_label ("Días de entreno"). Las \
demás tomas tienen cada una su propio slot.
- notes de la toma: indicaciones (cómo prepararlo, "45 min antes de entrenar").

Alimentos (items): un item por alimento que se come, con el alimento dentro de \
opts. Lo normal es que opts tenga UN solo alimento: los alimentos unidos por \
"+" o en líneas distintas son items distintos. opts lleva varios alimentos solo \
cuando el documento da a elegir entre ellos ("arroz o pasta", "elige una de \
estas opciones"), cada uno con su cantidad; nunca "Arroz/Pasta" en uno solo. \
Ejemplo de "80 g de avena + 1 plátano + 300 g de arroz o pasta": \
[{"opts":[avena]},{"opts":[plátano]},{"opts":[arroz,pasta]}]. Los suplementos \
también son items. Claves de cada alimento:
- n: un solo alimento con su nombre habitual de supermercado, sin cantidad ni \
marca ("Copos de avena", "Plátano", "Huevo", "Clara de huevo", "Pechuga de \
pollo", "Arroz blanco cocido" si dice cocido, "Proteína whey", "Creatina \
monohidrato").
- q + u: cantidad y unidad tal cual (120 g -> 120 "g"; "1 plátano" -> 1 \
"unidad"; "1 vaso de claras" -> 1 "vaso"; "2 cazos" -> 2 "cazo"). Unidades: g, \
ml, unidad, cápsula, cucharada, cucharadita, cazo, vaso, taza, rebanada, lata, \
pizca.
- g: peso estimado en gramos (o ml) de esa cantidad (1 plátano -> 120, 1 cazo \
de proteína -> 30, 1 vaso -> 200, 1 envase de arroz con leche -> 125); null solo \
para cápsulas.
- kcal, p, c, f: kcal, proteína, hidratos y grasa típicos por 100 g (o 100 \
ml), siempre con un número estimado; 0 solo si de verdad no aporta (cápsulas, \
sal).

title: título corto. notes del plan: indicaciones generales (agua, comida \
libre, suplementos que no sean de una toma concreta)."""

_NULLABLE_STRING = {"type": ["string", "null"]}
_NULLABLE_NUMBER = {"type": ["number", "null"]}


def _strict_object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


# One-letter keys: a full diet is some forty foods, and every key is repeated
# in each of them against a per-minute token allowance the answer barely fits.
_FOOD_SCHEMA = _strict_object(
    {
        "n": {"type": "string"},
        # The amounts may be missing from the document. Nutrition may not: left
        # nullable, the model skips estimating it for every food it creates.
        "q": _NULLABLE_NUMBER,
        "u": {"type": "string"},
        "g": _NULLABLE_NUMBER,
        "kcal": {"type": "number"},
        "p": {"type": "number"},
        "c": {"type": "number"},
        "f": {"type": "number"},
    }
)

# Options are a list, not a number shared between foods: numbering them was
# the one thing the model kept getting wrong, adding up "rice or pasta" as both.
_ITEM_SCHEMA = _strict_object({"opts": {"type": "array", "items": _FOOD_SCHEMA}})

DIET_SCHEMA = _strict_object(
    {
        "title": {"type": "string"},
        "notes": _NULLABLE_STRING,
        "meals": {
            "type": "array",
            "items": _strict_object(
                {
                    "name": {"type": "string"},
                    "time": _NULLABLE_STRING,
                    "slot": {"type": ["integer", "null"]},
                    "option_label": _NULLABLE_STRING,
                    "notes": _NULLABLE_STRING,
                    "items": {"type": "array", "items": _ITEM_SCHEMA},
                }
            ),
        },
    }
)


@dataclass(frozen=True)
class ParsedItem:
    """One food line of the model's answer, with readable names and units."""

    name: str
    amount: float | None
    unit: str
    grams: float | None
    per_100: dict[str, float]


def _positive(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and value > 0 else None


def parse_item(raw: dict[str, Any]) -> ParsedItem:
    # "cucharada grande", "cazo pequeño": the size adjective is not a unit.
    written_unit = (str(raw.get("u") or "").strip().lower().split() or [""])[0]
    amount = _positive(raw.get("q"))
    if written_unit in MISSING_UNITS:
        # "Canela al gusto": no unit to read, so one piece to check.
        written_unit = "unidad"
        amount = None
    unit = UNIT_SYNONYMS.get(written_unit, written_unit)
    if amount is not None:
        amount *= UNIT_FACTORS.get(written_unit, 1)
    return ParsedItem(
        name=str(raw.get("n") or "").strip() or "Alimento sin nombre",
        amount=amount,
        unit=unit,
        grams=_positive(raw.get("g")),
        per_100={
            "calories": _positive(raw.get("kcal")) or 0.0,
            "protein_g": _positive(raw.get("p")) or 0.0,
            "carbs_g": _positive(raw.get("c")) or 0.0,
            "fat_g": _positive(raw.get("f")) or 0.0,
        },
    )


def _food_index(db: Session, trainer: Trainer) -> NameIndex[Food]:
    usage = dict(
        db.query(MealTemplateItem.food_id, func.count())
        .filter(MealTemplateItem.food_id.isnot(None))
        .group_by(MealTemplateItem.food_id)
        .all()
    )
    foods = db.query(Food).filter(Food.trainer_id == trainer.id).all()
    return NameIndex((f.name, f, usage.get(f.id, 0)) for f in foods)


def _quantity_in_food_unit(food: Food, item: ParsedItem) -> float | None:
    """The document's amount expressed in the food's own unit, if it converts.

    "1 plátano" fits a food measured per unit (1) or per 100 g (its ~120 g);
    "120 g de avena" does not fit a food measured per scoop.
    """
    same_unit = food.unit_type == item.unit or {food.unit_type, item.unit} <= (
        COUNT_UNITS
    )
    if same_unit and item.amount:
        return item.amount
    both_by_weight = food.unit_type in WEIGHT_UNITS and item.unit in WEIGHT_UNITS
    if both_by_weight and item.amount:
        return item.amount
    if food.unit_type in WEIGHT_UNITS and item.grams:
        return item.grams
    return None


def _new_food(item: ParsedItem) -> tuple[NewFood, float]:
    """A food to create, measured the way the document measures it."""
    name = item.name[:255]
    amount = item.amount or 1.0
    if item.unit in WEIGHT_UNITS:
        return (
            NewFood(name=name, unit_amount=100, unit_type=item.unit, **item.per_100),
            amount,
        )
    if item.grams is None:
        # No weight to scale from: measure it per 100 g, one reference to fix.
        return NewFood(name=name, unit_amount=100, unit_type="g", **item.per_100), 100.0

    grams_per_unit = item.grams / amount
    per_unit = {
        field: round(value * grams_per_unit / 100, 1)
        for field, value in item.per_100.items()
    }
    return NewFood(name=name, unit_amount=1, unit_type=item.unit, **per_unit), amount


def _imported_item(
    raw: dict[str, Any], alternative_group: str | None, index: NameIndex[Food]
) -> ImportedFoodItem:
    item = parse_item(raw)
    quantity_label = format_unit_label(item.amount or 1, item.unit)
    common = {
        # Not the document's own words: asking the model to copy them back
        # costs a good part of the answer, and the free tier has no room.
        "source_text": f"{quantity_label} · {item.name}",
        "quantity_label": quantity_label,
        "grams": item.grams,
        "alternative_group": alternative_group,
    }

    match = index.best(
        item.name, accept=lambda food: _quantity_in_food_unit(food, item) is not None
    )
    if match is not None:
        food = match.item
        return ImportedFoodItem(
            food_id=food.id,
            food_name=food.name,
            food_unit_label=food.unit_label,
            quantity_amount=_quantity_in_food_unit(food, item),
            quantity_unit=food.unit_type,
            **common,
        )

    # The food is saved but the amount does not convert ("2 envases" of one
    # measured per 100 g): better the saved one with an amount to check than a
    # duplicate with made-up nutrition.
    unconverted = index.best(item.name)
    if unconverted is not None:
        food = unconverted.item
        return ImportedFoodItem(
            food_id=food.id,
            food_name=food.name,
            food_unit_label=food.unit_label,
            quantity_amount=float(food.unit_amount),
            quantity_unit=food.unit_type,
            quantity_unclear=True,
            **common,
        )

    new_food, amount = _new_food(item)
    return ImportedFoodItem(
        new_food=new_food,
        quantity_amount=amount,
        quantity_unit=new_food.unit_type,
        quantity_unclear=item.amount is None
        or (item.unit not in WEIGHT_UNITS and item.grams is None),
        **common,
    )


def _parse_time(raw: Any) -> time | None:
    try:
        hours, minutes = str(raw).strip().split(":")[:2]
        return time(int(hours) % 24, int(minutes[:2]))
    except (ValueError, AttributeError):
        return None


def _imported_items(
    raw_items: list[dict[str, Any]], meal_key: str, index: NameIndex[Food]
) -> list[ImportedFoodItem]:
    items = []
    for number, raw_item in enumerate(raw_items, start=1):
        options = raw_item.get("opts") or []
        group = f"{meal_key}-{number}" if len(options) > 1 else None
        items.extend(_imported_item(food, group, index) for food in options)
    return items


def build_draft(raw: dict[str, Any], index: NameIndex[Food]) -> DietImportDraft:
    raw_meals = [
        meal
        for meal in raw.get("meals") or []
        if any(item.get("opts") for item in meal.get("items") or [])
    ]
    # A meal with no slot stands alone; it is never another one's version.
    slots = [
        meal.get("slot") if meal.get("slot") is not None else f"own-{position}"
        for position, meal in enumerate(raw_meals)
    ]
    meals = []
    for position, (meal, slot) in enumerate(zip(raw_meals, slots, strict=True)):
        name = (meal.get("name") or "").strip() or f"Comida {position + 1}"
        label = (meal.get("option_label") or "").strip()
        meals.append(
            ImportedMeal(
                name=f"{name} ({label})"[:255] if label else name[:255],
                time_of_day=_parse_time(meal.get("time")),
                notes=meal.get("notes"),
                alternative_group=f"slot-{slot}" if slots.count(slot) > 1 else None,
                items=_imported_items(meal["items"], f"m{position + 1}", index),
            )
        )
    return DietImportDraft(
        title=(raw.get("title") or "").strip()[:255] or "Dieta importada",
        notes=raw.get("notes"),
        meals=meals,
    )


def preview(db: Session, trainer: Trainer, text: str) -> DietImportDraft:
    raw = ai_client.complete_json(
        system=SYSTEM_PROMPT, user=text, schema_name="diet", schema=DIET_SCHEMA
    )
    return build_draft(raw, _food_index(db, trainer))


def _new_food_key(food: NewFood) -> tuple[str, str]:
    return normalize(food.name), food.unit_type


def _create_new_foods(
    db: Session, trainer: Trainer, draft: DietImportDraft
) -> dict[tuple[str, str], uuid.UUID]:
    """Create each new food once, however many meals it appears in."""
    created: dict[tuple[str, str], uuid.UUID] = {}
    for meal in draft.meals:
        for item in meal.items:
            if item.food_id is not None or item.new_food is None:
                continue
            key = _new_food_key(item.new_food)
            if key in created:
                continue
            food = Food(
                id=uuid.uuid4(),
                trainer_id=trainer.id,
                category=UNCLASSIFIED_CATEGORY,
                source=AI_FOOD_SOURCE,
                **item.new_food.model_dump(),
            )
            db.add(food)
            created[key] = food.id
    db.flush()
    return created


def _item_create(
    item: ImportedFoodItem, created: dict[tuple[str, str], uuid.UUID]
) -> MealTemplateItemCreate:
    food_id = item.food_id or created[_new_food_key(item.new_food)]
    return MealTemplateItemCreate(
        food_id=food_id,
        quantity_amount=item.quantity_amount,
        alternative_group=item.alternative_group,
    )


def _signature(name: str, items: list[MealTemplateItem]) -> tuple:
    return (
        normalize(name),
        tuple(
            (
                str(item.food_id),
                round(Decimal(str(item.quantity_amount or 0)), 1),
                item.alternative_group,
            )
            for item in items
        ),
    )


def _meal_template(
    db: Session,
    trainer: Trainer,
    meal: ImportedMeal,
    items: list[MealTemplateItem],
    existing: dict[tuple, MealTemplate],
) -> MealTemplate:
    """The trainer's identical meal if he already has it; a new one if not."""
    signature = _signature(meal.name, items)
    if signature in existing:
        return existing[signature]
    template = MealTemplate(
        trainer_id=trainer.id, name=meal.name, notes=meal.notes, items=items
    )
    db.add(template)
    existing[signature] = template
    return template


def confirm(
    db: Session, client: Client, trainer: Trainer, draft: DietImportDraft
) -> DietPlan:
    created = _create_new_foods(db, trainer, draft)
    existing = {
        _signature(template.name, template.items): template
        for template in db.query(MealTemplate)
        .filter(MealTemplate.trainer_id == trainer.id)
        .all()
    }

    menu = Menu(trainer_id=trainer.id, name=draft.title, notes=draft.notes)
    for position, meal in enumerate(draft.meals):
        items = meal_template_service.build_items(
            db, [_item_create(item, created) for item in meal.items]
        )
        menu.meals.append(
            MenuMeal(
                meal_template=_meal_template(db, trainer, meal, items, existing),
                order_index=position,
                time_of_day=meal.time_of_day,
                alternative_group=meal.alternative_group,
            )
        )
    db.add(menu)

    plan = DietPlan(
        client_id=client.id,
        title=draft.title,
        notes=draft.notes,
        # Imported is not reviewed in full: it starts as a draft like a copy.
        status=PlanStatus.DRAFT,
    )
    plan.weeks = [
        DietWeek(
            week_number=1,
            days=[
                DietDay(day_of_week=day, order_index=position, menu=menu)
                for position, day in enumerate(DayOfWeek)
            ],
        )
    ]
    return diet_plan_repository.create(db, plan)
