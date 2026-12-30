"""Routine documents into training plans: read, match, show, then create.

`preview` never writes: it turns the document into a draft the trainer checks.
`confirm` takes that draft back — corrected or not — and creates the missing
exercises and the plan in a single transaction.
"""

import uuid
from enum import StrEnum
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Client,
    Exercise,
    PlanStatus,
    Trainer,
    TrainingDayExercise,
    TrainingPlan,
    TrainingWeek,
)
from app.models.training_plan import DayOfWeek, ExerciseMeasurement, SetModifier
from app.repositories import training_plan_repository
from app.schemas.routine_import import (
    ImportedDay,
    ImportedExercise,
    ImportedWeek,
    RoutineImportDraft,
)
from app.schemas.training_plan import (
    PlannedSetIn,
    TrainingDayExerciseIn,
    TrainingDayIn,
)
from app.services import ai_client, training_plan_service
from app.services.name_matching import NameIndex, normalize
from app.services.routine_import_check import unread_lines

# A placeholder the preview shows as "to fill in", for a set the document gave
# no reps for: better than inventing a number the trainer might not notice.
MISSING_REPS = "?"

DAY_ORDER = list(DayOfWeek)
# How a routine written as "Día 1, Día 2…" lands on the week: spread out, so a
# three-day routine is Monday, Wednesday and Friday, not three days in a row.
SPREAD_BY_DAY_COUNT: dict[int, list[int]] = {
    1: [0],
    2: [0, 3],
    3: [0, 2, 4],
    4: [0, 1, 3, 4],
    5: [0, 1, 2, 3, 4],
    6: [0, 1, 2, 3, 4, 5],
    7: [0, 1, 2, 3, 4, 5, 6],
}

SYSTEM_PROMPT = """Eres un asistente que pasa rutinas de gimnasio escritas por un \
entrenador personal a datos estructurados. Extrae SOLO lo que dice el documento; \
no inventes ejercicios, series ni repeticiones.

Reglas:
- name: el nombre del ejercicio tal y como aparece escrito.
- catalog_name: el mismo ejercicio con su nombre habitual en castellano y el \
material explícito, como aparecería en un catálogo ("sentadilla" -> "Sentadilla \
con barra", "jalón" -> "Jalón al pecho en polea", "press banca" -> "Press de banca \
con barra", "zancada búlgara" -> "Sentadilla búlgara con mancuernas"). Si el \
material no se puede deducir, deja el nombre habitual sin él.
- day_of_week: solo si el documento dice el día de la semana; si pone "Día 1", \
"Día A", "Pierna"… usa null y pon esa etiqueta en label.
- Semanas: si el documento no distingue semanas, todo va en la semana 1.
- reps: el objetivo de repeticiones común ("10", "8-12"). Para ejercicios por \
tiempo usa measurement "time" y duration_seconds.
- reps_per_set: solo si cada serie tiene sus propias repeticiones ("12/10/8/6" -> \
["12","10","8","6"]), una por serie; si no, lista vacía.
- rir: el RIR o repeticiones "en recámara" si lo indica; null si no.
- failure: "last" si la última serie va al fallo, "all" si todas, "none" si no.
- superset_group: null salvo que el documento una ejercicios con "+" o diga \
superserie o biserie; líneas distintas nunca lo son. "Jalón abierto + Jalón \
inverso" son DOS ejercicios con el mismo número; "abierto + cerrado" son \
agarres de uno solo.
- rest_seconds: descanso en segundos si aparece (también si es general).
- notes: otras indicaciones del ejercicio (técnica, pausas, "por pierna"), y \
siempre la variante escrita (agarre, posición de pies, "abierto + cerrado").
- Un día sin ejercicios de fuerza (solo cardio, descanso…) es un día igual: \
exercises vacía y en notes lo que dice. Las indicaciones de un día ("cardio al \
final") van en las notes de ese día.
- title: un título corto para la rutina.
- notes del plan: copia TODO lo que no sea de un ejercicio ni de un día concreto \
(calentamiento, cardio final, "alternar lumbar y abdominales"), aunque esté al \
final del documento. No pierdas ninguna indicación.

Jerga del entrenador para catalog_name:
- "jaca" es la máquina hack: "Sentadilla hack en máquina".
- "convergente" significa en máquina y no cambia el músculo: "Press de pecho en \
máquina", "Press de hombros en máquina"; press "superior" (de pecho) es \
inclinado: "Press de pecho inclinado en máquina".
- "Gironda" es un remo: "Remo sentado en polea".
- "bayesian" (o "byasian") es "Curl bayesian en polea".
- "jalón abierto" es "Jalón al pecho con agarre ancho"; "jalón inverso" es \
"Jalón agarre supino en polea"; "jalón neutro" es "Jalón al pecho en polea con \
barra V".
- "maneral", "cuerda" y "barra recta" en tríceps o bíceps son en polea: \
"Extensión de tríceps en polea con cuerda", "Curl martillo en polea con cuerda".
- "posterior en máquina" es "Aperturas inversas en máquina"; "prensa" es "Prensa \
de piernas a 45°"; "martillo" es "Curl martillo con mancuernas".
- No repitas en notes del día lo que ya pone label."""

