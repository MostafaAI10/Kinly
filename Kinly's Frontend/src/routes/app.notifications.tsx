import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";

import { EmptyState, PageHeader, QueryState } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { api, patch, post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { Notification, Paginated } from "@/lib/types";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/app/notifications")({ component: Notifications });

function Notifications() {
  const { t, lang, dateTime } = useI18n();
  const notifications = useQuery({
    queryKey: ["notifications", "list"],
    queryFn: () => api<Paginated<Notification>>("/notifications", { query: { limit: 100 } }),
  });
  const readAll = useAction(() => post("/notifications/read-all"));
  const read = useAction((id: string) => patch<Notification>(`/notifications/${id}/read`));
  return (
    <>
      <PageHeader eyebrow={t("Updates")} title={t("Notifications")}>
        <Button
          variant="outline"
          disabled={readAll.isPending}
          onClick={() => readAll.mutate(undefined)}
        >
          {t("Mark all as read")}
        </Button>
      </PageHeader>
      <QueryState query={notifications}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={t("No notifications yet")}
              description={t("Offers, bookings, messages and verification decisions show up here.")}
            />
          ) : (
            <ul className="border bg-card">
              {data.items.map((item) => (
                <li
                  key={item.id}
                  className={cn(
                    "flex flex-wrap items-start gap-3 border-b border-s-2 px-5 py-4 last:border-b-0",
                    item.is_read ? "border-s-transparent" : "border-s-coral bg-sand",
                  )}
                >
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{lang === "ar" ? item.title_ar : item.title_en}</p>
                    <p className="mt-0.5 text-sm text-muted-foreground">
                      {lang === "ar" ? item.body_ar : item.body_en}
                    </p>
                    <p className="mt-1 font-mono text-xs text-muted-foreground">
                      {dateTime(item.created_at)}
                    </p>
                  </div>
                  {item.is_read ? null : (
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={read.isPending}
                      onClick={() => read.mutate(item.id)}
                    >
                      {t("Mark as read")}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </>
  );
}
