import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ClipboardPen, FileText, Pencil, Pill, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import {
  Disclaimer,
  EmptyState,
  Field,
  FormDialog,
  Panel,
  Pick,
  QueryState,
  StatusBadge,
  Tags,
} from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, del, post, put } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type {
  AccessGrant,
  CareHistory,
  Caregiver,
  Medication,
  Paginated,
  TimelineItem,
} from "@/lib/types";
import { MEDICATION_STATUSES } from "@/lib/vocab";

function MedicationForm({
  fileId,
  medication,
  onDone,
}: {
  fileId: string;
  medication?: Medication;
  onDone: () => void;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState({
    name: medication?.name ?? "",
    dose: medication?.dose ?? "",
    schedule: medication?.schedule ?? "",
    status: medication?.status ?? "active",
    notes: medication?.notes ?? "",
  });
  const save = useAction(
    () => {
      const body = { ...form, notes: form.notes || null };
      return medication
        ? put<Medication>(`/care-files/${fileId}/medications/${medication.id}`, body)
        : post<Medication>(`/care-files/${fileId}/medications`, body);
    },
    { success: t("Medication saved"), onSuccess: onDone },
  );
  const text = (key: "name" | "dose" | "schedule" | "notes", name: string, required = true) => (
    <Field label={name}>
      <Input
        value={form[key]}
        onChange={(e) => setForm((p) => ({ ...p, [key]: e.target.value }))}
        required={required}
      />
    </Field>
  );
  return (
    <form
      className="grid gap-4 sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(undefined);
      }}
    >
      {text("name", t("Medication name"))}
      {text("dose", t("Dose"))}
      {text("schedule", t("Schedule"))}
      <Field label={t("Status")}>
        <Pick
          value={form.status}
          onChange={(v) => setForm((p) => ({ ...p, status: v }))}
          options={MEDICATION_STATUSES}
        />
      </Field>
      <div className="sm:col-span-2">{text("notes", t("Notes"), false)}</div>
      <Button type="submit" variant="cta" disabled={save.isPending} className="justify-self-start">
        {t("Save")}
      </Button>
    </form>
  );
}

