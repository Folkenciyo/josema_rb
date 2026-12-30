"""What the document asks for and the draft left out.

The model sometimes skips a line without saying so, and a missing exercise is
much harder to spot in the preview than a wrong one.
"""

import re

from app.schemas.routine_import import ImportedExercise, ImportedWeek
from app.services.name_matching import normalize

# Where the sets of a written exercise start: "4 x 12", "15 15 12 12", or the
# first numeric cell of a table row.
_SETS = re.compile(r"\d+\s*[x×]\s*\d+|(?:\d+[ /\-]+){2,}\d+|\|\s*\d")


def _words(text: str) -> frozenset[str]:
    return frozenset(normalize(text).split())


def _take(names: list[frozenset[str]], wanted: frozenset[str]) -> bool:
    """Use up the exercise that stands for a line: each one covers only one."""
    for matches in (
        lambda name: name == wanted,
        # "A + B" is one line and two exercises; a name may also be shortened.
        lambda name: bool(name) and (name <= wanted or wanted <= name),
    ):
        for position, name in enumerate(names):
            if matches(name):
                del names[position]
                return True
    return False


def unread_lines(
    text: str, weeks: list[ImportedWeek], plan_notes: str | None
) -> list[str]:
    exercises: list[ImportedExercise] = [
        exercise for week in weeks for day in week.days for exercise in day.exercises
    ]
    names = [_words(exercise.source_name) for exercise in exercises]
    notes = [plan_notes] + [day.notes for week in weeks for day in week.days]
    noted = _words(" ".join(note for note in notes if note))

    missing = []
    for line in text.splitlines():
        sets = _SETS.search(line)
        if sets is None:
            continue
        wanted = _words(line[: sets.start()])
        if wanted and not _take(names, wanted) and not wanted <= noted:
            missing.append(line.strip())
    return missing
