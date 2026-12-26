import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { BadgeCheck, Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Disclaimer, Facts, Field, PageHeader, Panel, Pick, QueryState } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, errorMessage, patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { User } from "@/lib/types";

export const Route = createFileRoute("/app/account")({ component: AccountPage });

type PrivacyNotice = {
  jurisdiction_reference?: string;
  mvp_data_disclosure?: string;
  llm_data_protection?: { medical_disclaimer_en?: string; medical_disclaimer_ar?: string };
};

function AccountPage() {
  const { t, lang, setLang } = useI18n();
  const { user, updateUser } = useAuth();
  const [name, setName] = useState(user?.full_name ?? "");
  const [channel, setChannel] = useState("email");
  const [code, setCode] = useState("");
  const [exporting, setExporting] = useState(false);
  const notice = useQuery({
    queryKey: ["privacy", "notice"],
    queryFn: () => api<PrivacyNotice>("/privacy/notice"),
  });
  const save = useAction(() => patch<User>("/auth/me", { full_name: name, language: lang }), {
    success: t("Account saved"),
    onSuccess: updateUser,
  });
  const verify = useAction(() => post<User>("/auth/verify-contact", { channel, code }), {
    success: t("Contact verified"),
    onSuccess: (next) => {
      updateUser(next);
      setCode("");
    },
  });
  if (!user) return null;
  const verified = (ok: boolean) =>
    ok ? (
      <span className="inline-flex items-center gap-1 text-teal-deep">
        <BadgeCheck className="size-4" /> {t("Verified")}
      </span>
    ) : (
      t("Not verified")
    );
  return (
    <>
      <PageHeader
        eyebrow={t("Account")}
        title={user.full_name}
        description={t("Your details, language and privacy.")}
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title={t("Your details")}>
          <form
            className="grid gap-4"
            onSubmit={(event) => {
              event.preventDefault();
              save.mutate(undefined);
            }}
          >
            <Field label={t("Full name")}>
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                minLength={2}
              />
            </Field>
            <Field label={t("Language")}>
              <Pick
                value={lang}
                onChange={(v) => setLang(v === "ar" ? "ar" : "en")}
                options={["en", "ar"]}
                labels={{ en: "English", ar: "العربية" }}
              />
            </Field>
            <Button
              type="submit"
              variant="cta"
              disabled={save.isPending}
              className="justify-self-start"
            >
              {t("Save")}
            </Button>
          </form>
        </Panel>
        <Panel title={t("Contact verification")}>
          <Facts
            items={[
              [
                t("Email"),
                <span key="e" dir="ltr">
                  {user.email}
                </span>,
              ],
              [t("Email status"), verified(user.email_verified)],
              [
                t("Phone"),
                <span key="p" dir="ltr">
                  {user.phone}
                </span>,
              ],
              [t("Phone status"), verified(user.phone_verified)],
            ]}
          />
          {user.email_verified && user.phone_verified ? null : (
            <form
              className="mt-6 grid gap-4 border-t pt-5 sm:grid-cols-[10rem_minmax(0,1fr)_auto] sm:items-end"
              onSubmit={(event) => {
                event.preventDefault();
                verify.mutate(undefined);
              }}
            >
              <Field label={t("Verify")}>
                <Pick
                  value={channel}
                  onChange={setChannel}
                  options={["email", "phone"]}
                  labels={{ email: t("Email"), phone: t("Phone") }}
                />
              </Field>
              <Field label={t("6-digit code")}>
                <Input
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  required
                  dir="ltr"
                />
              </Field>
              <Button type="submit" variant="ink" disabled={verify.isPending}>
                {t("Verify")}
              </Button>
            </form>
          )}
        </Panel>
        <Panel title={t("Privacy and responsible AI")} className="lg:col-span-2">
          <QueryState query={notice}>
            {(data) => {
              const ai = data.llm_data_protection;
              const disclaimer =
                lang === "ar" ? ai?.medical_disclaimer_ar : ai?.medical_disclaimer_en;
              return (
                <div className="grid gap-4 text-sm">
                  {disclaimer ? <Disclaimer>{disclaimer}</Disclaimer> : null}
                  {data.mvp_data_disclosure ? <p dir="auto">{data.mvp_data_disclosure}</p> : null}
                  {data.jurisdiction_reference ? (
                    <p className="text-muted-foreground">{data.jurisdiction_reference}</p>
                  ) : null}
                </div>
              );
            }}
          </QueryState>
          <Button
            variant="outline"
            className="mt-5"
            disabled={exporting}
            onClick={async () => {
              setExporting(true);
              try {
                const data = await api<unknown>("/privacy/my-data");
                const url = URL.createObjectURL(
                  new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
                );
                const link = document.createElement("a");
                link.href = url;
                link.download = "kinly-my-data.json";
                link.click();
                URL.revokeObjectURL(url);
              } catch (error) {
                toast.error(errorMessage(error, lang));
              } finally {
                setExporting(false);
              }
            }}
          >
            <Download /> {t("Download my data")}
          </Button>
        </Panel>
      </div>
    </>
  );
}
