"use client";

import { Check, Plus, RefreshCw } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/cn";
import {
  asNewExercise,
  hasMissingReps,
  withReps,
} from "@/lib/training/routine-import";
import type { ImportedExercise } from "@/types/plan-import";

interface ImportedExerciseRowProps {
  exercise: ImportedExercise;
  onChange: (exercise: ImportedExercise) => void;
  onPickFromCatalog: () => void;
}

/** "12/10/8 · última al fallo": what the per-set targets say, read-only. */
function describeSets(exercise: ImportedExercise): string | null {
  const planned = exercise.planned_sets ?? [];
  if (planned.length === 0) {
    return null;
  }
  const parts: string[] = [];
  const reps = planned.map((s) => s.reps ?? "");
  if (new Set(reps).size > 1) {
    parts.push(reps.join("/"));
  }
  const failures = planned.filter((s) => s.modifier === "to_failure").length;
  if (failures === planned.length) {
    parts.push("todas al fallo");
  } else if (failures > 0) {
    parts.push("última al fallo");
  }
  const rir = planned.find((s) => s.modifier === "rir")?.rir_value;
  if (rir != null) {
    parts.push(`RIR ${rir}`);
  }
  return parts.join(" · ") || null;
}

function target(exercise: ImportedExercise): string {
  return exercise.measurement === "time"
    ? `${exercise.duration_seconds ?? 0} s`
    : (exercise.reps ?? "");
}

export function ImportedExerciseRow({
  exercise,
  onChange,
  onPickFromCatalog,
}: ImportedExerciseRowProps) {
  const isNew = exercise.exercise_id === null;
  const missingReps = hasMissingReps(exercise);
  const setsDetail = describeSets(exercise);

  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          {isNew ? (
            <div className="flex items-center gap-2">
              <Badge className="bg-amber-100 text-amber-800">Nuevo</Badge>
              <Input
                aria-label={`Nombre del ejercicio nuevo «${exercise.source_name}»`}
                value={exercise.new_exercise_name ?? ""}
                onChange={(event) =>
                  onChange({
                    ...exercise,
                    new_exercise_name: event.target.value,
                  })
                }
                className="h-8 max-sm:h-11"
              />
            </div>
          ) : (
            <p className="flex items-center gap-1.5 font-medium text-slate-800">
              <Check className="size-4 shrink-0 text-emerald-600" />
              {exercise.exercise_name}
            </p>
          )}
          <p className="mt-0.5 text-xs text-slate-500">
            En el documento: «{exercise.source_name}»
            {exercise.superset_group !== null &&
              ` · superserie ${exercise.superset_group}`}
          </p>
        </div>
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" onClick={onPickFromCatalog}>
            <RefreshCw className="size-4" />
            {isNew ? "Elegir guardado" : "Cambiar"}
          </Button>
          {!isNew && (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => onChange(asNewExercise(exercise))}
            >
              <Plus className="size-4" />
              Crear nuevo
            </Button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <Input
          type="number"
          min={1}
          max={20}
          aria-label="Series"
          value={exercise.sets}
          onChange={(event) =>
            onChange({
              ...exercise,
              sets: Math.max(1, Number(event.target.value) || 1),
              // Per-set targets no longer fit a different number of sets.
              planned_sets: null,
            })
          }
          className="w-16"
        />
        <span>×</span>
        {exercise.measurement === "reps" ? (
          <Input
            aria-label="Repeticiones"
            aria-invalid={missingReps}
            placeholder="reps"
            value={exercise.reps === "?" ? "" : (exercise.reps ?? "")}
            onChange={(event) =>
              onChange(withReps(exercise, event.target.value || "?"))
            }
            className={cn("w-24", missingReps && "bg-red-50")}
          />
        ) : (
          <span>{target(exercise)}</span>
        )}
        {exercise.rest_seconds !== null && (
          <span className="text-xs">descanso {exercise.rest_seconds} s</span>
        )}
        {setsDetail && (
          <span className="text-xs font-medium text-slate-700">
            {setsDetail}
          </span>
        )}
      </div>
      {exercise.notes && (
        <p className="text-xs text-slate-500 italic">{exercise.notes}</p>
      )}
    </li>
  );
}
