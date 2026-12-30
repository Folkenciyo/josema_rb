"""A routine read from a document, shown to the trainer before anything is saved.

The same shape goes out as the preview and comes back as the confirmation, with
whatever the trainer corrected in between.
"""

from pydantic import BaseModel, Field, model_validator

from app.models.training_plan import DayOfWeek, ExerciseMeasurement
from app.schemas.training_plan import PlannedSetIn


class ImportedExercise(BaseModel):
    # As the document wrote it, so the trainer can tell what the guess was for.
    source_name: str
    # The saved exercise it was matched to; null means a new one gets created.
    exercise_id: str | None = None
    exercise_name: str | None = None
    # Name for the exercise created when there is no match.
    new_exercise_name: str | None = None
    sets: int = Field(ge=1, le=20)
    measurement: ExerciseMeasurement = ExerciseMeasurement.REPS
    reps: str | None = None
    duration_seconds: int | None = None
    rest_seconds: int | None = None
    tempo: str | None = None
    superset_group: int | None = None
    notes: str | None = None
    planned_sets: list[PlannedSetIn] | None = None

    @model_validator(mode="after")
    def check_new_exercise_has_a_name(self) -> "ImportedExercise":
        if self.exercise_id is None and not (self.new_exercise_name or "").strip():
            raise ValueError("A new exercise needs a name")
        return self


class ImportedDay(BaseModel):
    day_of_week: DayOfWeek
    notes: str | None = None
    exercises: list[ImportedExercise] = []


class ImportedWeek(BaseModel):
    week_number: int = Field(ge=1)
    notes: str | None = None
    days: list[ImportedDay] = []


class RoutineImportDraft(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    notes: str | None = None
    repeats: bool = False
    weeks: list[ImportedWeek] = Field(min_length=1)
    # Lines of the document that did not make it into the draft.
    missing_lines: list[str] = []
