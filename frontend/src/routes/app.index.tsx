import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";

import { EmptyState, PageHeader, Panel, QueryState, StatusBadge } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type {
  AdminStats,
  Booking,
  CareFile,
  CareRequest,
  Caregiver,
  Invitation,
  MlMonitoring,
  Paginated,
} from "@/lib/types";

export const Route = createFileRoute("/app/")({ component: Overview });

function Overview() {
  const { user } = useAuth();
  if (user?.role === "admin") return <AdminOverview />;
  if (user?.role === "caregiver") return <CaregiverOverview />;
  return <FamilyOverview />;
}

function Stat({ name, value, children }: { name: string; value: ReactNode; children?: ReactNode }) {
  return (
    <div className="border bg-card p-5">
      <p className="eyebrow text-[0.68rem] text-muted-foreground">{name}</p>
      <p className="mt-3 text-4xl font-medium">{value}</p>
      {children}
    </div>
  );
}

function MoreLink({
  to,
  children,
}: {
  to: "/app/care-files" | "/app/requests" | "/app/bookings" | "/app/profile";
  children: ReactNode;
}) {
  return (
    <Link
      to={to}
      className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
    >
      {children} <ArrowRight className="size-3.5 rtl:rotate-180" />
    </Link>
  );
}

function BookingList({ bookings }: { bookings: Booking[] }) {
  const { t, date, money } = useI18n();
  if (bookings.length === 0) {
    return (
      <EmptyState
        title={t("No bookings yet")}
        description={t("A booking is created when an offer is accepted.")}
      />
    );
  }
  return (
    <ul className="divide-y">
      {bookings.slice(0, 5).map((booking) => (
        <li key={booking.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
          <Link
            to="/app/bookings/$id"
            params={{ id: booking.id }}
            className="font-medium hover:underline"
          >
            {date(booking.start_at)} – {date(booking.end_at)}
          </Link>
          <span className="flex items-center gap-3 text-sm text-muted-foreground">
            {money(booking.agreed_rate_egp)}
            <StatusBadge value={booking.status} />
          </span>
        </li>
      ))}
    </ul>
  );
}

function FamilyOverview() {
  const { t } = useI18n();
  const { user } = useAuth();
  const files = useQuery({
    queryKey: ["care-files"],
    queryFn: () => api<CareFile[]>("/care-files"),
  });
  const requests = useQuery({
    queryKey: ["requests"],
    queryFn: () => api<Paginated<CareRequest>>("/requests"),
  });
  const bookings = useQuery({ queryKey: ["bookings"], queryFn: () => api<Booking[]>("/bookings") });
  const open = requests.data?.items.filter((r) => r.status === "open").length;
  const active = bookings.data?.filter(
    (b) => b.status === "confirmed" || b.status === "in_progress",
  ).length;
  return (
    <>
      <PageHeader
        eyebrow={t("Family")}
        title={t("Welcome, {name}", { name: user?.full_name ?? "" })}
        description={t(
          "Create a care file, post a request and follow the care story in one place.",
        )}
      >
        <Button asChild variant="cta">
          <Link to="/app/requests">{t("Post a care request")}</Link>
        </Button>
      </PageHeader>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat name={t("Care files")} value={files.data?.length ?? "—"}>
          <MoreLink to="/app/care-files">{t("Manage care files")}</MoreLink>
        </Stat>
        <Stat name={t("Open requests")} value={open ?? "—"}>
          <MoreLink to="/app/requests">{t("See requests and offers")}</MoreLink>
        </Stat>
        <Stat name={t("Active bookings")} value={active ?? "—"}>
          <MoreLink to="/app/bookings">{t("See bookings")}</MoreLink>
        </Stat>
      </div>
      <Panel title={t("Recent bookings")} className="mt-6">
        <QueryState query={bookings}>{(data) => <BookingList bookings={data} />}</QueryState>
      </Panel>
    </>
  );
}

function CaregiverOverview() {
  const { t } = useI18n();
  const { user } = useAuth();
  const me = useQuery({
    queryKey: ["caregivers", "me"],
    queryFn: () => api<Caregiver>("/caregivers/me"),
  });
  const verified = me.data?.verification_status === "verified";
  const invitations = useQuery({
    queryKey: ["invitations"],
    queryFn: () => api<Invitation[]>("/invitations"),
    enabled: verified,
  });
  const bookings = useQuery({ queryKey: ["bookings"], queryFn: () => api<Booking[]>("/bookings") });
  return (
    <>
      <PageHeader
        eyebrow={t("Caregiver")}
        title={t("Welcome, {name}", { name: user?.full_name ?? "" })}
        description={t("Browse requests that fit you, send offers and log every visit.")}
      />
      <QueryState query={me}>
        {(profile) => (
          <>
            {profile.verification_status === "verified" ? null : (
              <div className="mb-6 flex flex-wrap items-center gap-4 border border-coral/50 bg-coral-soft p-5">
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    {t("Your profile is not verified yet")}{" "}
                    <StatusBadge value={profile.verification_status} />
                  </p>
                  <p className="mt-1 text-sm">
                    {profile.verification_rejection_reason ??
                      t(
                        "Complete your profile and upload your Syndicate ID and National ID. Only verified caregivers appear in search and can receive requests.",
                      )}
                  </p>
                </div>
                <Button asChild variant="ink">
                  <Link to="/app/profile">{t("Complete verification")}</Link>
                </Button>
              </div>
            )}
            <div className="grid gap-4 sm:grid-cols-3">
              <Stat
                name={t("Rating")}
                value={profile.rating_count > 0 ? Number(profile.rating_avg).toFixed(1) : "—"}
              >
                <p className="mt-3 text-sm text-muted-foreground">
                  {t("{n} ratings", { n: profile.rating_count })}
                </p>
              </Stat>
              <Stat
                name={t("Invitations")}
                value={invitations.data?.filter((i) => i.status === "pending").length ?? "—"}
              >
                <MoreLink to="/app/requests">{t("Browse open requests")}</MoreLink>
              </Stat>
              <Stat name={t("Bookings")} value={bookings.data?.length ?? "—"}>
                <MoreLink to="/app/bookings">{t("See bookings")}</MoreLink>
              </Stat>
            </div>
          </>
        )}
      </QueryState>
      <Panel title={t("Recent bookings")} className="mt-6">
        <QueryState query={bookings}>{(data) => <BookingList bookings={data} />}</QueryState>
      </Panel>
    </>
  );
}

function Breakdown({ title, counts }: { title: string; counts: Record<string, number> }) {
  const { t } = useI18n();
  const entries = Object.entries(counts);
  return (
    <Panel title={title}>
      {entries.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("Nothing recorded yet")}</p>
      ) : (
        <ul className="space-y-2">
          {entries.map(([key, count]) => (
            <li key={key} className="flex items-center justify-between gap-3">
              <StatusBadge value={key} />
              <span className="font-mono text-sm">{count}</span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

const pct = (value: number | null) => (value === null ? "—" : `${Math.round(value * 100)}%`);
const ms = (value: number | null) => (value === null ? "—" : `${value.toFixed(1)} ms`);

function AdminOverview() {
  const { t, label } = useI18n();
  const stats = useQuery({
    queryKey: ["admin", "stats"],
    queryFn: () => api<AdminStats>("/admin/stats"),
  });
  const ml = useQuery({
    queryKey: ["admin", "ml"],
    queryFn: () => api<MlMonitoring>("/admin/ml-monitoring"),
  });
  return (
    <>
      <PageHeader
        eyebrow={t("Administrator")}
        title={t("Platform overview")}
        description={t(
          "Aggregate numbers only. Administrators have no access to individual care records.",
        )}
      >
        <Button asChild variant="cta">
          <Link to="/app/admin/verifications">{t("Review verifications")}</Link>
        </Button>
      </PageHeader>
      <QueryState query={stats}>
        {(data) => (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <Stat
                name={t("Pending verifications")}
                value={data.caregivers_by_verification_status["pending"] ?? 0}
              />
              <Stat name={t("Open reports")} value={data.open_moderation_reports} />
              <Stat name={t("Visits logged")} value={data.total_visits_logged} />
            </div>
            <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <Breakdown title={t("Users")} counts={data.users_by_role} />
              <Breakdown title={t("Caregivers")} counts={data.caregivers_by_verification_status} />
              <Breakdown title={t("Care requests")} counts={data.requests_by_status} />
              <Breakdown title={t("Bookings")} counts={data.bookings_by_status} />
            </div>
          </>
        )}
      </QueryState>
      <Panel
        title={t("Model monitoring")}
        description={t(
          "Latency, validation failures and how often the built-in baseline answered instead of an external model.",
        )}
        className="mt-6"
      >
        <QueryState query={ml}>
          {(data) => (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="eyebrow border-b text-start text-[0.68rem] text-muted-foreground">
                    <th className="py-2 text-start font-normal">{t("Feature")}</th>
                    <th className="py-2 text-start font-normal">{t("Calls")}</th>
                    <th className="py-2 text-start font-normal">{t("Learned")}</th>
                    <th className="py-2 text-start font-normal">{t("Rule fallback")}</th>
                    <th className="py-2 text-start font-normal">p50</th>
                    <th className="py-2 text-start font-normal">p95</th>
                    <th className="py-2 text-start font-normal">{t("Validation failures")}</th>
                    <th className="py-2 text-start font-normal">{t("Baseline used")}</th>
                    <th className="py-2 text-start font-normal">{t("Errors")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {Object.entries(data.features).map(([name, row]) => (
                    <tr key={name}>
                      <td className="py-2.5 font-medium">{label(name)}</td>
                      <td className="py-2.5 font-mono">{row.total_invocations}</td>
                      <td className="py-2.5 font-mono">{row.external_learned_count ?? "—"}</td>
                      <td className="py-2.5 font-mono">{row.external_rule_fallback_count ?? "—"}</td>
                      <td className="py-2.5 font-mono">{ms(row.latency_ms_p50)}</td>
                      <td className="py-2.5 font-mono">{ms(row.latency_ms_p95)}</td>
                      <td className="py-2.5 font-mono">{pct(row.validation_failure_rate)}</td>
                      <td className="py-2.5 font-mono">{pct(row.fallback_rate)}</td>
                      <td className="py-2.5 font-mono">{pct(row.error_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </QueryState>
      </Panel>
    </>
  );
}
