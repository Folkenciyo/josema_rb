"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { ExercisePickerDrawer } from "@/components/exercises/exercise-picker-drawer";
import { Button } from "@/components/ui/button";
import { ErrorMessage } from "@/components/ui/feedback";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Modal, ModalActions } from "@/components/ui/modal";
import { useExerciseMap } from "@/hooks/use-exercises";
import {
  useConfirmRoutineImport,
  usePreviewRoutineImport,
} from "@/hooks/use-training-plans";
import {
  blockingProblem,
  newExerciseNames,
  updateExercise,
  withCatalogExercise,
  type ExercisePath,
} from "@/lib/training/routine-import";
import { DAY_LABELS } from "@/types/common";
import type { RoutineImportDraft } from "@/types/plan-import";
import { DocumentFileStep } from "./document-file-step";
import { ImportedExerciseRow } from "./imported-exercise-row";

interface ImportRoutineModalProps {
  clientId: string;
  onClose: () => void;
}

/**
 * A routine written in a document, read by the AI and shown before anything is
 * saved: the trainer checks the matches and the gaps, then creates it.
 */
export function ImportRoutineModal({
  clientId,
  onClose,
}: ImportRoutineModalProps) {
  const router = useRouter();
  const [draft, setDraft] = useState<RoutineImportDraft | null>(null);
  const preview = usePreviewRoutineImport(clientId);
  const confirm = useConfirmRoutineImport(clientId);

  const create = () => {
    if (!draft) {
      return;
    }
    confirm.mutate(draft, {
      onSuccess: (plan) =>
        router.push(`/clients/${clientId}/training-plans/${plan.id}`),
    });
  };

  return (
    <Modal title="Rutina desde un documento" onClose={onClose}>
      {draft === null ? (
        <DocumentFileStep
          description="Sube la rutina en Word, PDF o texto. La IA la lee y te enseña cómo quedaría antes de guardar nada: los ejercicios que no tengas guardados se crearán al confirmar."
          isReading={preview.isPending}
          error={preview.error}
          onRead={(file) => preview.mutate(file, { onSuccess: setDraft })}
          onCancel={onClose}
        />
      ) : (
        <PreviewStep
          draft={draft}
          onChange={setDraft}
          error={confirm.error}
          isCreating={confirm.isPending}
          onBack={() => setDraft(null)}
          onCreate={create}
        />
      )}
    </Modal>
  );
}

function PreviewStep({
  draft,
  onChange,
  error,
  isCreating,
  onBack,
  onCreate,
}: {
  draft: RoutineImportDraft;
  onChange: (draft: RoutineImportDraft) => void;
  error: unknown;
  isCreating: boolean;
  onBack: () => void;
  onCreate: () => void;
}) {
  const [picking, setPicking] = useState<ExercisePath | null>(null);
  const { exerciseMap } = useExerciseMap();
  const problem = blockingProblem(draft);
  const toCreate = newExerciseNames(draft);

  return (
    <div className="flex flex-col gap-4">
      <Field label="Título">
        {(props) => (
          <Input
            {...props}
            value={draft.title}
            onChange={(event) =>
              onChange({ ...draft, title: event.target.value })
            }
          />
        )}
      </Field>

      {draft.notes && (
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm whitespace-pre-line text-slate-600">
          <span className="font-medium text-slate-700">Notas del plan:</span>{" "}
          {draft.notes}
        </p>
      )}

      {draft.missing_lines && draft.missing_lines.length > 0 && (
        <div
          role="alert"
          className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          <p className="font-medium">
            La IA se ha saltado esto del documento. Añádelo en el editor después
            de crear la rutina:
          </p>
          <ul className="list-disc pl-5">
            {draft.missing_lines.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
        </div>
      )}

      {toCreate.length > 0 && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Se crearán {toCreate.length}{" "}
          {toCreate.length === 1 ? "ejercicio nuevo" : "ejercicios nuevos"}, sin
          foto: {toCreate.join(", ")}. Si ya lo tienes guardado con otro nombre,
          elígelo en su fila.
        </p>
      )}

      {draft.weeks.map((week, w) => (
        <section key={week.week_number} className="flex flex-col gap-3">
          {draft.weeks.length > 1 && (
            <h3 className="font-semibold text-slate-900">
              Semana {week.week_number}
            </h3>
          )}
          {week.days.map((day, d) => (
            <div
              key={`${day.day_of_week}-${d}`}
              className="rounded-lg border border-slate-200 px-4"
            >
              <p className="pt-3 font-medium text-slate-900">
                {DAY_LABELS[day.day_of_week]}
                {day.notes && (
                  <span className="font-normal text-slate-500">
                    {" "}
                    · {day.notes}
                  </span>
                )}
              </p>
              <ul className="divide-y divide-slate-100">
                {day.exercises.map((exercise, e) => {
                  const path = { week: w, day: d, exercise: e };
                  return (
                    <ImportedExerciseRow
                      key={e}
                      exercise={exercise}
                      onChange={(updated) =>
                        onChange(updateExercise(draft, path, () => updated))
                      }
                      onPickFromCatalog={() => setPicking(path)}
                    />
                  );
                })}
              </ul>
            </div>
          ))}
        </section>
      ))}

      <p className="text-xs text-slate-500">
        Se guarda como borrador: podrás ajustar el resto en el editor de
        siempre.
      </p>
      <ErrorMessage error={error} />
      {problem && <p className="text-sm text-red-600">{problem}</p>}

      <ModalActions>
        <Button variant="secondary" onClick={onBack}>
          Otro documento
        </Button>
        <Button
          disabled={problem !== null}
          loading={isCreating}
          onClick={onCreate}
        >
          Crear rutina
        </Button>
      </ModalActions>

      {picking && (
        <ExercisePickerDrawer
          title="Elegir ejercicio guardado"
          onClose={() => setPicking(null)}
          onConfirm={([exerciseId]) => {
            const chosen = exerciseId ? exerciseMap.get(exerciseId) : undefined;
            if (chosen) {
              onChange(
                updateExercise(draft, picking, (exercise) =>
                  withCatalogExercise(exercise, chosen.id, chosen.name_es),
                ),
              );
            }
            setPicking(null);
          }}
        />
      )}
    </div>
  );
}
