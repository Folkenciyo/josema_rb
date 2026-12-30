import type { DayOfWeek, ExerciseMeasurement } from "./common";
import type { PlannedSetInput } from "./training-plan";

/** One exercise as the AI read it, before anything is saved. */
export interface ImportedExercise {
  /** As the document wrote it. */
  source_name: string;
  /** The saved exercise it matched; null means a new one will be created. */
  exercise_id: string | null;
  exercise_name: string | null;
  new_exercise_name: string | null;
  sets: number;
  measurement: ExerciseMeasurement;
  /** "?" when the document gave none: the trainer has to fill it in. */
  reps: string | null;
  duration_seconds: number | null;
  rest_seconds: number | null;
  tempo: string | null;
  superset_group: number | null;
  notes: string | null;
  planned_sets: PlannedSetInput[] | null;
}

export interface ImportedDay {
  day_of_week: DayOfWeek;
  notes: string | null;
  exercises: ImportedExercise[];
}

export interface ImportedWeek {
  week_number: number;
  notes: string | null;
  days: ImportedDay[];
}

/** Goes out as the preview and comes back, corrected, as the confirmation. */
export interface RoutineImportDraft {
  title: string;
  notes: string | null;
  repeats: boolean;
  weeks: ImportedWeek[];
  /** Lines of the document that did not make it into the draft. */
  missing_lines?: string[];
}
