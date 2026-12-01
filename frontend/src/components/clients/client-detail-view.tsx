"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  MessageCircle,
  Pencil,
  RotateCcw,
  Trash2,
  UserMinus,
} from "lucide-react";

import {
  useClient,
  useDeactivateClient,
  useDeleteClient,
  useReactivateClient,
  useUpdateClient,
} from "@/hooks/use-clients";
import { useCreateTrainingPlan } from "@/hooks/use-training-plans";
import { useCreateDietPlan } from "@/hooks/use-diet-plans";
import { PlanForm } from "@/components/plans/plan-form";
import { DietPlanForm } from "@/components/diet/diet-plan-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ErrorMessage, LoadingState } from "@/components/ui/feedback";
import { Modal } from "@/components/ui/modal";
import { PageHeader } from "@/components/ui/page-header";
import { requestBurst } from "@/lib/particles/pending-burst";
import { toMailtoHref, toTelHref, toWhatsAppHref } from "@/lib/contact";
import { calculateAge, formatDate } from "@/lib/format";
import { SEX_LABELS, type ClientDetail, type Sex } from "@/types/client";
import { BodyMeasurementsCard } from "./body-measurements-card";
import { ClientForm } from "./client-form";
import { MeasurementsCard } from "./measurements-card";
import { PinnedQuoteCard } from "./pinned-quote-card";
import { PortalAccessCard } from "./portal-access-card";
import { QuestionnaireCard } from "./questionnaire-card";
import { PhotosSummaryCard } from "./photos-summary-card";
import { PlanHistoryCard } from "./plan-history-card";
import { TrainingCalendarCard } from "./training-calendar-card";
import { WorkoutsCard } from "./workouts-card";
import { ImportDietModal } from "./import-diet-modal";
import { ImportRoutineModal } from "./import-routine-modal";
import { UseRoutineModal } from "./use-routine-modal";
import { ExerciseProgressionCard } from "./exercise-progression-card";

function DetailRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 px-5 py-2.5 text-sm">
      <span className="text-slate-500">{label}</span>
      <span className="text-right font-medium text-slate-800">{value}</span>
    </div>
  );
}

/** Contact details are links so the trainer can write or call straight from the phone. */
function ContactValue({
  href,
  text,
}: {
  href: string | null;
  text: string | null;
}) {
  if (!text) {
    return <>—</>;
  }

  if (!href) {
    return <>{text}</>;
  }

  return (
    <a
      href={href}
      className="text-brand-700 hover:underline max-sm:inline-flex max-sm:min-h-11 max-sm:items-center"
    >
      {text}
    </a>
  );
}

