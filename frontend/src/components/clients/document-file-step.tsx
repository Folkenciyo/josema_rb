"use client";

import { useState } from "react";
import { FileText, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ErrorMessage } from "@/components/ui/feedback";
import { ModalActions } from "@/components/ui/modal";

const ACCEPTED_FILES = ".docx,.pdf,.txt";

interface DocumentFileStepProps {
  /** What happens with the document, in the trainer's words. */
  description: string;
  isReading: boolean;
  error: unknown;
  onRead: (file: File) => void;
  onCancel: () => void;
}

/** First step of reading a routine or a diet: choose the document. */
export function DocumentFileStep({
  description,
  isReading,
  error,
  onRead,
  onCancel,
}: DocumentFileStepProps) {
  const [file, setFile] = useState<File | null>(null);

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-slate-600">{description}</p>

      <label className="hover:border-brand-400 flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed border-slate-300 px-4 py-8 text-center hover:bg-slate-50">
        <FileText className="size-8 text-slate-400" />
        <span className="text-sm font-medium text-slate-700">
          {file ? file.name : "Elige un documento (.docx, .pdf o .txt)"}
        </span>
        <input
          type="file"
          accept={ACCEPTED_FILES}
          className="sr-only"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
      </label>

      {isReading && (
        <p className="text-center text-sm text-slate-500">
          La IA está leyendo el documento; puede tardar hasta medio minuto…
        </p>
      )}
      <ErrorMessage error={error} />

      <ModalActions>
        <Button variant="secondary" onClick={onCancel}>
          Cancelar
        </Button>
        <Button
          disabled={file === null}
          loading={isReading}
          onClick={() => file && onRead(file)}
        >
          <Sparkles className="size-4" />
          Leer con IA
        </Button>
      </ModalActions>
    </div>
  );
}
