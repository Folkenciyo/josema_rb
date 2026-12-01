import type { ImportedExercise, RoutineImportDraft } from "@/types/plan-import";

/** What the backend puts where the document gave no reps. */
export const MISSING_REPS = "?";

/** Where an exercise sits in the draft: week, day and position. */
export interface ExercisePath {
  week: number;
  day: number;
  exercise: number;
}

export function updateExercise(
  draft: RoutineImportDraft,
  path: ExercisePath,
  update: (exercise: ImportedExercise) => ImportedExercise,
): RoutineImportDraft {
  return {
    ...draft,
    weeks: draft.weeks.map((week, w) =>
      w !== path.week
        ? week
        : {
            ...week,
            days: week.days.map((day, d) =>
              d !== path.day
                ? day
                : {
                    ...day,
                    exercises: day.exercises.map((exercise, e) =>
                      e === path.exercise ? update(exercise) : exercise,
                    ),
                  },
            ),
          },
    ),
  };
}

/**
 * Per-set targets that just repeated the shared reps follow them; the ones the
 * document set apart ("12/10/8") keep their own.
 */
export function withReps(
  exercise: ImportedExercise,
  reps: string,
): ImportedExercise {
  return {
    ...exercise,
    reps,
    planned_sets:
      exercise.planned_sets?.map((planned) =>
        planned.reps === exercise.reps ? { ...planned, reps } : planned,
      ) ?? null,
  };
}

export function withCatalogExercise(
  exercise: ImportedExercise,
  exerciseId: string,
  exerciseName: string,
): ImportedExercise {
  return {
    ...exercise,
    exercise_id: exerciseId,
    exercise_name: exerciseName,
    new_exercise_name: null,
  };
}

/** Drop the match and create the exercise under the name the document used. */
export function asNewExercise(exercise: ImportedExercise): ImportedExercise {
  return {
    ...exercise,
    exercise_id: null,
    exercise_name: null,
    new_exercise_name: exercise.new_exercise_name ?? exercise.source_name,
  };
}

function allExercises(draft: RoutineImportDraft): ImportedExercise[] {
  return draft.weeks.flatMap((week) =>
    week.days.flatMap((day) => day.exercises),
  );
}

export function hasMissingReps(exercise: ImportedExercise): boolean {
  return (
    exercise.reps === MISSING_REPS ||
    (exercise.planned_sets ?? []).some((s) => s.reps === MISSING_REPS)
  );
}

/** Distinct names to create: the same one on two days is created once. */
export function newExerciseNames(draft: RoutineImportDraft): string[] {
  const names = allExercises(draft)
    .filter((exercise) => exercise.exercise_id === null)
    .map((exercise) => (exercise.new_exercise_name ?? "").trim());
  return [...new Set(names.map((name) => name.toLowerCase()))].map(
    (lower) => names.find((name) => name.toLowerCase() === lower) ?? lower,
  );
}

/** Why the draft cannot be created yet, or null when it can. */
export function blockingProblem(draft: RoutineImportDraft): string | null {
  if (!draft.title.trim()) {
    return "Ponle un título a la rutina.";
  }
  const exercises = allExercises(draft);
  if (exercises.length === 0) {
    return "La IA no ha encontrado ningún ejercicio en el documento.";
  }
  const unnamed = exercises.find(
    (e) => e.exercise_id === null && !(e.new_exercise_name ?? "").trim(),
  );
  if (unnamed) {
    return `Falta el nombre del ejercicio nuevo «${unnamed.source_name}».`;
  }
  const missing = exercises.find(hasMissingReps);
  if (missing) {
    return `Faltan las repeticiones de «${missing.source_name}».`;
  }
  return null;
}
