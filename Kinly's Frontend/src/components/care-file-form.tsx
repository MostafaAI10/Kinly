import { useState } from "react";

import { ChipSelect, Field, Pick } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { post, put } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { CareFile } from "@/lib/types";
import {
  AGE_BANDS,
  AREA_NAMES,
  AREAS,
  COMPLEXITY_LEVELS,
  CONDITIONS,
  LANGUAGES,
  MOBILITY_LEVELS,
} from "@/lib/vocab";

/** Create or edit a care file. A new file needs the family's consent to share the patient's information. */
export function CareFileForm({
  file,
  onDone,
}: {
  file?: CareFile;
  onDone: (saved: CareFile) => void;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState({
    patient_pseudonym: file?.patient_pseudonym ?? "",
    patient_age_band: file?.patient_age_band ?? "70-79",
    conditions: file?.conditions ?? [],
    mobility_level: file?.mobility_level ?? "needs_some_support",
    care_complexity: file?.care_complexity ?? "medium",
    preferred_language: file?.preferred_language ?? "Arabic",
    area: file?.area ?? "Nasr City",
    allergies: file?.allergies ?? "",
    dietary_notes: file?.dietary_notes ?? "",
    routine_notes: file?.routine_notes ?? "",
    comfort_notes: file?.comfort_notes ?? "",
    special_instructions: file?.special_instructions ?? "",
  });
  const [consent, setConsent] = useState(false);
  const update = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const save = useAction(
    () => {
      const body = {
        ...form,
        governorate: AREAS.find((a) => a.area === form.area)?.governorate ?? null,
        allergies: form.allergies || null,
        dietary_notes: form.dietary_notes || null,
        routine_notes: form.routine_notes || null,
        comfort_notes: form.comfort_notes || null,
        special_instructions: form.special_instructions || null,
      };
      return file
        ? put<CareFile>(`/care-files/${file.id}`, body)
        : post<CareFile>("/care-files", { ...body, consent_flag: consent });
    },
    { success: t("Care file saved"), onSuccess: onDone },
  );

  const notes: [
    "allergies" | "dietary_notes" | "routine_notes" | "comfort_notes" | "special_instructions",
    string,
  ][] = [
    ["allergies", t("Allergies")],
    ["dietary_notes", t("Dietary notes")],
    ["routine_notes", t("Routines")],
    ["comfort_notes", t("Comfort notes")],
    ["special_instructions", t("Special instructions")],
  ];

  return (
    <form
      className="grid gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(undefined);
      }}
    >
      <div className="grid gap-5 sm:grid-cols-2">
        <Field
          label={t("Patient reference")}
          hint={t(
            "A nickname or code. Avoid the full legal name; this is a demo with synthetic data.",
          )}
        >
          <Input
            value={form.patient_pseudonym}
            onChange={(e) => update("patient_pseudonym", e.target.value)}
            required
            minLength={2}
          />
        </Field>
        <Field label={t("Age band")}>
          <Pick
            value={form.patient_age_band}
            onChange={(v) => update("patient_age_band", v)}
            options={AGE_BANDS}
          />
        </Field>
        <Field label={t("Mobility")}>
          <Pick
            value={form.mobility_level}
            onChange={(v) => update("mobility_level", v)}
            options={MOBILITY_LEVELS}
          />
        </Field>
        <Field label={t("Care complexity")}>
          <Pick
            value={form.care_complexity}
            onChange={(v) => update("care_complexity", v)}
            options={COMPLEXITY_LEVELS}
          />
        </Field>
        <Field label={t("Area")}>
          <Pick value={form.area} onChange={(v) => update("area", v)} options={AREA_NAMES} />
        </Field>
        <Field label={t("Preferred language")}>
          <Pick
            value={form.preferred_language}
            onChange={(v) => update("preferred_language", v)}
            options={LANGUAGES}
          />
        </Field>
      </div>
      <ChipSelect
        legend={t("Conditions and care needs")}
        options={CONDITIONS}
        value={form.conditions}
        onChange={(v) => update("conditions", v)}
      />
      <div className="grid gap-5 sm:grid-cols-2">
        {notes.map(([key, name]) => (
          <Field key={key} label={name}>
            <Textarea value={form[key]} onChange={(e) => update(key, e.target.value)} rows={2} />
          </Field>
        ))}
      </div>
      {file ? null : (
        <label className="flex items-start gap-3 border bg-sand p-4 text-sm">
          <Checkbox
            checked={consent}
            onCheckedChange={(v) => setConsent(v === true)}
            className="mt-0.5"
          />
          <span>
            {t(
              "I confirm that I am authorised to share this person's care information with caregivers I approve on Kinly.",
            )}
          </span>
        </label>
      )}
      <Button
        type="submit"
        variant="cta"
        disabled={save.isPending || (!file && !consent)}
        className="justify-self-start"
      >
        {save.isPending ? t("Saving…") : t("Save care file")}
      </Button>
    </form>
  );
}
