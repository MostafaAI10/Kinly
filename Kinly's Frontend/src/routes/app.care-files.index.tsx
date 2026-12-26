import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { Plus } from "lucide-react";

import { CareFileForm } from "@/components/care-file-form";
import {
  EmptyState,
  FormDialog,
  PageHeader,
  QueryState,
  StatusBadge,
  Tags,
} from "@/components/kit";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type { CareFile } from "@/lib/types";

export const Route = createFileRoute("/app/care-files/")({ component: CareFiles });

function CareFiles() {
  const { t, label } = useI18n();
  const { user } = useAuth();
  const isFamily = user?.role === "family";
  const files = useQuery({
    queryKey: ["care-files"],
    queryFn: () => api<CareFile[]>("/care-files"),
  });
  const create = (
    <FormDialog
      title={t("New care file")}
      description={t("Record the patient's needs once. Caregivers you authorise will see it.")}
      trigger={
        <Button variant="cta">
          <Plus /> {t("New care file")}
        </Button>
      }
    >
      {(close) => <CareFileForm onDone={close} />}
    </FormDialog>
  );
  return (
    <>
      <PageHeader
        eyebrow={t("Care record")}
        title={t("Care files")}
        description={
          isFamily
            ? t(
                "One file per person you care for: condition, medications, routines and who may see them.",
              )
            : t("Care files you are currently authorised to see for your bookings.")
        }
      >
        {isFamily ? create : null}
      </PageHeader>
      <QueryState query={files}>
        {(data) =>
          data.length === 0 ? (
            <EmptyState
              title={t("No care files yet")}
              description={
                isFamily
                  ? t("Start by creating a care file for your relative.")
                  : t("A family gives you access when they accept your offer.")
              }
            >
              {isFamily ? create : null}
            </EmptyState>
          ) : (
            <ul className="grid gap-4 md:grid-cols-2">
              {data.map((file) => (
                <li key={file.id} className="border bg-card p-5">
                  <div className="flex items-start justify-between gap-3">
                    <Link
                      to="/app/care-files/$id"
                      params={{ id: file.id }}
                      className="min-w-0 truncate text-xl font-medium hover:underline"
                    >
                      {file.patient_pseudonym}
                    </Link>
                    <StatusBadge value={file.care_complexity} />
                  </div>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {file.patient_age_band} · {label(file.area)} · {label(file.mobility_level)}
                  </p>
                  <div className="mt-4">
                    <Tags items={file.conditions} />
                  </div>
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </>
  );
}
