import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Upload } from "lucide-react";
import { useState } from "react";

import {
  ChipSelect,
  Disclaimer,
  Field,
  PageHeader,
  Panel,
  Pick,
  QueryState,
  StatusBadge,
} from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, put } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { Caregiver, VerificationDocument } from "@/lib/types";
import {
  AREA_NAMES,
  AREAS,
  CERTIFICATIONS,
  LANGUAGES,
  SHIFT_TYPES,
  SKILLS,
  WEEKDAYS,
} from "@/lib/vocab";

export const Route = createFileRoute("/app/profile")({ component: ProfilePage });

function ProfilePage() {
  const { t } = useI18n();
  const me = useQuery({
    queryKey: ["caregivers", "me"],
    queryFn: () => api<Caregiver>("/caregivers/me"),
  });
  return (
    <>
      <PageHeader
        eyebrow={t("Caregiver")}
        title={t("My profile")}
        description={t(
          "What families see when they compare caregivers, and your verification documents.",
        )}
      >
        {me.data ? <StatusBadge value={me.data.verification_status} /> : null}
      </PageHeader>
      <QueryState query={me}>
        {(profile) => (
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <ProfileForm profile={profile} />
            <Verification profile={profile} />
          </div>
        )}
      </QueryState>
    </>
  );
}

function ProfileForm({ profile }: { profile: Caregiver }) {
  const { t } = useI18n();
  const [form, setForm] = useState({
    area: profile.area,
    experience_years: String(profile.experience_years),
    hourly_fee_egp: String(Number(profile.hourly_fee_egp)),
    specialties: profile.specialties,
    certifications: profile.certifications,
    available_days: profile.available_days,
    available_shift_types: profile.available_shift_types,
    languages: profile.languages,
    bio: profile.bio ?? "",
    past_cases_summary: profile.past_cases_summary ?? "",
  });
  const update = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));
  const save = useAction(
    () =>
      put<Caregiver>("/caregivers/me", {
        ...form,
        governorate: AREAS.find((a) => a.area === form.area)?.governorate ?? null,
        experience_years: Number(form.experience_years),
        hourly_fee_egp: Number(form.hourly_fee_egp),
        bio: form.bio || null,
        past_cases_summary: form.past_cases_summary || null,
      }),
    { success: t("Profile saved") },
  );
  return (
    <Panel title={t("Professional profile")}>
      <form
        className="grid gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(undefined);
        }}
      >
        <div className="grid gap-5 sm:grid-cols-3">
          <Field label={t("Area")}>
            <Pick
              value={form.area}
              onChange={(v) => update("area", v)}
              options={AREA_NAMES.includes(form.area) ? AREA_NAMES : [form.area, ...AREA_NAMES]}
            />
          </Field>
          <Field label={t("Years of experience")}>
            <Input
              type="number"
              min={0}
              max={60}
              value={form.experience_years}
              onChange={(e) => update("experience_years", e.target.value)}
              required
            />
          </Field>
          <Field label={t("Fee per hour (EGP)")}>
            <Input
              type="number"
              min={0}
              value={form.hourly_fee_egp}
              onChange={(e) => update("hourly_fee_egp", e.target.value)}
              required
            />
          </Field>
        </div>
        <ChipSelect
          legend={t("Skills")}
          options={SKILLS}
          value={form.specialties}
          onChange={(v) => update("specialties", v)}
        />
        <ChipSelect
          legend={t("Certifications")}
          options={CERTIFICATIONS}
          value={form.certifications}
          onChange={(v) => update("certifications", v)}
        />
        <ChipSelect
          legend={t("Available days")}
          options={WEEKDAYS}
          value={form.available_days}
          onChange={(v) => update("available_days", v)}
        />
        <ChipSelect
          legend={t("Shifts")}
          options={SHIFT_TYPES}
          value={form.available_shift_types}
          onChange={(v) => update("available_shift_types", v)}
        />
        <ChipSelect
          legend={t("Languages")}
          options={LANGUAGES}
          value={form.languages}
          onChange={(v) => update("languages", v)}
        />
        <Field label={t("Short bio")}>
          <Textarea
            value={form.bio}
            onChange={(e) => update("bio", e.target.value)}
            rows={3}
            dir="auto"
          />
        </Field>
        <Field
          label={t("Past cases")}
          hint={t("Describe the kind of cases you handled, without naming patients.")}
        >
          <Textarea
            value={form.past_cases_summary}
            onChange={(e) => update("past_cases_summary", e.target.value)}
            rows={3}
            dir="auto"
          />
        </Field>
        <Button
          type="submit"
          variant="cta"
          disabled={save.isPending}
          className="justify-self-start"
        >
          {save.isPending ? t("Saving…") : t("Save profile")}
        </Button>
      </form>
    </Panel>
  );
}

function Verification({ profile }: { profile: Caregiver }) {
  const { t, dateTime } = useI18n();
  const documents = useQuery({
    queryKey: ["caregivers", "me", "documents"],
    queryFn: () => api<VerificationDocument[]>("/caregivers/me/documents"),
  });
  const upload = useAction(
    ({ type, file }: { type: string; file: File }) => {
      const form = new FormData();
      form.set("document_type", type);
      form.set("file", file);
      return api<VerificationDocument>("/caregivers/me/documents", { method: "POST", form });
    },
    { success: t("Document uploaded. An administrator will review it.") },
  );
  const kinds: [string, string][] = [
    ["syndicate_id", t("Egyptian Nursing Syndicate ID")],
    ["national_id", t("National ID")],
  ];
  return (
    <Panel
      title={t("Verification")}
      description={t(
        "An administrator checks both documents against your profile. Families never see them.",
      )}
    >
      <div className="grid gap-5">
        {profile.verification_rejection_reason ? (
          <p className="border-s-2 border-coral bg-coral-soft px-3 py-2 text-sm">
            {profile.verification_rejection_reason}
          </p>
        ) : null}
        <Disclaimer>
          {t("This is a demo. Upload sample images only, never a real identity document.")}
        </Disclaimer>
        {kinds.map(([type, name]) => (
          <label key={type} className="grid gap-1.5 text-sm">
            <span className="flex items-center gap-2 font-medium">
              <Upload className="size-4 text-teal" /> {name}
            </span>
            <Input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              disabled={upload.isPending}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) upload.mutate({ type, file });
                event.target.value = "";
              }}
            />
          </label>
        ))}
        <QueryState query={documents}>
          {(data) =>
            data.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("No documents uploaded yet")}</p>
            ) : (
              <ul className="divide-y border-t">
                {data.map((doc) => (
                  <li
                    key={doc.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm"
                  >
                    <span className="min-w-0">
                      <span className="block font-medium">
                        {kinds.find(([k]) => k === doc.document_type)?.[1] ?? doc.document_type}
                      </span>
                      <span className="block font-mono text-xs text-muted-foreground">
                        {dateTime(doc.created_at)}
                      </span>
                      {doc.review_reason ? (
                        <span className="block text-muted-foreground">{doc.review_reason}</span>
                      ) : null}
                    </span>
                    <StatusBadge value={doc.status} />
                  </li>
                ))}
              </ul>
            )
          }
        </QueryState>
      </div>
    </Panel>
  );
}
