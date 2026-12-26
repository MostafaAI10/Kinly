import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { EmptyState, Field, PageHeader, Pick, QueryState, StatusBadge } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, patch, post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { ModerationReport, User } from "@/lib/types";

export const Route = createFileRoute("/app/admin/reports")({ component: Reports });

const FILTERS = ["all", "open", "investigating", "resolved", "dismissed"];

function ReportCard({ report }: { report: ModerationReport }) {
  const { t, dateTime } = useI18n();
  const [notes, setNotes] = useState(report.resolution_notes ?? "");
  const update = useAction(
    (status: "investigating" | "resolved" | "dismissed") =>
      patch<ModerationReport>(`/admin/reports/${report.id}`, {
        status,
        resolution_notes: notes || null,
      }),
    { success: t("Report updated") },
  );
  const suspend = useAction(
    () =>
      post<User>(`/admin/users/${report.target_user_id}/suspend`, {
        reason: notes || `Moderation report: ${report.category}`,
      }),
    { success: t("Account suspended") },
  );
  const restore = useAction(() => post<User>(`/admin/users/${report.target_user_id}/unsuspend`), {
    success: t("Account restored"),
  });
  const closed = report.status === "resolved" || report.status === "dismissed";
  const busy = update.isPending || suspend.isPending || restore.isPending;
  return (
    <li className="border bg-card p-5">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge value={report.category} />
        <StatusBadge value={report.status} />
        <span className="ms-auto font-mono text-xs text-muted-foreground">
          {dateTime(report.created_at)}
        </span>
      </div>
      <p className="mt-3 leading-relaxed" dir="auto">
        {report.description}
      </p>
      <div className="mt-4 grid gap-3 border-t pt-4">
        <Field label={t("Resolution notes")}>
          <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
        <div className="flex flex-wrap gap-2">
          {closed ? null : (
            <>
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => update.mutate("investigating")}
              >
                {t("Investigating")}
              </Button>
              <Button
                variant="cta"
                size="sm"
                disabled={busy}
                onClick={() => update.mutate("resolved")}
              >
                {t("Resolve")}
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => update.mutate("dismissed")}
              >
                {t("Dismiss")}
              </Button>
            </>
          )}
          <Button
            variant="ink"
            size="sm"
            className="ms-auto"
            disabled={busy}
            onClick={() => suspend.mutate(undefined)}
          >
            {t("Suspend reported account")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => restore.mutate(undefined)}
          >
            {t("Restore account")}
          </Button>
        </div>
      </div>
    </li>
  );
}

function Reports() {
  const { t } = useI18n();
  const [status, setStatus] = useState("all");
  const reports = useQuery({
    queryKey: ["admin", "reports", status],
    queryFn: () =>
      api<ModerationReport[]>("/admin/reports", {
        query: { status: status === "all" ? undefined : status },
      }),
  });
  return (
    <>
      <PageHeader
        eyebrow={t("Administrator")}
        title={t("Reports and disputes")}
        description={t(
          "Reports sent by families and caregivers. Suspending an account signs the user out everywhere.",
        )}
      >
        <div className="w-48">
          <Pick value={status} onChange={setStatus} options={FILTERS} labels={{ all: t("Any") }} />
        </div>
      </PageHeader>
      <QueryState query={reports}>
        {(data) =>
          data.length === 0 ? (
            <EmptyState title={t("Nothing in this list")} />
          ) : (
            <ul className="grid gap-4">
              {data.map((report) => (
                <ReportCard key={report.id} report={report} />
              ))}
            </ul>
          )
        }
      </QueryState>
    </>
  );
}