function ClientProfileCard({ client }: { client: ClientDetail }) {
  const age = calculateAge(client.birth_date);
  const sexLabel = client.sex
    ? (SEX_LABELS[client.sex as Sex] ?? client.sex)
    : "—";
  const whatsAppHref = toWhatsAppHref(client.phone);

  return (
    <Card>
      <CardHeader title="Ficha" />
      <div className="divide-y divide-slate-100">
        <DetailRow
          label="Email"
          value={
            <ContactValue
              href={toMailtoHref(client.email)}
              text={client.email}
            />
          }
        />
        <DetailRow
          label="Teléfono"
          value={
            <span className="inline-flex items-center gap-2">
              <ContactValue
                href={toTelHref(client.phone)}
                text={client.phone}
              />
              {whatsAppHref && (
                <a
                  href={whatsAppHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Escribir por WhatsApp"
                  className="text-emerald-600 hover:text-emerald-700 max-sm:-my-3.5 max-sm:p-3.5"
                >
                  <MessageCircle className="size-4" />
                  <span className="sr-only">Escribir por WhatsApp</span>
                </a>
              )}
            </span>
          }
        />
        <DetailRow
          label="Nacimiento"
          value={
            client.birth_date
              ? `${formatDate(client.birth_date)}${age !== null ? ` (${age} años)` : ""}`
              : "—"
          }
        />
        <DetailRow label="Sexo" value={sexLabel} />
        <DetailRow
          label="Altura"
          value={client.height_cm ? `${client.height_cm} cm` : "—"}
        />
        <DetailRow
          label="Cliente desde"
          value={formatDate(client.created_at)}
        />
      </div>
      {(client.goals || client.notes) && (
        <div className="space-y-3 border-t border-slate-100 px-5 py-4">
          {client.goals && (
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase">
                Objetivos
              </p>
              <p className="mt-1 text-sm whitespace-pre-line text-slate-700">
                {client.goals}
              </p>
            </div>
          )}
          {client.notes && (
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase">
                Notas
              </p>
              <p className="mt-1 text-sm whitespace-pre-line text-slate-700">
                {client.notes}
              </p>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

export function ClientDetailView({ clientId }: { clientId: string }) {
  const router = useRouter();
  const [isEditOpen, setEditOpen] = useState(false);
  const [isTrainingPlanOpen, setTrainingPlanOpen] = useState(false);
  const [isDietPlanOpen, setDietPlanOpen] = useState(false);
  const [isUseRoutineOpen, setUseRoutineOpen] = useState(false);
  const [isImportRoutineOpen, setImportRoutineOpen] = useState(false);
  const [isImportDietOpen, setImportDietOpen] = useState(false);

  const { data: client, isPending, error } = useClient(clientId);
  const updateClient = useUpdateClient(clientId);
  const deactivateClient = useDeactivateClient();
  const deleteClient = useDeleteClient();
  const reactivateClient = useReactivateClient();
  const createTrainingPlan = useCreateTrainingPlan(clientId);
  const createDietPlan = useCreateDietPlan(clientId);

  // Checked before the error below: deleting invalidates this very file, so the
  // refetch that follows answers 404 while the browser is still on this screen.
  // That 404 is the expected end of a delete, not something to show the trainer.
  if (deleteClient.isSuccess) {
    return null;
  }

  if (isPending) {
    return <LoadingState />;
  }

  if (error || !client) {
    return (
      <ErrorMessage error={error ?? new Error("Cliente no encontrado.")} />
    );
  }

  const handleDeactivate = () => {
    if (
      window.confirm(
        `¿Marcar a ${client.full_name} como inactivo? Su historial de planes se conserva.`,
      )
    ) {
      deactivateClient.mutate(clientId, {
        onSuccess: () => router.push("/clients"),
      });
    }
  };

  const handleDelete = () => {
    if (
      !window.confirm(
        `¿Eliminar a ${client.full_name} para siempre?

Se borran sus rutinas, dietas, pesos, medidas, fotos, entrenos y respuestas del cuestionario. Su enlace del portal deja de funcionar. Esto no se puede deshacer.

Si solo quieres darle de baja, usa Desactivar.`,
      )
    ) {
      return;
    }

    deleteClient.mutate(clientId, {
      onSuccess: () => {
        // The listing plays it: this screen is about to stop existing, and the
        // client gone from the list is what the burst is about.
        requestBurst();
        router.push("/clients");
      },
    });
  };

  return (
    <>
      <Link
        href="/clients"
        className="mb-4 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800 max-sm:mb-2 max-sm:min-h-11"
      >
        <ArrowLeft className="size-4" />
        Clientes
      </Link>

      <PageHeader
        title={client.full_name}
        description={client.active ? undefined : "Cliente inactivo"}
        action={
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => setEditOpen(true)}>
              <Pencil className="size-4" />
              Editar
            </Button>
            {client.active ? (
              <Button
                variant="secondary"
                onClick={handleDeactivate}
                loading={deactivateClient.isPending}
              >
                <UserMinus className="size-4" />
                Desactivar
              </Button>
            ) : (
              <Button
                onClick={() => reactivateClient.mutate(clientId)}
                loading={reactivateClient.isPending}
              >
                <RotateCcw className="size-4" />
                Reactivar
              </Button>
            )}
            <Button
              variant="danger"
              onClick={handleDelete}
              loading={deleteClient.isPending}
              title="Borra al cliente y todo su historial. No tiene vuelta atrás."
            >
              <Trash2 className="size-4" />
              Eliminar
            </Button>
          </div>
        }
      />

      {!client.active && (
        <div className="mb-4">
          <Badge className="bg-slate-200 text-slate-600">Inactivo</Badge>
        </div>
      )}

      <ErrorMessage
        error={
          deactivateClient.error ?? deleteClient.error ?? reactivateClient.error
        }
      />

      {/* `min-w-0` on both columns: without it a wide child — the measurements
          table — sets the minimum width of the grid and takes the page with it. */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="flex min-w-0 flex-col gap-4 lg:col-span-1">
          <ClientProfileCard client={client} />
          <MeasurementsCard
            clientId={clientId}
            hasHeight={Boolean(client.height_cm)}
          />
          <PortalAccessCard
            clientId={clientId}
            token={client.portal_token}
            issuedAt={client.portal_token_issued_at}
            phone={client.phone}
            email={client.email}
          />
          <PinnedQuoteCard clientId={clientId} />
        </div>
        <div className="flex min-w-0 flex-col gap-4 lg:col-span-2">
          <PlanHistoryCard
            title="Planes de entrenamiento"
            plans={client.training_plans}
            emptyDescription="Aquí aparecerá el historial de rutinas de este cliente."
            buildHref={(planId) =>
              `/clients/${clientId}/training-plans/${planId}`
            }
            onCreate={() => setTrainingPlanOpen(true)}
            onReuse={() => setUseRoutineOpen(true)}
            reuseLabel="Usar una rutina"
            onImport={() => setImportRoutineOpen(true)}
          />
          <PlanHistoryCard
            title="Planes de dieta"
            plans={client.diet_plans}
            emptyDescription="Aquí aparecerá el historial de dietas de este cliente."
            buildHref={(planId) => `/clients/${clientId}/diet-plans/${planId}`}
            onCreate={() => setDietPlanOpen(true)}
            onImport={() => setImportDietOpen(true)}
          />
          <TrainingCalendarCard clientId={clientId} />
          <WorkoutsCard clientId={clientId} />
          {/* In the wide column, not next to the weight: the history table is
              one column per measured zone. */}
          <BodyMeasurementsCard clientId={clientId} />
          <PhotosSummaryCard
            clientId={clientId}
            photoConsentAt={client.photo_consent_at}
          />
          <ExerciseProgressionCard clientId={clientId} />
          <QuestionnaireCard clientId={clientId} />
        </div>
      </div>

      {isTrainingPlanOpen && (
        <Modal
          title="Nuevo plan de entrenamiento"
          onClose={() => setTrainingPlanOpen(false)}
        >
          <PlanForm
            submitLabel="Crear plan"
            isSubmitting={createTrainingPlan.isPending}
            error={createTrainingPlan.error}
            onCancel={() => setTrainingPlanOpen(false)}
            onSubmit={(input) =>
              createTrainingPlan.mutate(input, {
                onSuccess: (plan) =>
                  router.push(`/clients/${clientId}/training-plans/${plan.id}`),
              })
            }
          />
        </Modal>
      )}

      {isUseRoutineOpen && (
        <UseRoutineModal
          clientId={clientId}
          onClose={() => setUseRoutineOpen(false)}
        />
      )}

      {isImportRoutineOpen && (
        <ImportRoutineModal
          clientId={clientId}
          onClose={() => setImportRoutineOpen(false)}
        />
      )}

      {isImportDietOpen && (
        <ImportDietModal
          clientId={clientId}
          onClose={() => setImportDietOpen(false)}
        />
      )}

      {isDietPlanOpen && (
        <Modal title="Nueva dieta" onClose={() => setDietPlanOpen(false)}>
          <DietPlanForm
            isSubmitting={createDietPlan.isPending}
            error={createDietPlan.error}
            onCancel={() => setDietPlanOpen(false)}
            onSubmit={(input) =>
              createDietPlan.mutate(input, {
                onSuccess: (plan) =>
                  router.push(`/clients/${clientId}/diet-plans/${plan.id}`),
              })
            }
          />
        </Modal>
      )}

      {isEditOpen && (
        <Modal title="Editar cliente" onClose={() => setEditOpen(false)}>
          <ClientForm
            client={client}
            submitLabel="Guardar cambios"
            isSubmitting={updateClient.isPending}
            error={updateClient.error}
            onCancel={() => setEditOpen(false)}
            onSubmit={(input) =>
              updateClient.mutate(input, {
                onSuccess: () => setEditOpen(false),
              })
            }
          />
        </Modal>
      )}
    </>
  );
}
