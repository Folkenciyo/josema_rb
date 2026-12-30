import io
from typing import Any

import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Exercise
from app.services import ai_client, routine_import_service
from app.services.name_matching import NameIndex, normalize

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _exercise(**overrides: Any) -> dict[str, Any]:
    return {
        "name": "Press zeppelin",
        "catalog_name": "Press zeppelin con barra",
        "sets": 3,
        "measurement": "reps",
        "reps": "10",
        "reps_per_set": [],
        "duration_seconds": None,
        "rir": None,
        "failure": "none",
        "rest_seconds": 90,
        "tempo": None,
        "superset_group": None,
        "notes": None,
        **overrides,
    }


def _routine(*days: list[dict[str, Any]], weekdays: list[str | None] | None = None):
    weekdays = weekdays or [None] * len(days)
    return {
        "title": "Hipertrofia",
        "notes": "Calentar 10 minutos",
        "weeks": [
            {
                "week_number": 1,
                "notes": None,
                "days": [
                    {
                        "day_of_week": weekday,
                        "label": f"Día {n}",
                        "notes": None,
                        "exercises": exercises,
                    }
                    for n, (weekday, exercises) in enumerate(
                        zip(weekdays, days, strict=True), start=1
                    )
                ],
            }
        ],
    }


def _docx(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@pytest.fixture()
def zeppelin(db_session: Session) -> Exercise:
    exercise = Exercise(id="test-zeppelin", name_es="Press Zeppelin con barra")
    db_session.add(exercise)
    db_session.flush()
    return exercise


@pytest.fixture()
def fake_ai(monkeypatch: pytest.MonkeyPatch):
    """Answers every AI call with whatever the test puts in `answer`."""
    state: dict[str, Any] = {"answer": None, "calls": []}

    def complete_json(**kwargs: Any) -> dict[str, Any]:
        state["calls"].append(kwargs)
        return state["answer"]

    monkeypatch.setattr(ai_client, "complete_json", complete_json)
    return state


def _preview(api: TestClient, client_id: str, content: bytes, name="rutina.docx"):
    return api.post(
        f"/api/clients/{client_id}/training-plans/import/preview",
        files={"file": (name, content, DOCX_TYPE)},
    )


def _new_client(api: TestClient) -> str:
    return api.post("/api/clients", json={"full_name": "Marta"}).json()["id"]


# --- name matching -------------------------------------------------------------


def test_normalize_ignores_accents_plurals_and_filler_words() -> None:
    assert normalize("Elevaciones laterales con mancuernas") == normalize(
        "Elevación Lateral con Mancuerna"
    )


def test_a_rare_word_decides_between_similar_names() -> None:
    index = NameIndex(
        [
            ("Zancada trasera con mancuernas", "trasera", 0),
            ("Sentadilla búlgara con mancuernas", "bulgara", 0),
            ("Curl con mancuernas", "curl", 0),
            ("Press con mancuernas", "press", 0),
        ]
    )

    match = index.best("Sentadilla búlgara")

    assert match is not None and match.item == "bulgara"


def test_the_exercise_already_in_use_wins_a_tie() -> None:
    index = NameIndex(
        [("Sentadilla a silla", "chair", 0), ("Sentadilla con barra", "barbell", 5)]
    )

    match = index.best("Sentadilla")

    assert match is not None and match.item == "barbell"


def test_a_poor_match_is_no_match() -> None:
    index = NameIndex([("Curl en polea", "curl", 0)])

    assert index.best("Face pull en polea") is None


# --- reading the model's answer ------------------------------------------------


def test_failure_and_rir_become_per_set_targets() -> None:
    raw = _routine(
        [
            _exercise(sets=4, reps="8-10", failure="last"),
            _exercise(name="Rumano", catalog_name="Rumano", rir=2),
        ]
    )

    draft = routine_import_service.build_draft(raw, NameIndex([]))

    squat, deadlift = draft.weeks[0].days[0].exercises
    assert [s.modifier for s in squat.planned_sets] == [
        "normal",
        "normal",
        "normal",
        "to_failure",
    ]
    assert {(s.modifier, s.rir_value) for s in deadlift.planned_sets} == {("rir", 2)}


def test_reps_per_set_fill_the_sets_and_the_first_is_the_shared_target() -> None:
    raw = _routine([_exercise(sets=3, reps=None, reps_per_set=["12", "10", "8"])])

    exercise = routine_import_service.build_draft(raw, NameIndex([])).weeks[0]
    exercise = exercise.days[0].exercises[0]

    assert exercise.reps == "12"
    assert [s.reps for s in exercise.planned_sets] == ["12", "10", "8"]


def test_a_reps_list_that_does_not_match_the_sets_is_dropped() -> None:
    raw = _routine([_exercise(sets=4, reps="10", reps_per_set=["12", "10"])])

    exercise = routine_import_service.build_draft(raw, NameIndex([]))
    exercise = exercise.weeks[0].days[0].exercises[0]

    assert exercise.planned_sets is None
    assert exercise.reps == "10"


def test_reps_the_document_does_not_give_are_left_to_fill_in() -> None:
    raw = _routine([_exercise(reps=None)])

    exercise = routine_import_service.build_draft(raw, NameIndex([]))

    assert exercise.weeks[0].days[0].exercises[0].reps == "?"


def test_numbered_days_are_spread_across_the_week() -> None:
    raw = _routine([_exercise()], [_exercise()], [_exercise()])

    days = routine_import_service.build_draft(raw, NameIndex([])).weeks[0].days

    assert [d.day_of_week for d in days] == ["monday", "wednesday", "friday"]
    assert days[0].notes == "Día 1"


def test_weekdays_the_document_names_are_kept() -> None:
    raw = _routine([_exercise()], [_exercise()], weekdays=["tuesday", "saturday"])

    days = routine_import_service.build_draft(raw, NameIndex([])).weeks[0].days

    assert [d.day_of_week for d in days] == ["tuesday", "saturday"]


def test_a_day_with_only_an_instruction_is_kept() -> None:
    raw = _routine([_exercise()], [], weekdays=["monday", "wednesday"])
    raw["weeks"][0]["days"][1]["notes"] = "Cardio 1 hora"

    days = routine_import_service.build_draft(raw, NameIndex([])).weeks[0].days

    assert [d.day_of_week for d in days] == ["monday", "wednesday"]
    assert days[1].exercises == []
    assert "Cardio 1 hora" in days[1].notes


def test_a_day_with_nothing_written_is_dropped() -> None:
    raw = _routine([_exercise()], [], weekdays=["monday", "wednesday"])

    days = routine_import_service.build_draft(raw, NameIndex([])).weeks[0].days

    assert [d.day_of_week for d in days] == ["monday"]


# --- endpoints -----------------------------------------------------------------


def test_confirm_saves_a_day_that_only_has_a_note(
    authenticated_client: TestClient, zeppelin: Exercise, fake_ai: dict
) -> None:
    raw = _routine([_exercise()], [], weekdays=["monday", "wednesday"])
    raw["weeks"][0]["days"][1]["notes"] = "Cardio 1 hora"
    fake_ai["answer"] = raw
    client_id = _new_client(authenticated_client)
    draft = _preview(authenticated_client, client_id, _docx("Cardio 1 hora")).json()

    response = _confirm(authenticated_client, client_id, draft)

    assert response.status_code == 201
    plan = authenticated_client.get(
        f"/api/training-plans/{response.json()['id']}"
    ).json()
    cardio = plan["weeks"][0]["days"][1]
    assert cardio["exercises"] == []
    assert "Cardio 1 hora" in cardio["notes"]


def test_preview_matches_saved_exercises_and_flags_new_ones(
    authenticated_client: TestClient, zeppelin: Exercise, fake_ai: dict
) -> None:
    fake_ai["answer"] = _routine(
        [
            _exercise(),
            _exercise(name="Qwxzy raro", catalog_name="Qwxzy raro con polea"),
        ]
    )
    client_id = _new_client(authenticated_client)

    response = _preview(authenticated_client, client_id, _docx("Press zeppelin 3x10"))

    assert response.status_code == 200
    assert "Press zeppelin 3x10" in fake_ai["calls"][0]["user"]
    matched, new = response.json()["weeks"][0]["days"][0]["exercises"]
    assert matched["exercise_id"] == zeppelin.id
    assert matched["exercise_name"] == "Press Zeppelin con barra"
    assert new["exercise_id"] is None
    assert new["new_exercise_name"] == "Qwxzy raro con polea"


def test_preview_rejects_a_file_it_cannot_read(
    authenticated_client: TestClient, fake_ai: dict
) -> None:
    client_id = _new_client(authenticated_client)

    response = _preview(authenticated_client, client_id, b"%PDF-1.4", "rutina.pdf")

    assert response.status_code == 422
    assert fake_ai["calls"] == []


def test_preview_without_an_ai_key_says_so(
    authenticated_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ai_client, "get_settings", lambda: Settings(ai_api_key=None))
    client_id = _new_client(authenticated_client)

    response = _preview(authenticated_client, client_id, _docx("Sentadilla 4x10"))

    assert response.status_code == 503


def _confirm(api: TestClient, client_id: str, draft: dict):
    return api.post(f"/api/clients/{client_id}/training-plans/import", json=draft)


def _draft(zeppelin_id: str, **new_exercise: Any) -> dict[str, Any]:
    new = {
        "source_name": "Qwxzy raro",
        "new_exercise_name": "Qwxzy raro con polea",
        "sets": 3,
        "reps": "12",
        **new_exercise,
    }
    return {
        "title": "Hipertrofia",
        "repeats": True,
        "weeks": [
            {
                "week_number": 1,
                "days": [
                    {
                        "day_of_week": "monday",
                        "exercises": [
                            {
                                "source_name": "Press zeppelin",
                                "exercise_id": zeppelin_id,
                                "sets": 4,
                                "reps": "10",
                                "planned_sets": [
                                    {"set_number": n, "reps": "10"} for n in (1, 2, 3)
                                ]
                                + [
                                    {
                                        "set_number": 4,
                                        "reps": "10",
                                        "modifier": "to_failure",
                                    }
                                ],
                            },
                            new,
                        ],
                    },
                    {"day_of_week": "thursday", "exercises": [new]},
                ],
            }
        ],
    }


def test_confirm_creates_the_plan_and_each_missing_exercise_once(
    authenticated_client: TestClient, zeppelin: Exercise, db_session: Session
) -> None:
    client_id = _new_client(authenticated_client)

    response = _confirm(authenticated_client, client_id, _draft(zeppelin.id))

    assert response.status_code == 201
    plan = response.json()
    assert plan["status"] == "draft"
    assert plan["repeats"] is True
    created = (
        db_session.query(Exercise)
        .filter(Exercise.name_es == "Qwxzy raro con polea")
        .all()
    )
    assert len(created) == 1
    assert created[0].source == "trainer"

    detail = authenticated_client.get(f"/api/training-plans/{plan['id']}").json()
    monday, thursday = detail["weeks"][0]["days"]
    assert monday["exercises"][0]["planned_sets"][3]["modifier"] == "to_failure"
    assert monday["exercises"][1]["exercise_id"] == created[0].id
    assert thursday["exercises"][0]["exercise_id"] == created[0].id


def test_confirm_refuses_reps_left_to_fill_in(
    authenticated_client: TestClient, zeppelin: Exercise, db_session: Session
) -> None:
    client_id = _new_client(authenticated_client)

    response = _confirm(authenticated_client, client_id, _draft(zeppelin.id, reps="?"))

    assert response.status_code == 422
    assert "Qwxzy raro" in response.json()["detail"]
    assert (
        db_session.query(Exercise)
        .filter(Exercise.name_es == "Qwxzy raro con polea")
        .count()
        == 0
    )


def test_confirm_refuses_an_exercise_that_does_not_exist(
    authenticated_client: TestClient, zeppelin: Exercise
) -> None:
    client_id = _new_client(authenticated_client)
    draft = _draft(zeppelin.id)
    draft["weeks"][0]["days"][0]["exercises"][0]["exercise_id"] = "missing"

    response = _confirm(authenticated_client, client_id, draft)

    assert response.status_code == 404


def test_a_generic_word_does_not_match_a_different_thing_that_contains_it() -> None:
    index = NameIndex([("Hígado de ternera", "liver", 0)])

    assert index.best("Ternera") is None
