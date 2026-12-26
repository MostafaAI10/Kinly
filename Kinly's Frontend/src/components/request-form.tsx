import { useState } from "react";

import { ChipSelect, EmptyState, Field, Pick } from "@/components/kit";
import { PriceCard } from "@/components/price-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { CareFile, CareRequest } from "@/lib/types";
import { SHIFT_TYPES, SKILLS, URGENCY_LEVELS, WEEKDAYS } from "@/lib/vocab";

export function RequestForm({
  files,
  onDone,
}: {
  files: CareFile[];
  onDone: (created: CareRequest) => void;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState({
    care_file_id: files[0]?.id ?? "",
    start_date: "",
    end_date: "",
    requested_days: ["Mon", "Wed", "Sat"],
    requested_shift_type: "day",
    hours_per_shift: "8",
    required_skills: [] as string[],
    max_distance_km: "15",
    budget_egp: "",
    urgency: "standard",
    notes: "",
  });
  const [checked, setChecked] = useState(false);
  const update = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    setChecked(false);
  };
  const file = files.find((f) => f.id === form.care_file_id);
  const create = useAction(
    () =>
      post<CareRequest>("/requests", {
        ...form,
        hours_per_shift: Number(form.hours_per_shift),
        max_distance_km: Number(form.max_distance_km),
        budget_egp: Number(form.budget_egp),
        notes: form.notes || null,
      }),
    { success: t("Care request posted"), onSuccess: onDone },
  );

  if (files.length === 0) {
    return (
      <EmptyState
        title={t("Create a care file first")}
        description={t("A care request is always posted for a care file.")}
      />
    );
  }
  const fileLabels = Object.fromEntries(
    files.map((f) => [f.id, `${f.patient_pseudonym} · ${f.area}`]),
  );
  const ready =
    form.start_date !== "" &&
    form.end_date !== "" &&
    form.budget_egp !== "" &&
    form.requested_days.length > 0 &&
    form.required_skills.length > 0;

  return (
    <form
      className="grid gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        create.mutate(undefined);
      }}
    >
      <Field label={t("Care file")}>
        <Pick
          value={form.care_file_id}
          onChange={(v) => update("care_file_id", v)}
          options={files.map((f) => f.id)}
          labels={fileLabels}
        />
      </Field>
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label={t("Start date")}>
          <Input
            type="date"
            value={form.start_date}
            onChange={(e) => update("start_date", e.target.value)}
            required
          />
        </Field>
        <Field label={t("End date")}>
          <Input
            type="date"
            value={form.end_date}
            min={form.start_date}
            onChange={(e) => update("end_date", e.target.value)}
            required
          />
        </Field>
      </div>
      <ChipSelect
        legend={t("Days")}
        options={WEEKDAYS}
        value={form.requested_days}
        onChange={(v) => update("requested_days", v)}
      />
      <div className="grid gap-5 sm:grid-cols-3">
        <Field label={t("Shift")}>
          <Pick
            value={form.requested_shift_type}
            onChange={(v) => update("requested_shift_type", v)}
            options={SHIFT_TYPES}
          />
        </Field>
        <Field label={t("Hours per shift")}>
          <Input
            type="number"
            min={1}
            max={24}
            value={form.hours_per_shift}
            onChange={(e) => update("hours_per_shift", e.target.value)}
            required
          />
        </Field>
        <Field label={t("Urgency")}>
          <Pick
            value={form.urgency}
            onChange={(v) => update("urgency", v)}
            options={URGENCY_LEVELS}
          />
        </Field>
      </div>
      <ChipSelect
        legend={t("Required skills")}
        options={SKILLS}
        value={form.required_skills}
        onChange={(v) => update("required_skills", v)}
      />
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label={t("Budget per shift (EGP)")}>
          <Input
            type="number"
            min={1}
            value={form.budget_egp}
            onChange={(e) => update("budget_egp", e.target.value)}
            required
          />
        </Field>
        <Field label={t("Maximum distance (km)")}>
          <Input
            type="number"
            min={1}
            max={100}
            value={form.max_distance_km}
            onChange={(e) => update("max_distance_km", e.target.value)}
            required
          />
        </Field>
      </div>
      <Field label={t("Notes for caregivers")}>
        <Textarea value={form.notes} onChange={(e) => update("notes", e.target.value)} rows={2} />
      </Field>
      {checked && file ? (
        <div className="border bg-muted p-4">
          <p className="eyebrow mb-3 text-coral-text">{t("Fair-rate guidance")}</p>
          <PriceCard
            input={{
              area: file.area,
              hours_per_shift: Number(form.hours_per_shift),
              shift_type: form.requested_shift_type,
              care_complexity: file.care_complexity,
              medication_count: file.medications?.length ?? 0,
              urgency: form.urgency,
              offer_rate_egp: Number(form.budget_egp),
            }}
          />
        </div>
      ) : null}
      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          variant="outline"
          disabled={form.budget_egp === ""}
          onClick={() => setChecked(true)}
        >
          {t("Check fair rate")}
        </Button>
        <Button type="submit" variant="cta" disabled={create.isPending || !ready}>
          {create.isPending ? t("Posting…") : t("Post request")}
        </Button>
      </div>
    </form>
  );
}