_NULLABLE_STRING = {"type": ["string", "null"]}
_NULLABLE_INT = {"type": ["integer", "null"]}


class Failure(StrEnum):
    NONE = "none"
    LAST = "last"
    ALL = "all"


def _strict_object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_EXERCISE_SCHEMA = _strict_object(
    {
        "name": {"type": "string"},
        "catalog_name": {"type": "string"},
        "sets": {"type": "integer"},
        "measurement": {"type": "string", "enum": ["reps", "time"]},
        "reps": _NULLABLE_STRING,
        "reps_per_set": {"type": "array", "items": {"type": "string"}},
        "duration_seconds": _NULLABLE_INT,
        "rir": _NULLABLE_INT,
        "failure": {"type": "string", "enum": [f.value for f in Failure]},
        "rest_seconds": _NULLABLE_INT,
        "tempo": _NULLABLE_STRING,
        "superset_group": _NULLABLE_INT,
        "notes": _NULLABLE_STRING,
    }
)

_DAY_SCHEMA = _strict_object(
    {
        "day_of_week": {
            "type": ["string", "null"],
            "enum": [*[d.value for d in DayOfWeek], None],
        },
        "label": _NULLABLE_STRING,
        "notes": _NULLABLE_STRING,
        "exercises": {"type": "array", "items": _EXERCISE_SCHEMA},
    }
)

ROUTINE_SCHEMA = _strict_object(
    {
        "title": {"type": "string"},
        "notes": _NULLABLE_STRING,
        "weeks": {
            "type": "array",
            "items": _strict_object(
                {
                    "week_number": {"type": "integer"},
                    "notes": _NULLABLE_STRING,
                    "days": {"type": "array", "items": _DAY_SCHEMA},
                }
            ),
        },
    }
)


def _exercise_index(db: Session) -> NameIndex[Exercise]:
    usage = dict(
        db.query(TrainingDayExercise.exercise_id, func.count())
        .group_by(TrainingDayExercise.exercise_id)
        .all()
    )
    exercises = db.query(Exercise).filter(Exercise.is_hidden.is_(False)).all()
    return NameIndex((e.name_es, e, usage.get(e.id, 0)) for e in exercises)


def _positive_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and value > 0 else None


def _reps_per_set(raw: dict[str, Any], sets: int) -> list[str] | None:
    reps = [r.strip() for r in raw.get("reps_per_set") or [] if r and r.strip()]
    # A list that does not match the set count is a misreading, not a plan.
    return reps if len(reps) == sets else None


def _set_modifier(
    raw: dict[str, Any], number: int, sets: int
) -> tuple[SetModifier, int | None]:
    failure = raw.get("failure") or Failure.NONE
    if failure == Failure.ALL or (failure == Failure.LAST and number == sets):
        return SetModifier.TO_FAILURE, None
    rir = raw.get("rir")
    if isinstance(rir, int) and rir >= 0:
        return SetModifier.RIR, rir
    return SetModifier.NORMAL, None


