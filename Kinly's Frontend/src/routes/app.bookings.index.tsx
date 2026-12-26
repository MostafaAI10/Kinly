import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";

import { EmptyState, PageHeader, QueryState, StatusBadge } from "@/components/kit";
import { CaregiverName } from "@/components/request-panels";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type { Booking } from "@/lib/types";

export const Route = createFileRoute("/app/bookings/")({ component: Bookings });

function Bookings() {
  const { t, date, money } = useI18n();
  const { user } = useAuth();
  const bookings = useQuery({ queryKey: ["bookings"], queryFn: () => api<Booking[]>("/bookings") });
  return (
    <>
      <PageHeader
        eyebrow={t("Care in progress")}
        title={t("Bookings")}
        description={t(
          "Confirmed care arrangements. Visits are logged against a booking and build the care history.",
        )}
      />
      <QueryState query={bookings}>
        {(data) =>
          data.length === 0 ? (
            <EmptyState
              title={t("No bookings yet")}
              description={t("A booking is created when an offer is accepted.")}
            />
          ) : (
            <ul className="grid gap-4">
              {data.map((booking) => (
                <li
                  key={booking.id}
                  className="flex flex-wrap items-center gap-4 border bg-card p-5"
                >
                  <div className="min-w-0 flex-1">
                    <Link
                      to="/app/bookings/$id"
                      params={{ id: booking.id }}
                      className="text-xl font-medium hover:underline"
                    >
                      {date(booking.start_at)} – {date(booking.end_at)}
                    </Link>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {user?.role === "family" ? (
                        <CaregiverName id={booking.caregiver_id} />
                      ) : (
                        t("Family booking")
                      )}
                    </p>
                  </div>
                  <p className="font-medium">{money(booking.agreed_rate_egp)}</p>
                  <StatusBadge value={booking.status} />
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </>
  );
}
