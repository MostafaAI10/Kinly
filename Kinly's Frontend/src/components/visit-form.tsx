import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ChipSelect, Disclaimer, Field, Pick } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { Booking, Medication, VisitNote } from "@/lib/types";
import { SKILLS, VISIT_EVENT_TYPES, VISIT_STATUS_TAGS } from "@/lib/vocab";

const VITALS = [
  ["systolic_bp", "Systolic pressure"],
  ["diastolic_bp", "Diastolic pressure"],
  ["heart_rate_bpm", "Heart rate"],
  ["temperature_c", "Temperature (°C)"],
  ["spo2_pct", "Oxygen saturation (%)"],
  ["blood_glucose_mgdl", "Blood glucose (mg/dL)"],
] as const;

/** A caregiver's visit note: tasks, observations, medication given and vitals. It joins the care history. */
export function VisitForm({ booking, onDone }: { booking: Booking; onDone: () => void }) {
  const { t, lang } = useI18n();
  const meds = useQuery({
    queryKey: ["care-files", booking.care_file_id, "medications"],
    queryFn: () => api<Medication[]>(`/care-files/${booking.care_file_id}/medications`),
  });
  const [eventType, setEventType] = useState("routine_visit");
  const [statusTag, setStatusTag] = useState("unchanged");
  const [text, setText] = useState("");
  const [tasks, setTasks] = useState<string[]>([]);
  const [given, setGiven] = useState<string[]>([]);
  const [vitals, setVitals] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<VisitNote | null>(null);

  const log = useAction(
    () => {
      const recorded = Object.entries(vitals).filter(([, v]) => v !== "");
      return post<VisitNote>(`/bookings/${booking.id}/visits`, {
        event_type: eventType,
        status_tag: statusTag,
        language: lang,
        free_text: text,
        tasks_completed: tasks,
        medications_given: (meds.data ?? [])
          .filter((m) => given.includes(m.id))
          .map((m) => ({ medication_id: m.id, name: m.name, dose: m.dose, given: true })),
        vitals:
          recorded.length > 0 ? Object.fromEntries(recorded.map(([k, v]) => [k, Number(v)])) : null,
      });
    },
    { success: t("Visit logged"), onSuccess: setSaved },
  );

  if (saved) {
    return (
      <div className="grid gap-4">
        <p className="font-medium">{t("The visit was added to the care history.")}</p>
        {saved.red_flags.length > 0 ? (
          <Disclaimer>
            {t("Flagged for follow-up")}: {saved.red_flags.join(", ")}.{" "}
            {saved.red_flag_disclaimer ??
              t("This is an awareness note, not a diagnosis. Follow your usual escalation steps.")}
          </Disclaimer>
        ) : null}
        <Button variant="outline" onClick={onDone} className="justify-self-start">
          {t("Close")}
        </Button>
      </div>
    );
  }

  return (
    <form
      className="grid gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        log.mutate(undefined);
      }}
    >
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label={t("Type of visit")}>
          <Pick value={eventType} onChange={setEventType} options={VISIT_EVENT_TYPES} />
        </Field>
        <Field label={t("Compared with last visit")}>
          <Pick value={statusTag} onChange={setStatusTag} options={VISIT_STATUS_TAGS} />
        </Field>
      </div>
      <Field
        label={t("Observations and notes")}
        hint={t(
          "Write what you did and saw, in Arabic or English. Do not guess; leave out what was not checked.",
        )}
      >
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={4}
          required
          minLength={5}
          dir="auto"
        />
      </Field>
      <ChipSelect legend={t("Tasks done")} options={SKILLS} value={tasks} onChange={setTasks} />
      {meds.data && meds.data.length > 0 ? (
        <fieldset className="grid gap-2 text-sm">
          <legend className="mb-1.5 font-medium">{t("Medication given")}</legend>
          {meds.data
            .filter((m) => m.status !== "discontinued")
            .map((med) => (
              <label key={med.id} className="flex items-center gap-2.5">
                <Checkbox
                  checked={given.includes(med.id)}
                  onCheckedChange={(v) =>
                    setGiven((prev) =>
                      v === true ? [...prev, med.id] : prev.filter((x) => x !== med.id),
                    )
                  }
                />
                {med.name} · {med.dose} · {med.schedule}
              </label>
            ))}
        </fieldset>
      ) : null}
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium">{t("Vitals, if recorded")}</legend>
        <div className="grid gap-4 sm:grid-cols-3">
          {VITALS.map(([key, name]) => (
            <Field key={key} label={t(name)}>
              <Input
                type="number"
                step="any"
                value={vitals[key] ?? ""}
                onChange={(e) => setVitals((prev) => ({ ...prev, [key]: e.target.value }))}
              />
            </Field>
          ))}
        </div>
      </fieldset>
      <Button type="submit" variant="cta" disabled={log.isPending} className="justify-self-start">
        {log.isPending ? t("Saving…") : t("Log visit")}
      </Button>
    </form>
  );
}