def _planned_sets(
    raw: dict[str, Any],
    measurement: ExerciseMeasurement,
    sets: int,
    shared_reps: str | None,
    duration: int | None,
) -> list[PlannedSetIn] | None:
    """Per-set targets, only when the document gives the sets different ones."""
    reps_per_set = _reps_per_set(raw, sets)
    modifiers = [_set_modifier(raw, number, sets) for number in range(1, sets + 1)]
    all_plain = all(modifier == SetModifier.NORMAL for modifier, _ in modifiers)
    if reps_per_set is None and all_plain:
        return None

    is_reps = measurement == ExerciseMeasurement.REPS
    return [
        PlannedSetIn(
            set_number=number,
            reps=(
                (reps_per_set[number - 1] if reps_per_set else shared_reps)
                if is_reps
                else None
            ),
            duration_seconds=None if is_reps else duration,
            modifier=modifier,
            rir_value=rir,
        )
        for number, (modifier, rir) in enumerate(modifiers, start=1)
    ]


def _shared_reps(raw: dict[str, Any], sets: int) -> str:
    # "12/10/8" has no single target; the first set's stands in.
    reps_per_set = _reps_per_set(raw, sets)
    return (raw.get("reps") or "").strip() or (
        reps_per_set[0] if reps_per_set else MISSING_REPS
    )


def _imported_exercise(
    raw: dict[str, Any], index: NameIndex[Exercise]
) -> ImportedExercise:
    source_name = (raw.get("name") or "").strip() or "Ejercicio sin nombre"
    catalog_name = (raw.get("catalog_name") or "").strip() or source_name
    match = index.best(catalog_name) or index.best(source_name)

    sets = min(max(raw.get("sets") or 1, 1), 20)
    measurement = ExerciseMeasurement(raw.get("measurement") or "reps")
    duration = _positive_or_none(raw.get("duration_seconds"))
    if measurement == ExerciseMeasurement.TIME and duration is None:
        measurement = ExerciseMeasurement.REPS

    is_reps = measurement == ExerciseMeasurement.REPS
    reps = _shared_reps(raw, sets) if is_reps else None
    duration = None if is_reps else duration
    return ImportedExercise(
        source_name=source_name,
        exercise_id=match.item.id if match else None,
        exercise_name=match.item.name_es if match else None,
        new_exercise_name=None if match else catalog_name,
        sets=sets,
        measurement=measurement,
        reps=reps,
        duration_seconds=duration,
        rest_seconds=_positive_or_none(raw.get("rest_seconds")),
        tempo=raw.get("tempo"),
        superset_group=raw.get("superset_group"),
        notes=raw.get("notes"),
        planned_sets=_planned_sets(raw, measurement, sets, reps, duration),
    )


def _assign_weekdays(raw_days: list[dict[str, Any]]) -> list[DayOfWeek]:
    """Keep the weekdays the document names; spread the unnamed ones out."""
    named = [raw.get("day_of_week") for raw in raw_days]
    if all(named) and len(set(named)) == len(named):
        return [DayOfWeek(day) for day in named]
    count = min(len(raw_days), 7)
    return [DAY_ORDER[i] for i in SPREAD_BY_DAY_COUNT[count]]


def _imported_week(
    raw: dict[str, Any], number: int, index: NameIndex[Exercise]
) -> ImportedWeek:
    # A cardio or rest day has no exercises, only what the trainer wrote for it.
    raw_days = [
        day for day in raw.get("days") or [] if day.get("exercises") or day.get("notes")
    ][:7]
    weekdays = _assign_weekdays(raw_days) if raw_days else []
    days = []
    for raw_day, weekday in zip(raw_days, weekdays, strict=True):
        notes = [raw_day.get("label"), raw_day.get("notes")]
        days.append(
            ImportedDay(
                day_of_week=weekday,
                notes=" — ".join(n for n in notes if n) or None,
                exercises=[
                    _imported_exercise(ex, index)
                    for ex in raw_day.get("exercises") or []
                ],
            )
        )
    return ImportedWeek(week_number=number, notes=raw.get("notes"), days=days)


