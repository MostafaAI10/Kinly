import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Plus } from "lucide-react";

import {
  EmptyState,
  FormDialog,
  PageHeader,
  QueryState,
  StatusBadge,
  Tags,
} from "@/components/kit";
import { RequestForm } from "@/components/request-form";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type { CareFile, CareRequest, Invitation, Paginated } from "@/lib/types";

export const Route = createFileRoute("/app/requests/")({ component: Requests });

function Requests() {
  const { t, label, date, money } = useI18n();
  const { user } = useAuth();
  const navigate = useNavigate();
  const isFamily = user?.role === "family";
  const requests = useQuery({
    queryKey: ["requests"],
    queryFn: () => api<Paginated<CareRequest>>("/requests", { query: { limit: 100 } }),
  });
  const files = useQuery({
    queryKey: ["care-files"],
    queryFn: () => api<CareFile[]>("/care-files"),
    enabled: isFamily,
  });
  const invitations = useQuery({
    queryKey: ["invitations"],
    queryFn: () => api<Invitation[]>("/invitations"),
    enabled: user?.role === "caregiver",
    retry: false,
  });
  const invited = new Set(
    invitations.data?.filter((i) => i.status === "pending").map((i) => i.request_id),
  );
  const create = (
    <FormDialog
      title={t("Post a care request")}
      description={t(
        "Say when you need care, which skills matter and your budget. Verified caregivers can then send offers.",
      )}
      trigger={
        <Button variant="cta">
          <Plus /> {t("Post a care request")}
        </Button>
      }
    >
      {(close) => (
        <RequestForm
          files={files.data ?? []}
          onDone={(created) => {
            close();
            void navigate({ to: "/app/requests/$id", params: { id: created.id } });
          }}
        />
      )}
    </FormDialog>
  );
  return (
    <>
      <PageHeader
        eyebrow={t("Marketplace")}
        title={isFamily ? t("Care requests") : t("Open requests")}
        description={
          isFamily
            ? t("Your requests, the caregivers Kinly suggests and the offers you receive.")
            : t(
                "Requests that are open or that a family invited you to. Send an offer with your rate.",
              )
        }
      >
        {isFamily ? create : null}
      </PageHeader>
      <QueryState query={requests}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={t("No requests yet")}
              description={
                isFamily
                  ? t("Post your first care request to receive offers.")
                  : t("New requests will appear here.")
              }
            >
              {isFamily ? create : null}
            </EmptyState>
          ) : (
            <ul className="grid gap-4">
              {data.items.map((request) => (
                <li key={request.id} className="border bg-card p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <Link
                        to="/app/requests/$id"
                        params={{ id: request.id }}
                        className="text-xl font-medium hover:underline"
                      >
                        {label(request.area)} · {label(request.requested_shift_type)} ·{" "}
                        {t("{n} h", { n: request.hours_per_shift })}
                      </Link>
                      <p className="mt-1 text-sm text-muted-foreground">
                        {date(request.start_date)} – {date(request.end_date)} ·{" "}
                        {request.requested_days.map((d) => label(d)).join(", ")}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {invited.has(request.id) ? <StatusBadge value="invited" /> : null}
                      {request.urgency === "standard" ? null : (
                        <StatusBadge value={request.urgency} />
                      )}
                      <StatusBadge value={request.status} />
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
                    <Tags items={request.required_skills} />
                    <p className="text-lg font-medium">
                      {money(request.budget_egp)}{" "}
                      <span className="text-sm font-normal text-muted-foreground">
                        {t("per shift")}
                      </span>
                    </p>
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
