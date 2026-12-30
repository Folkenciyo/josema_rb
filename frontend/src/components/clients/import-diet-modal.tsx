"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { FoodPickerDrawer } from "@/components/diet/food-picker-drawer";
import { Button } from "@/components/ui/button";
import { ErrorMessage } from "@/components/ui/feedback";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { Modal, ModalActions } from "@/components/ui/modal";
import {
  useConfirmDietImport,
  usePreviewDietImport,
} from "@/hooks/use-diet-plans";
import {
  blockingProblem,
  newFoodNames,
  newFoodsWithoutCalories,
  updateItem,
  withCatalogFood,
  type ItemPath,
} from "@/lib/diet/diet-import";
import type { DietImportDraft, ImportedMeal } from "@/types/diet-import";
import { DocumentFileStep } from "./document-file-step";
import { ImportedFoodRow } from "./imported-food-row";

interface ImportDietModalProps {
  clientId: string;
  onClose: () => void;
}

/**
 * A diet written in a document, read by the AI and shown before anything is saved:
 * the trainer checks the foods, the amounts and the new ones, then creates it.
 */
export function ImportDietModal({ clientId, onClose }: ImportDietModalProps) {
  const router = useRouter();
  const [draft, setDraft] = useState<DietImportDraft | null>(null);
  const preview = usePreviewDietImport(clientId);
  const confirm = useConfirmDietImport(clientId);

  const create = () => {
    if (!draft) {
      return;
    }
    confirm.mutate(draft, {
      onSuccess: (plan) =>
        router.push(`/clients/${clientId}/diet-plans/${plan.id}`),
    });
  };

  return (
    <Modal title="Dieta desde un documento" onClose={onClose}>
      {draft === null ? (
        <DocumentFileStep
          description="Sube la dieta en Word, PDF o texto. La IA la lee y te enseña cómo quedaría antes de guardar nada: los alimentos y las comidas que no tengas se crearán al confirmar, y se pondrá el mismo menú los siete días."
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

function mealHeading(meal: ImportedMeal): string {
  const time = meal.time_of_day?.slice(0, 5);
  return time ? `${meal.name} · ${time}` : meal.name;
}

function PreviewStep({
  draft,
  onChange,
  error,
  isCreating,
  onBack,
  onCreate,
}: {
  draft: DietImportDraft;
  onChange: (draft: DietImportDraft) => void;
  error: unknown;
  isCreating: boolean;
  onBack: () => void;
  onCreate: () => void;
}) {
  const [picking, setPicking] = useState<ItemPath | null>(null);
  const problem = blockingProblem(draft);
  const toCreate = newFoodNames(draft);
  const withoutCalories = newFoodsWithoutCalories(draft);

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
      <Field label="Indicaciones generales">
        {(props) => (
          <Textarea
            {...props}
            value={draft.notes ?? ""}
            onChange={(event) =>
              onChange({ ...draft, notes: event.target.value || null })
            }
          />
        )}
      </Field>

      {toCreate.length > 0 && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Se crearán {toCreate.length}{" "}
          {toCreate.length === 1 ? "alimento nuevo" : "alimentos nuevos"} con
          valores estimados por la IA: {toCreate.join(", ")}. Si ya lo tienes
          guardado, elígelo en su fila; si no, revisa sus valores luego en
          Alimentos.
        </p>
      )}

      {withoutCalories.length > 0 && (
        <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          La IA no ha sabido darle calorías a: {withoutCalories.join(", ")}. Si
          no son cápsulas o algo que de verdad no aporta, elige uno guardado o
          complétalos en Alimentos después de crear la dieta.
        </p>
      )}

      {draft.meals.map((meal, m) => (
        <section
          key={`${meal.name}-${m}`}
          className="rounded-lg border border-slate-200 px-4"
        >
          <p className="pt-3 font-medium text-slate-900">
            {mealHeading(meal)}
            {meal.alternative_group && (
              <span className="font-normal text-slate-500">
                {" "}
                · versión alternativa
              </span>
            )}
          </p>
          {meal.notes && (
            <p className="text-xs text-slate-500 italic">{meal.notes}</p>
          )}
          <ul className="divide-y divide-slate-100">
            {meal.items.map((item, i) => {
              const previous = meal.items[i - 1];
              const isOption =
                item.alternative_group !== null &&
                previous?.alternative_group === item.alternative_group;
              return (
                <ImportedFoodRow
                  key={i}
                  item={item}
                  isOption={isOption}
                  onChange={(updated) =>
                    onChange(
                      updateItem(draft, { meal: m, item: i }, () => updated),
                    )
                  }
                  onPickFromCatalog={() => setPicking({ meal: m, item: i })}
                />
              );
            })}
          </ul>
        </section>
      ))}

      <p className="text-xs text-slate-500">
        Se guarda como borrador, con el mismo menú los siete días: podrás
        cambiar días y comidas en el editor de siempre.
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
          Crear dieta
        </Button>
      </ModalActions>

      {picking && (
        <FoodPickerDrawer
          title="Elegir alimento guardado"
          onClose={() => setPicking(null)}
          onConfirm={([food]) => {
            if (food) {
              onChange(
                updateItem(draft, picking, (item) =>
                  withCatalogFood(item, food),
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