def build_draft(raw: dict[str, Any], index: NameIndex[Exercise]) -> RoutineImportDraft:
    raw_weeks = sorted(raw.get("weeks") or [], key=lambda w: w.get("week_number") or 0)
    weeks = [
        _imported_week(week, number, index)
        for number, week in enumerate(raw_weeks, start=1)
    ]
    weeks = [week for week in weeks if week.days] or [ImportedWeek(week_number=1)]
    return RoutineImportDraft(
        title=(raw.get("title") or "").strip()[:255] or "Rutina importada",
        notes=raw.get("notes"),
        # One week written down is, in practice, the week the client repeats.
        repeats=len(weeks) == 1,
        weeks=weeks,
    )


def preview(db: Session, text: str) -> RoutineImportDraft:
    raw = ai_client.complete_json(
        system=SYSTEM_PROMPT,
        user=text,
        schema_name="routine",
        schema=ROUTINE_SCHEMA,
    )
    draft = build_draft(raw, _exercise_index(db))
    missing = unread_lines(text, draft.weeks, draft.notes)
    return draft.model_copy(update={"missing_lines": missing})


def _resolve_exercise_ids(
    db: Session, trainer: Trainer, draft: RoutineImportDraft
) -> dict[str, str]:
    """Create each new exercise once, however many days it appears on."""
    created: dict[str, str] = {}
    for week in draft.weeks:
        for day in week.days:
            for exercise in day.exercises:
                if exercise.exercise_id is not None:
                    continue
                name = (exercise.new_exercise_name or "").strip()
                key = normalize(name)
                if key in created:
                    continue
                new_exercise = Exercise(
                    id=str(uuid.uuid4()),
                    created_by_trainer_id=trainer.id,
                    name_es=name,
                    source="trainer",
                )
                db.add(new_exercise)
                created[key] = new_exercise.id
    db.flush()
    return created


def _day_in(day: ImportedDay, created: dict[str, str]) -> TrainingDayIn:
    exercises = [
        TrainingDayExerciseIn(
            exercise_id=exercise.exercise_id
            or created[normalize(exercise.new_exercise_name or "")],
            order_index=position,
            sets=exercise.sets,
            measurement=exercise.measurement,
            reps=exercise.reps,
            duration_seconds=exercise.duration_seconds,
            rest_seconds=exercise.rest_seconds,
            tempo=exercise.tempo,
            superset_group=exercise.superset_group,
            notes=exercise.notes,
            planned_sets=exercise.planned_sets,
        )
        for position, exercise in enumerate(day.exercises)
    ]
    return TrainingDayIn(
        day_of_week=day.day_of_week,
        order_index=DAY_ORDER.index(day.day_of_week),
        notes=day.notes,
        exercises=exercises,
    )


def _check_nothing_left_to_fill(draft: RoutineImportDraft) -> None:
    for week in draft.weeks:
        for day in week.days:
            for exercise in day.exercises:
                targets = [exercise.reps] + [
                    planned.reps for planned in exercise.planned_sets or []
                ]
                if MISSING_REPS in targets:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=f"Faltan las repeticiones de «{exercise.source_name}»",
                    )


def confirm(
    db: Session, client: Client, trainer: Trainer, draft: RoutineImportDraft
) -> TrainingPlan:
    _check_nothing_left_to_fill(draft)
    created = _resolve_exercise_ids(db, trainer, draft)
    plan = TrainingPlan(
        client_id=client.id,
        title=draft.title,
        notes=draft.notes,
        repeats=draft.repeats,
        # Imported is not reviewed in full: it starts as a draft like a copy.
        status=PlanStatus.DRAFT,
    )
    plan.weeks = [
        TrainingWeek(
            week_number=week.week_number,
            notes=week.notes,
            days=[
                training_plan_service.build_day(db, _day_in(day, created))
                for day in week.days
            ],
        )
        for week in draft.weeks
    ]
    return training_plan_repository.create(db, plan)
