import type { ImportedExercise, RoutineImportDraft } from "@/types/plan-import";
import {
  asNewExercise,
  blockingProblem,
  newExerciseNames,
  updateExercise,
  withCatalogExercise,
  withReps,
} from "./routine-import";

function exercise(overrides: Partial<ImportedExercise> = {}): ImportedExercise {
  return {
    source_name: "Sentadilla",
    exercise_id: "squat",
    exercise_name: "Sentadilla con barra",
    new_exercise_name: null,
    sets: 3,
    measurement: "reps",
    reps: "10",
    duration_seconds: null,
    rest_seconds: null,
    tempo: null,
    superset_group: null,
    notes: null,
    planned_sets: null,
    ...overrides,
  };
}

function draft(...exercises: ImportedExercise[]): RoutineImportDraft {
  return {
    title: "Hipertrofia",
    notes: null,
    repeats: true,
    weeks: [
      {
        week_number: 1,
        notes: null,
        days: [{ day_of_week: "monday", notes: null, exercises }],
      },
    ],
  };
}

describe("updateExercise", () => {
  it("replaces only the exercise at the path, leaving the draft untouched", () => {
    const original = draft(exercise(), exercise({ source_name: "Prensa" }));

    const updated = updateExercise(
      original,
      { week: 0, day: 0, exercise: 1 },
      (e) => withReps(e, "12"),
    );

    expect(updated.weeks[0].days[0].exercises[1].reps).toBe("12");
    expect(updated.weeks[0].days[0].exercises[0].reps).toBe("10");
    expect(original.weeks[0].days[0].exercises[1].reps).toBe("10");
  });
});

describe("withReps", () => {
  it("moves the sets that repeated the old target and keeps the custom ones", () => {
    const updated = withReps(
      exercise({
        reps: "?",
        planned_sets: [
          { set_number: 1, reps: "?", modifier: "normal" },
          { set_number: 2, reps: "8", modifier: "to_failure" },
        ],
      }),
      "10",
    );

    expect(updated.planned_sets?.map((s) => s.reps)).toEqual(["10", "8"]);
  });
});

describe("matching", () => {
  it("turns a match into a new exercise under the document's name", () => {
    const updated = asNewExercise(
      exercise({ source_name: "Sentadilla goblet" }),
    );

    expect(updated.exercise_id).toBeNull();
    expect(updated.new_exercise_name).toBe("Sentadilla goblet");
  });

  it("picking from the catalog drops the new name", () => {
    const updated = withCatalogExercise(
      asNewExercise(exercise()),
      "goblet",
      "Sentadilla goblet",
    );

    expect(updated.new_exercise_name).toBeNull();
    expect(updated.exercise_name).toBe("Sentadilla goblet");
  });
});

describe("newExerciseNames", () => {
  it("lists each new exercise once, whatever its case", () => {
    const names = newExerciseNames(
      draft(
        exercise({ exercise_id: null, new_exercise_name: "Face pull" }),
        exercise({ exercise_id: null, new_exercise_name: "face pull" }),
        exercise(),
      ),
    );

    expect(names).toEqual(["Face pull"]);
  });
});

describe("blockingProblem", () => {
  it("is null for a draft ready to create", () => {
    expect(blockingProblem(draft(exercise()))).toBeNull();
  });

  it("asks for reps the document did not give", () => {
    expect(blockingProblem(draft(exercise({ reps: "?" })))).toContain(
      "Sentadilla",
    );
  });

  it("asks for a name for a new exercise", () => {
    const problem = blockingProblem(
      draft(exercise({ exercise_id: null, new_exercise_name: " " })),
    );

    expect(problem).toContain("nombre");
  });
});