export function Medications({ fileId, canEdit }: { fileId: string; canEdit: boolean }) {
  const { t } = useI18n();
  const meds = useQuery({
    queryKey: ["care-files", fileId, "medications"],
    queryFn: () => api<Medication[]>(`/care-files/${fileId}/medications`),
  });
  const remove = useAction((id: string) => del(`/care-files/${fileId}/medications/${id}`), {
    success: t("Medication removed"),
  });
  return (
    <Panel
      title={t("Medication schedule")}
      description={t("Entered by the family. Kinly records the schedule; it does not prescribe.")}
      actions={
        canEdit ? (
          <FormDialog
            title={t("Add medication")}
            trigger={
              <Button variant="outline" size="sm">
                <Plus /> {t("Add medication")}
              </Button>
            }
          >
            {(close) => <MedicationForm fileId={fileId} onDone={close} />}
          </FormDialog>
        ) : null
      }
    >
      <QueryState query={meds}>
        {(data) =>
          data.length === 0 ? (
            <EmptyState title={t("No medications recorded")} />
          ) : (
            <ul className="divide-y">
              {data.map((med) => (
                <li key={med.id} className="flex flex-wrap items-center gap-3 py-3">
                  <Pill className="size-4 shrink-0 text-teal" />
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      {med.name}{" "}
                      <span className="font-normal text-muted-foreground">· {med.dose}</span>
                    </p>
                    <p className="text-sm text-muted-foreground">
                      {med.schedule}
                      {med.notes ? ` — ${med.notes}` : ""}
                    </p>
                  </div>
                  <StatusBadge value={med.status} />
                  {canEdit ? (
                    <>
                      <FormDialog
                        title={t("Edit medication")}
                        trigger={
                          <Button variant="ghost" size="icon-sm" aria-label={t("Edit medication")}>
                            <Pencil />
                          </Button>
                        }
                      >
                        {(close) => (
                          <MedicationForm fileId={fileId} medication={med} onDone={close} />
                        )}
                      </FormDialog>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={t("Remove medication")}
                        disabled={remove.isPending}
                        onClick={() => remove.mutate(med.id)}
                      >
                        <Trash2 />
                      </Button>
                    </>
                  ) : null}
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </Panel>
  );
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
}

function TimelineEntry({ item }: { item: TimelineItem }) {
  const { t, label, dateTime } = useI18n();
  const d = item.details;
  const Icon =
    item.item_type === "visit_note"
      ? ClipboardPen
      : item.item_type === "medication"
        ? Pill
        : FileText;
  const vitals =
    d["vitals"] !== null && typeof d["vitals"] === "object" ? Object.entries(d["vitals"]) : [];
  const flags = strings(d["red_flags"]);
  return (
    <li className="relative border-s-2 border-border ps-6 pb-6 last:pb-0">
      <span className="absolute -start-[0.95rem] top-0 grid size-7 place-items-center border bg-background text-teal">
        <Icon className="size-3.5" />
      </span>
      <div className="flex flex-wrap items-center gap-2">
        <span className="eyebrow text-[0.68rem] text-muted-foreground">
          {dateTime(item.occurred_at)}
        </span>
        <StatusBadge value={item.item_type} />
        {typeof d["status_tag"] === "string" ? <StatusBadge value={d["status_tag"]} /> : null}
        {item.external_ref ? (
          <span className="font-mono text-xs text-muted-foreground">{item.external_ref}</span>
        ) : null}
      </div>
      <p className="mt-2 leading-relaxed" dir="auto">
        {item.summary}
      </p>
      {item.item_type === "visit_note" ? (
        <div className="mt-2 grid gap-2 text-sm">
          {typeof d["event_type"] === "string" ? (
            <p className="text-muted-foreground">{label(d["event_type"])}</p>
          ) : null}
          <Tags items={strings(d["tasks_completed"])} />
          {vitals.length > 0 ? (
            <p className="font-mono text-xs text-muted-foreground">
              {vitals
                .filter(([, v]) => v !== null)
                .map(([k, v]) => `${label(k)}: ${String(v)}`)
                .join(" · ")}
            </p>
          ) : null}
          {flags.length > 0 ? (
            <p className="border-s-2 border-coral bg-coral-soft px-3 py-2">
              {t("Flagged for follow-up")}: {flags.map((f) => label(f)).join(", ")}
            </p>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}

export function CareHistoryPanel({ fileId }: { fileId: string }) {
  const { t } = useI18n();
  const history = useQuery({
    queryKey: ["care-files", fileId, "history"],
    queryFn: () => api<CareHistory>(`/care-files/${fileId}/history`, { query: { limit: 200 } }),
  });
  return (
    <Panel
      title={t("Care history")}
      description={t("Every visit, medication change and handoff in time order, newest first.")}
    >
      <QueryState query={history}>
        {(data) =>
          data.timeline.length === 0 ? (
            <EmptyState
              title={t("No history yet")}
              description={t("Visit notes appear here once a caregiver logs a visit.")}
            />
          ) : (
            <>
              <p className="mb-5 text-sm text-muted-foreground">
                {t("{n} visits logged", { n: data.total_visits })}
              </p>
              <ol className="ms-3.5">
                {data.timeline.map((item) => (
                  <TimelineEntry key={`${item.item_type}-${item.item_id}`} item={item} />
                ))}
              </ol>
            </>
          )
        }
      </QueryState>
    </Panel>
  );
}

export function AccessPanel({ fileId }: { fileId: string }) {
  const { t, dateTime } = useI18n();
  const grants = useQuery({
    queryKey: ["care-files", fileId, "access"],
    queryFn: () => api<AccessGrant[]>(`/care-files/${fileId}/access`),
  });
  const caregivers = useQuery({
    queryKey: ["caregivers", "all"],
    queryFn: () => api<Paginated<Caregiver>>("/caregivers", { query: { limit: 100 } }),
  });
  const names = new Map(caregivers.data?.items.map((c) => [c.id, c.full_name ?? ""]));
  const revoke = useAction(
    (grantId: string) =>
      post(`/care-files/${fileId}/access/${grantId}/revoke`, { reason: "Revoked by family" }),
    { success: t("Access revoked") },
  );
  return (
    <Panel
      title={t("Who can see this care file")}
      description={t(
        "Caregivers see the file only while their access is active. You can revoke it at any time.",
      )}
      actions={
        <FormDialog
          title={t("Give a caregiver access")}
          description={t(
            "Only verified caregivers can be given access, and always for a limited time.",
          )}
          trigger={
            <Button variant="outline" size="sm">
              <Plus /> {t("Give access")}
            </Button>
          }
        >
          {(close) => (
            <GrantForm fileId={fileId} caregivers={caregivers.data?.items ?? []} onDone={close} />
          )}
        </FormDialog>
      }
    >
      <QueryState query={grants}>
        {(data) =>
          data.length === 0 ? (
            <EmptyState
              title={t("No caregiver has access")}
              description={t("Access is given automatically when you accept an offer.")}
            />
          ) : (
            <ul className="divide-y">
              {data.map((grant) => (
                <li key={grant.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <Link
                      to="/app/caregivers/$id"
                      params={{ id: grant.caregiver_id }}
                      className="font-medium hover:underline"
                    >
                      {names.get(grant.caregiver_id) || t("Caregiver")}
                    </Link>
                    <p className="text-sm text-muted-foreground">
                      {dateTime(grant.starts_at)} → {dateTime(grant.expires_at)}
                    </p>
                  </div>
                  <StatusBadge
                    value={
                      grant.is_currently_active
                        ? "active"
                        : grant.revoked_at
                          ? "revoked"
                          : "expired"
                    }
                  />
                  {grant.is_currently_active ? (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={revoke.isPending}
                      onClick={() => revoke.mutate(grant.id)}
                    >
                      {t("Revoke")}
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </Panel>
  );
}

function GrantForm({
  fileId,
  caregivers,
  onDone,
}: {
  fileId: string;
  caregivers: Caregiver[];
  onDone: () => void;
}) {
  const { t } = useI18n();
  const [caregiverId, setCaregiverId] = useState("");
  const [until, setUntil] = useState("");
  const grant = useAction(
    () =>
      post<AccessGrant>(`/care-files/${fileId}/access`, {
        caregiver_id: caregiverId,
        expires_at: new Date(`${until}T23:59:59`).toISOString(),
      }),
    { success: t("Access given"), onSuccess: onDone },
  );
  const labels = Object.fromEntries(
    caregivers.map((c) => [c.id, `${c.full_name ?? ""} · ${c.area}`]),
  );
  return (
    <form
      className="grid gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        grant.mutate(undefined);
      }}
    >
      <Field label={t("Caregiver")}>
        <Pick
          value={caregiverId}
          onChange={setCaregiverId}
          options={caregivers.map((c) => c.id)}
          labels={labels}
          placeholder={t("Choose a verified caregiver")}
        />
      </Field>
      <Field label={t("Access ends on")}>
        <Input type="date" value={until} onChange={(e) => setUntil(e.target.value)} required />
      </Field>
      <Disclaimer>
        {t(
          "The caregiver will be able to read the care file, medications and visit history until this date.",
        )}
      </Disclaimer>
      <Button
        type="submit"
        variant="cta"
        disabled={grant.isPending || !caregiverId || !until}
        className="justify-self-start"
      >
        {t("Give access")}
      </Button>
    </form>
  );
}
