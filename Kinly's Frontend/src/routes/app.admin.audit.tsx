import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { EmptyState, PageHeader, Pick, QueryState, StatusBadge } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { AuditLog, Paginated } from "@/lib/types";

export const Route = createFileRoute("/app/admin/audit")({ component: Audit });

const PAGE = 50;

function Audit() {
  const { t, label, dateTime } = useI18n();
  const [outcome, setOutcome] = useState("all");
  const [offset, setOffset] = useState(0);
  const logs = useQuery({
    queryKey: ["admin", "audit", outcome, offset],
    queryFn: () =>
      api<Paginated<AuditLog>>("/admin/audit-logs", {
        query: { outcome: outcome === "all" ? undefined : outcome, limit: PAGE, offset },
      }),
  });
  return (
    <>
      <PageHeader
        eyebrow={t("Administrator")}
        title={t("Audit log")}
        description={t(
          "A permanent record of who read or changed what. It holds no health details.",
        )}
      >
        <div className="w-44">
          <Pick
            value={outcome}
            onChange={(v) => {
              setOutcome(v);
              setOffset(0);
            }}
            options={["all", "success", "denied", "failure"]}
            labels={{ all: t("Any") }}
          />
        </div>
      </PageHeader>
      <QueryState query={logs}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title={t("Nothing in this list")} />
          ) : (
            <>
              <div className="overflow-x-auto border bg-card">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="eyebrow border-b text-[0.68rem] text-muted-foreground">
                      <th className="px-4 py-3 text-start font-normal">{t("When")}</th>
                      <th className="px-4 py-3 text-start font-normal">{t("Who")}</th>
                      <th className="px-4 py-3 text-start font-normal">{t("Action")}</th>
                      <th className="px-4 py-3 text-start font-normal">{t("On")}</th>
                      <th className="px-4 py-3 text-start font-normal">{t("Outcome")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {data.items.map((row) => (
                      <tr key={row.id}>
                        <td className="px-4 py-2.5 font-mono text-xs whitespace-nowrap">
                          {dateTime(row.created_at)}
                        </td>
                        <td className="px-4 py-2.5">{label(row.actor_role)}</td>
                        <td className="px-4 py-2.5 font-mono text-xs">{row.action}</td>
                        <td className="px-4 py-2.5">{label(row.resource_type)}</td>
                        <td className="px-4 py-2.5">
                          <StatusBadge value={row.outcome} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-4 flex items-center justify-between gap-3 text-sm">
                <span className="text-muted-foreground">
                  {t("{from}–{to} of {total}", {
                    from: offset + 1,
                    to: offset + data.items.length,
                    total: data.total,
                  })}
                </span>
                <span className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(offset - PAGE, 0))}
                  >
                    {t("Previous")}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={offset + PAGE >= data.total}
                    onClick={() => setOffset(offset + PAGE)}
                  >
                    {t("Next")}
                  </Button>
                </span>
              </div>
            </>
          )
        }
      </QueryState>
    </>
  );
}
