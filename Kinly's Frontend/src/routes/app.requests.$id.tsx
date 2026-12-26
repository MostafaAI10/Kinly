import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft } from "lucide-react";

import { Facts, PageHeader, Panel, QueryState, StatusBadge, Tags } from "@/components/kit";
import { PriceCard } from "@/components/price-card";
import { CaregiverOffer, FamilyOffers, MatchPanel } from "@/components/request-panels";
import { Button } from "@/components/ui/button";
import { api, patch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { CareRequest } from "@/lib/types";

export const Route = createFileRoute("/app/requests/$id")({ component: RequestPage });

function RequestPage() {
  const { id } = Route.useParams();
  const { t, label, date, money } = useI18n();
  const { user } = useAuth();
  const isFamily = user?.role === "family";
  const request = useQuery({
    queryKey: ["requests", id],
    queryFn: () => api<CareRequest>(`/requests/${id}`),
  });
  const cancel = useAction(() => patch<CareRequest>(`/requests/${id}`, { status: "cancelled" }), {
    success: t("Request cancelled"),
  });
  return (
    <>
      <Link
        to="/app/requests"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4 rtl:rotate-180" />{" "}
        {isFamily ? t("Care requests") : t("Open requests")}
      </Link>
      <QueryState query={request}>
        {(data) => (
          <>
            <PageHeader
              eyebrow={t("Care request")}
              title={`${label(data.area)} · ${label(data.requested_shift_type)}`}
              description={`${date(data.start_date)} – ${date(data.end_date)}`}
            >
              <StatusBadge value={data.status} />
              {isFamily && data.status === "open" ? (
                <Button
                  variant="outline"
                  size="sm"
                  disabled={cancel.isPending}
                  onClick={() => cancel.mutate(undefined)}
                >
                  {t("Cancel request")}
                </Button>
              ) : null}
            </PageHeader>
            <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
              <div className="grid content-start gap-6">
                <Panel title={t("What is needed")}>
                  <Facts
                    items={[
                      [t("Days"), data.requested_days.map((d) => label(d)).join(", ")],
                      [
                        t("Shift"),
                        `${label(data.requested_shift_type)} · ${t("{n} h", { n: data.hours_per_shift })}`,
                      ],
                      [t("Area"), `${label(data.area)}, ${label(data.governorate)}`],
                      [t("Maximum distance (km)"), data.max_distance_km],
                      [t("Budget per shift"), money(data.budget_egp)],
                      [t("Urgency"), <StatusBadge key="u" value={data.urgency} />],
                      [t("Required skills"), <Tags key="s" items={data.required_skills} />],
                      [t("Notes for caregivers"), data.notes],
                    ]}
                  />
                </Panel>
                {isFamily ? <MatchPanel request={data} /> : null}
                {isFamily ? <FamilyOffers request={data} /> : null}
                {user?.role === "caregiver" ? <CaregiverOffer request={data} /> : null}
              </div>
              <div className="grid content-start gap-6">
                <Panel
                  title={t("Fair-rate guidance")}
                  description={t(
                    "A suggested range for this request, compared with the family's budget.",
                  )}
                >
                  <PriceCard input={{ care_request_id: data.id }} />
                </Panel>
              </div>
            </div>
          </>
        )}
      </QueryState>
    </>
  );
}
