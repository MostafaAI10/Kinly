import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { ArrowLeft, Pencil } from "lucide-react";

import { CareFileForm } from "@/components/care-file-form";
import { AccessPanel, CareHistoryPanel, Medications } from "@/components/care-file-sections";
import { HandoffPanel } from "@/components/handoff-panel";
import {
  Facts,
  FormDialog,
  PageHeader,
  Panel,
  QueryState,
  StatusBadge,
  Tags,
} from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, del } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { CareFile } from "@/lib/types";

export const Route = createFileRoute("/app/care-files/$id")({ component: CareFilePage });

function CareFilePage() {
  const { id } = Route.useParams();
  const { t, label, date } = useI18n();
  const { user } = useAuth();
  const navigate = useNavigate();
  const isFamily = user?.role === "family";
  const file = useQuery({
    queryKey: ["care-files", id],
    queryFn: () => api<CareFile>(`/care-files/${id}`),
  });
  const archive = useAction(() => del(`/care-files/${id}`), {
    success: t("Care file archived"),
    onSuccess: () => void navigate({ to: "/app/care-files" }),
  });
  return (
    <>
      <Link
        to="/app/care-files"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4 rtl:rotate-180" /> {t("Care files")}
      </Link>
      <QueryState query={file}>
        {(data) => (
          <>
            <PageHeader
              eyebrow={t("Care file")}
              title={data.patient_pseudonym}
              description={`${data.patient_age_band} · ${label(data.area)}, ${label(data.governorate)}`}
            >
              {isFamily ? (
                <>
                  <FormDialog
                    title={t("Edit care file")}
                    trigger={
                      <Button variant="outline">
                        <Pencil /> {t("Edit")}
                      </Button>
                    }
                  >
                    {(close) => <CareFileForm file={data} onDone={close} />}
                  </FormDialog>
                  <Button asChild variant="cta">
                    <Link to="/app/requests">{t("Post a care request")}</Link>
                  </Button>
                </>
              ) : null}
            </PageHeader>
            <Tabs defaultValue="profile">
              <TabsList className="mb-4 h-auto flex-wrap justify-start">
                <TabsTrigger value="profile">{t("Profile")}</TabsTrigger>
                <TabsTrigger value="history">{t("Care history")}</TabsTrigger>
                <TabsTrigger value="handoff">{t("Handoff summary")}</TabsTrigger>
                {isFamily ? <TabsTrigger value="access">{t("Access")}</TabsTrigger> : null}
              </TabsList>
              <TabsContent value="profile" className="grid gap-6">
                <Panel title={t("Patient profile")}>
                  <Facts
                    items={[
                      [t("Mobility"), label(data.mobility_level)],
                      [t("Care complexity"), <StatusBadge key="c" value={data.care_complexity} />],
                      [t("Preferred language"), label(data.preferred_language)],
                      [t("Conditions and care needs"), <Tags key="t" items={data.conditions} />],
                      [t("Allergies"), data.allergies],
                      [t("Dietary notes"), data.dietary_notes],
                      [t("Routines"), data.routine_notes],
                      [t("Comfort notes"), data.comfort_notes],
                      [t("Special instructions"), data.special_instructions],
                      [
                        t("Consent recorded"),
                        `${date(data.consent_recorded_at)} · ${data.consent_version}`,
                      ],
                    ]}
                  />
                </Panel>
                <Medications fileId={id} canEdit={isFamily} />
                {isFamily ? (
                  <div className="flex flex-wrap items-center justify-between gap-3 border border-dashed p-4 text-sm">
                    <p className="text-muted-foreground">
                      {t(
                        "Archiving a care file removes it from your list and revokes every caregiver's access.",
                      )}
                    </p>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={archive.isPending}
                      onClick={() => archive.mutate(undefined)}
                    >
                      {t("Archive care file")}
                    </Button>
                  </div>
                ) : null}
              </TabsContent>
              <TabsContent value="history">
                <CareHistoryPanel fileId={id} />
              </TabsContent>
              <TabsContent value="handoff">
                <HandoffPanel fileId={id} />
              </TabsContent>
              {isFamily ? (
                <TabsContent value="access">
                  <AccessPanel fileId={id} />
                </TabsContent>
              ) : null}
            </Tabs>
          </>
        )}
      </QueryState>
    </>
  );
}
