from app.schemas.routine_import import ImportedDay, ImportedExercise, ImportedWeek
from app.services.routine_import_check import unread_lines


def _weeks(*names: str, notes: str | None = None) -> list[ImportedWeek]:
    exercises = [
        ImportedExercise(source_name=name, new_exercise_name=name, sets=4, reps="12")
        for name in names
    ]
    day = ImportedDay(day_of_week="monday", notes=notes, exercises=exercises)
    return [ImportedWeek(week_number=1, days=[day])]


def test_a_skipped_line_is_reported() -> None:
    text = "Pres Francés 4 x 10\nPatada de triceps 15 15 12 12"

    assert unread_lines(text, _weeks("Pres Francés"), None) == [
        "Patada de triceps 15 15 12 12"
    ]


def test_a_skipped_table_row_is_reported() -> None:
    text = "Ejercicio | Series | Reps\nPress banca | 4 | 8-10\nRemo | 3 | 12"

    assert unread_lines(text, _weeks("Press banca"), None) == ["Remo | 3 | 12"]


def test_an_exercise_written_twice_needs_to_be_read_twice() -> None:
    text = "Prensa 4 x 15\nPrensa 4 x 12"

    assert unread_lines(text, _weeks("Prensa"), None) == ["Prensa 4 x 12"]


def test_a_superset_line_and_an_indication_are_not_reported() -> None:
    text = (
        "Jalón abierto + Jalón inverso 15 15 12 12\n"
        "Alternar un ejercicio de lumbar 4 x 15 un día"
    )

    weeks = _weeks("Jalón abierto", "Jalón inverso")
    notes = "Alternar un ejercicio de lumbar y otro de abdominales"

    assert unread_lines(text, weeks, notes) == []
