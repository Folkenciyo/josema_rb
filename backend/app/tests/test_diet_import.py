import io
import uuid
from typing import Any

import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Food, MealTemplate, Trainer
from app.services import ai_client, diet_import_service
from app.services.name_matching import NameIndex

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _item(**overrides: Any) -> dict[str, Any]:
    """One food as the model answers it, with its one-letter keys."""
    return {
        "n": "Avena zeta",
        "q": 120,
        "u": "g",
        "g": 120,
        "kcal": 380,
        "p": 13,
        "c": 60,
        "f": 7,
        **overrides,
    }


def _meal(*items: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    return {
        "name": "Desayuno",
        "time": "08:30",
        "slot": 1,
        "option_label": None,
        "notes": None,
        # A lone food is a slot with one option; `_options` makes a choice.
        "items": [item if "opts" in item else {"opts": [item]} for item in items],
        **overrides,
    }


def _options(*foods: dict[str, Any]) -> dict[str, Any]:
    """A slot of the meal where the document gives a choice of foods."""
    return {"opts": list(foods)}


def _diet(*meals: dict[str, Any]) -> dict[str, Any]:
    return {"title": "Dieta enero", "notes": "Beber 3 litros", "meals": list(meals)}


def _food(trainer: Trainer, name: str, amount: float, unit: str) -> Food:
    return Food(
        id=uuid.uuid4(),
        trainer_id=trainer.id,
        name=name,
        category="Otros",
        unit_amount=amount,
        unit_type=unit,
        calories=100,
        protein_g=10,
        carbs_g=10,
        fat_g=2,
    )


@pytest.fixture()
def oats(db_session: Session, trainer: Trainer) -> Food:
    food = _food(trainer, "Avena zeta", 100, "g")
    db_session.add(food)
    db_session.flush()
    return food


@pytest.fixture()
def fake_ai(monkeypatch: pytest.MonkeyPatch):
    state: dict[str, Any] = {"answer": None}
    monkeypatch.setattr(ai_client, "complete_json", lambda **_: state["answer"])
    return state


def _docx(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _new_client(api: TestClient) -> str:
    return api.post("/api/clients", json={"full_name": "Raúl"}).json()["id"]


# --- reading the model's answer ------------------------------------------------


def test_a_food_by_weight_takes_the_amount_in_grams(trainer: Trainer) -> None:
    oats = _food(trainer, "Avena zeta", 100, "g")
    index = NameIndex([(oats.name, oats, 0)])

    item = diet_import_service.build_draft(_diet(_meal(_item())), index)
    item = item.meals[0].items[0]

    assert item.food_name == "Avena zeta"
    assert item.quantity_amount == 120
    assert item.quantity_label == "120 g"


def test_one_piece_fits_a_food_by_weight_through_its_grams(trainer: Trainer) -> None:
    banana = _food(trainer, "Plátano zeta", 100, "g")
    index = NameIndex([(banana.name, banana, 0)])
    raw = _item(n="Plátano zeta", q=1, u="unidad", g=120)

    item = diet_import_service.build_draft(_diet(_meal(raw)), index).meals[0].items[0]

    assert item.quantity_amount == 120


def test_a_saved_food_whose_unit_does_not_convert_asks_for_the_amount(
    trainer: Trainer,
) -> None:
    scoop = _food(trainer, "Avena zeta", 1, "cazo")
    index = NameIndex([(scoop.name, scoop, 0)])

    item = diet_import_service.build_draft(_diet(_meal(_item())), index)
    item = item.meals[0].items[0]

    assert item.food_id == scoop.id
    assert item.quantity_unclear is True
    assert item.quantity_amount == 1


def test_a_food_measured_by_weight_prefers_a_convertible_match(
    trainer: Trainer,
) -> None:
    scoop = _food(trainer, "Avena zeta", 1, "cazo")
    by_weight = _food(trainer, "Avena zeta molida", 100, "g")
    index = NameIndex([(scoop.name, scoop, 5), (by_weight.name, by_weight, 0)])

    item = diet_import_service.build_draft(_diet(_meal(_item())), index)

    assert item.meals[0].items[0].food_id == by_weight.id


def test_units_are_read_the_way_documents_write_them() -> None:
    assert diet_import_service.parse_item(_item(q=1.5, u="kg")).amount == 1500
    assert diet_import_service.parse_item(_item(u="Gramos")).unit == "g"
    assert diet_import_service.parse_item(_item(u="cápsulas")).unit == "cápsula"


def test_an_egg_is_an_egg_before_an_egg_white(trainer: Trainer) -> None:
    white = _food(trainer, "Clara de huevo", 1, "unidad")
    egg = _food(trainer, "Huevo M", 1, "unidad")
    # The egg white is the one he uses most, which must not decide it.
    index = NameIndex([(white.name, white, 9), (egg.name, egg, 0)])
    raw = _item(n="Huevo", q=1, u="unidad", g=55)

    item = diet_import_service.build_draft(_diet(_meal(raw)), index).meals[0].items[0]

    assert item.food_id == egg.id


def test_a_capsule_is_one_unit(trainer: Trainer) -> None:
    omega = _food(trainer, "Omega zeta", 1, "cápsula")
    index = NameIndex([(omega.name, omega, 0)])
    raw = _item(n="Omega zeta", q=1, u="unidad", g=None)

    item = diet_import_service.build_draft(_diet(_meal(raw)), index).meals[0].items[0]

    assert item.food_id is not None
    assert item.quantity_amount == 1


def test_a_new_food_counted_in_pieces_gets_nutrition_per_piece() -> None:
    raw = _item(n="Torta zeta", q=4, u="unidad", g=40)

    item = diet_import_service.build_draft(_diet(_meal(raw)), NameIndex([]))
    item = item.meals[0].items[0]

    assert item.new_food.unit_type == "unidad"
    assert item.new_food.unit_amount == 1
    assert item.new_food.calories == 38  # 380 kcal/100 g x 10 g each
    assert item.quantity_amount == 4


def test_options_share_a_group_within_their_meal_only() -> None:
    meal = _meal(
        _options(_item(n="Arroz zeta"), _item(n="Pasta zeta")),
        _item(n="Pollo zeta"),
    )

    draft = diet_import_service.build_draft(_diet(meal, meal), NameIndex([]))

    first, second = draft.meals
    assert first.items[0].alternative_group == first.items[1].alternative_group
    assert first.items[2].alternative_group is None
    assert first.items[0].alternative_group != second.items[0].alternative_group


def test_versions_of_one_meal_become_alternative_meals() -> None:
    training = _meal(_item(), slot=4, name="Cena", option_label="Días de entreno")
    rest = _meal(_item(), slot=4, name="Cena", option_label="Días de descanso")
    alone = _meal(_item(), slot=5, name="Pre-cama", time=None)

    meals = diet_import_service.build_draft(
        _diet(training, rest, alone), NameIndex([])
    ).meals

    assert meals[0].name == "Cena (Días de entreno)"
    assert meals[0].alternative_group == meals[1].alternative_group is not None
    assert meals[2].alternative_group is None
    assert meals[2].time_of_day is None


# --- endpoints -----------------------------------------------------------------


def test_preview_matches_the_trainers_foods(
    authenticated_client: TestClient, oats: Food, fake_ai: dict
) -> None:
    fake_ai["answer"] = _diet(_meal(_item(), _item(n="Qwxzy raro")))
    client_id = _new_client(authenticated_client)

    response = authenticated_client.post(
        f"/api/clients/{client_id}/diet-plans/import/preview",
        files={"file": ("dieta.docx", _docx("120 g de avena"), DOCX_TYPE)},
    )

    assert response.status_code == 200
    matched, new = response.json()["meals"][0]["items"]
    assert matched["food_id"] == str(oats.id)
    assert new["food_id"] is None
    assert new["new_food"]["name"] == "Qwxzy raro"


def _new_food_item(name: str, **overrides: Any) -> dict[str, Any]:
    return {
        "source_text": f"2 {name}",
        "new_food": {
            "name": name,
            "unit_amount": 1,
            "unit_type": "unidad",
            "calories": 40,
            "protein_g": 1,
            "carbs_g": 8,
            "fat_g": 0.5,
        },
        "quantity_amount": 2,
        **overrides,
    }


def _draft(oats_id: str) -> dict[str, Any]:
    oats_item = {"source_text": "120 g de avena", "food_id": oats_id}
    return {
        "title": "Dieta enero",
        "notes": "Beber 3 litros",
        "meals": [
            {
                "name": "Desayuno",
                "time_of_day": "08:30",
                "items": [
                    {**oats_item, "quantity_amount": 120},
                    _new_food_item("Qwxzy torta"),
                ],
            },
            {
                "name": "Merienda",
                "items": [
                    {
                        **oats_item,
                        "quantity_amount": 60,
                        "alternative_group": "m2-1",
                    },
                    _new_food_item("Qwxzy torta", alternative_group="m2-1"),
                ],
            },
        ],
    }


def _confirm(api: TestClient, client_id: str, draft: dict):
    return api.post(f"/api/clients/{client_id}/diet-plans/import", json=draft)


def test_confirm_creates_foods_meals_menu_and_a_plan_for_every_day(
    authenticated_client: TestClient, oats: Food, db_session: Session
) -> None:
    client_id = _new_client(authenticated_client)

    response = _confirm(authenticated_client, client_id, _draft(str(oats.id)))

    assert response.status_code == 201
    plan = response.json()
    assert plan["status"] == "draft"
    created = db_session.query(Food).filter(Food.name == "Qwxzy torta").all()
    assert len(created) == 1
    assert created[0].source == "ai"

    detail = authenticated_client.get(f"/api/diet-plans/{plan['id']}").json()
    days = detail["weeks"][0]["days"]
    assert len(days) == 7
    assert len({day["menu"]["id"] for day in days}) == 1
    # Breakfast: 120 g of oats at 100 kcal/100 g + two pieces at 40 kcal.
    # Snack: only the first option counts, 60 g of oats.
    assert days[0]["totals"]["calories"] == pytest.approx(120 + 80 + 60)


def test_confirm_reuses_a_meal_the_trainer_already_has(
    authenticated_client: TestClient, oats: Food, db_session: Session
) -> None:
    client_id = _new_client(authenticated_client)
    draft = _draft(str(oats.id))
    # Only saved foods: a meal with a food created on the way is new by force.
    draft["meals"][0]["items"] = draft["meals"][0]["items"][:1]
    _confirm(authenticated_client, client_id, draft)
    before = db_session.query(MealTemplate).count()

    _confirm(authenticated_client, client_id, draft)

    breakfasts = db_session.query(MealTemplate).filter(MealTemplate.name == "Desayuno")
    assert breakfasts.count() == 1
    # The snack holds a food created by each import, so it is not the same meal.
    assert db_session.query(MealTemplate).count() == before + 1


def test_confirm_refuses_a_food_that_does_not_exist(
    authenticated_client: TestClient, oats: Food
) -> None:
    client_id = _new_client(authenticated_client)
    draft = _draft(str(oats.id))
    draft["meals"][0]["items"][0]["food_id"] = "00000000-0000-0000-0000-000000000000"

    response = _confirm(authenticated_client, client_id, draft)

    assert response.status_code == 404


def test_a_food_without_unit_is_one_piece_to_check() -> None:
    raw = _item(n="Canela zeta", q=1, u="null", g=None)

    item = diet_import_service.build_draft(_diet(_meal(raw)), NameIndex([]))
    item = item.meals[0].items[0]

    assert item.quantity_unclear is True
    assert "null" not in item.source_text


def test_meals_without_a_slot_are_never_versions_of_each_other() -> None:
    meals = diet_import_service.build_draft(
        _diet(_meal(_item(), slot=None), _meal(_item(), slot=None)), NameIndex([])
    ).meals

    assert [meal.alternative_group for meal in meals] == [None, None]


def test_a_size_word_after_the_unit_is_ignored() -> None:
    assert diet_import_service.parse_item(_item(u="cucharada grande")).unit == (
        "cucharada"
    )
