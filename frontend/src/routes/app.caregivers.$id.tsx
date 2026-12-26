import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { ArrowLeft, BadgeCheck, MessageSquare, Star } from "lucide-react";

import {
  EmptyState,
  Facts,
  PageHeader,
  Panel,
  QueryState,
  StatusBadge,
  Tags,
} from "@/components/kit";
import { ReportDialog } from "@/components/report-dialog";
import { Button } from "@/components/ui/button";
import { api, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { Caregiver, Conversation, Paginated, Rating } from "@/lib/types";

export const Route = createFileRoute("/app/caregivers/$id")({ component: CaregiverPage });

function CaregiverPage() {
  const { id } = Route.useParams();
  const { t, label, money, date } = useI18n();
  const { user } = useAuth();
  const navigate = useNavigate();
  const caregiver = useQuery({
    queryKey: ["caregivers", id],
    queryFn: () => api<Caregiver>(`/caregivers/${id}`),
  });
  const ratings = useQuery({
    queryKey: ["caregivers", id, "ratings"],
    queryFn: () => api<Paginated<Rating>>(`/caregivers/${id}/ratings`),
  });
  const chat = useAction(() => post<Conversation>("/conversations", { caregiver_id: id }), {
    onSuccess: (conversation) =>
      void navigate({ to: "/app/messages", search: { c: conversation.id } }),
  });
  return (
    <>
      {user?.role === "family" ? (
        <Link
          to="/app/caregivers"
          className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4 rtl:rotate-180" /> {t("Caregivers")}
        </Link>
      ) : null}
      <QueryState query={caregiver}>
        {(data) => (
          <>
            <PageHeader
              eyebrow={t("Caregiver profile")}
              title={data.full_name ?? t("Caregiver")}
              description={`${label(data.area)}, ${label(data.governorate)} · ${t("{n} years of experience", { n: data.experience_years })}`}
            >
              {data.is_verified ? (
                <span className="inline-flex items-center gap-1.5 border border-teal/30 bg-teal-soft px-3 py-2 text-sm font-medium text-teal-deep">
                  <BadgeCheck className="size-4" /> {t("Verified")}
                </span>
              ) : (
                <StatusBadge value={data.verification_status} />
              )}
              {user?.role === "family" ? (
                <>
                  <Button
                    variant="cta"
                    disabled={chat.isPending}
                    onClick={() => chat.mutate(undefined)}
                  >
                    <MessageSquare /> {t("Message")}
                  </Button>
                  <ReportDialog targetUserId={data.user_id} />
                </>
              ) : null}
            </PageHeader>
            <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
              <Panel title={t("About")}>
                {data.bio ? (
                  <p className="mb-6 leading-relaxed" dir="auto">
                    {data.bio}
                  </p>
                ) : null}
                <Facts
                  items={[
                    [t("Fee per hour"), money(data.hourly_fee_egp)],
                    [t("Languages"), data.languages.map((l) => label(l)).join(", ")],
                    [t("Skills"), <Tags key="s" items={data.specialties} />],
                    [t("Certifications"), <Tags key="c" items={data.certifications} />],
                    [t("Available days"), data.available_days.map((d) => label(d)).join(", ")],
                    [t("Shifts"), data.available_shift_types.map((s) => label(s)).join(", ")],
                    [
                      t("Past cases"),
                      data.past_cases_summary ??
                        t("{n} completed cases", { n: data.past_case_count }),
                    ],
                    [t("Response rate"), `${Math.round(Number(data.response_rate) * 100)}%`],
                  ]}
                />
              </Panel>
              <Panel title={t("Ratings")}>
                <p className="mb-4 flex items-center gap-2 text-3xl font-medium">
                  <Star className="size-6 fill-coral text-coral" />
                  {data.rating_count > 0 ? Number(data.rating_avg).toFixed(1) : "—"}
                  <span className="text-sm font-normal text-muted-foreground">
                    {t("{n} ratings", { n: data.rating_count })}
                  </span>
                </p>
                <QueryState query={ratings}>
                  {(list) =>
                    list.items.length === 0 ? (
                      <EmptyState title={t("No written reviews yet")} />
                    ) : (
                      <ul className="divide-y">
                        {list.items.map((rating) => (
                          <li key={rating.id} className="py-3 text-sm">
                            <p className="font-mono text-xs text-muted-foreground">
                              {rating.score}/5 · {date(rating.created_at)}
                            </p>
                            {rating.comment ? (
                              <p className="mt-1" dir="auto">
                                {rating.comment}
                              </p>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    )
                  }
                </QueryState>
              </Panel>
            </div>
          </>
        )}
      </QueryState>
    </>
  );
}
