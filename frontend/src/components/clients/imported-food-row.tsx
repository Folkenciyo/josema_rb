"use client";

import { Check, RefreshCw } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/cn";
import { withAmount, withNewFoodName } from "@/lib/diet/diet-import";
import type { ImportedFoodItem } from "@/types/diet-import";

interface ImportedFoodRowProps {
  item: ImportedFoodItem;
  /** Shown before the first option of a group: "o" between the rest. */
  isOption: boolean;
  onChange: (item: ImportedFoodItem) => void;
  onPickFromCatalog: () => void;
}

export function ImportedFoodRow({
  item,
  isOption,
  onChange,
  onPickFromCatalog,
}: ImportedFoodRowProps) {
  const newFood = item.food_id === null ? item.new_food : null;

  return (
    <li className="flex flex-col gap-1.5 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          {isOption && <span className="text-xs text-slate-400">o</span>}
          {newFood ? (
            <>
              <Badge className="bg-amber-100 text-amber-800">Nuevo</Badge>
              <Input
                aria-label={`Nombre del alimento nuevo «${item.source_text}»`}
                value={newFood.name}
                onChange={(event) =>
                  onChange(withNewFoodName(item, event.target.value))
                }
                className="h-8 max-sm:h-11"
              />
            </>
          ) : (
            <p className="flex items-center gap-1.5 font-medium text-slate-800">
              <Check className="size-4 shrink-0 text-emerald-600" />
              {item.food_name}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Input
            type="number"
            min={0}
            step="any"
            aria-label="Cantidad"
            aria-invalid={item.quantity_unclear}
            value={item.quantity_amount || ""}
            onChange={(event) =>
              onChange(withAmount(item, Number(event.target.value)))
            }
            className={cn("w-20", item.quantity_unclear && "bg-amber-50")}
          />
          <span className="w-14 text-sm text-slate-600">
            {item.quantity_unit}
          </span>
          <Button size="sm" variant="ghost" onClick={onPickFromCatalog}>
            <RefreshCw className="size-4" />
            {newFood ? "Elegir guardado" : "Cambiar"}
          </Button>
        </div>
      </div>
      {item.quantity_unclear && (
        <p className="text-xs font-medium text-amber-700">
          Revisa la cantidad: «{item.quantity_label}» no se puede pasar a{" "}
          {item.quantity_unit} sin saber cuánto pesa.
        </p>
      )}
      <p className="text-xs text-slate-500">
        Leído: {item.source_text}
        {newFood &&
          ` · estimado por la IA: ${newFood.calories} kcal, ` +
            `${newFood.protein_g} g prot. por ${newFood.unit_amount} ${newFood.unit_type}`}
      </p>
    </li>
  );
}
