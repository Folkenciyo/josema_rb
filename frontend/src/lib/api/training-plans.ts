import { api } from "./http";
import type {
  TrainingDayInput,
  TrainingPlan,
  TrainingPlanDetail,
  TrainingPlanInput,
  TrainingWeek,
} from "@/types/training-plan";
import type { RoutineImportDraft } from "@/types/plan-import";

export function listTrainingPlans(clientId: string): Promise<TrainingPlan[]> {
  return api.get<TrainingPlan[]>(`/clients/${clientId}/training-plans`);
}

export function createTrainingPlan(
  clientId: string,
  input: TrainingPlanInput,
): Promise<TrainingPlan> {
  return api.post<TrainingPlan>(`/clients/${clientId}/training-plans`, input);
}

export function getTrainingPlan(planId: string): Promise<TrainingPlanDetail> {
  return api.get<TrainingPlanDetail>(`/training-plans/${planId}`);
}

export function updateTrainingPlan(
  planId: string,
  input: Partial<TrainingPlanInput>,
): Promise<TrainingPlan> {
  return api.patch<TrainingPlan>(`/training-plans/${planId}`, input);
}

export function deleteTrainingPlan(planId: string): Promise<void> {
  return api.delete(`/training-plans/${planId}`);
}

export function addTrainingWeek(
  planId: string,
  weekNumber: number,
  notes: string | null = null,
): Promise<TrainingWeek> {
  return api.post<TrainingWeek>(`/training-plans/${planId}/weeks`, {
    week_number: weekNumber,
    notes,
  });
}

/** Transactional replacement of every day (and exercise) in the week. */
export function setTrainingWeekDays(
  weekId: string,
  days: TrainingDayInput[],
): Promise<TrainingWeek> {
  return api.put<TrainingWeek>(`/training-weeks/${weekId}/days`, { days });
}

/** Drops a week; the backend renumbers the ones after it. */
export function deleteTrainingWeek(weekId: string): Promise<void> {
  return api.delete(`/training-weeks/${weekId}`);
}

export function duplicateTrainingWeek(
  weekId: string,
  weekNumber: number,
): Promise<TrainingWeek> {
  return api.post<TrainingWeek>(`/training-weeks/${weekId}/duplicate`, {
    week_number: weekNumber,
  });
}

/** Reusable routines: a plan with no client, owned by the trainer. */
export function listTrainingTemplates(): Promise<TrainingPlan[]> {
  return api.get<TrainingPlan[]>("/training-templates");
}

export function createTrainingTemplate(title: string): Promise<TrainingPlan> {
  return api.post<TrainingPlan>("/training-templates", { title });
}

/** Copies a template — or another client's routine — onto this client. */
export function copyTrainingPlanToClient(
  clientId: string,
  sourcePlanId: string,
  title?: string,
): Promise<TrainingPlan> {
  return api.post<TrainingPlan>(
    `/clients/${clientId}/training-plans/from/${sourcePlanId}`,
    { title: title ?? null },
  );
}

/**
 * A second copy of a routine in the library, to be edited apart. Duplicating a
 * template is saving it as a template again, which is the same copy either way.
 */
export function duplicateTrainingTemplate(
  templateId: string,
  title: string,
): Promise<TrainingPlan> {
  return saveTrainingPlanAsTemplate(templateId, title);
}

export function saveTrainingPlanAsTemplate(
  planId: string,
  title?: string,
): Promise<TrainingPlan> {
  return api.post<TrainingPlan>(`/training-plans/${planId}/save-as-template`, {
    title: title ?? null,
  });
}

/** The AI reads the document; nothing is saved until the draft comes back. */
export function previewTrainingPlanImport(
  clientId: string,
  file: File,
): Promise<RoutineImportDraft> {
  const formData = new FormData();
  formData.append("file", file);
  return api.postForm<RoutineImportDraft>(
    `/clients/${clientId}/training-plans/import/preview`,
    formData,
  );
}

/** Creates the reviewed routine, and any exercise it was missing. */
export function confirmTrainingPlanImport(
  clientId: string,
  draft: RoutineImportDraft,
): Promise<TrainingPlan> {
  return api.post<TrainingPlan>(
    `/clients/${clientId}/training-plans/import`,
    draft,
  );
}
