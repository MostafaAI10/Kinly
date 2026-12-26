import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { ArrowLeft, ClipboardPen, FileHeart, MessageSquare, Star } from "lucide-react";
import { useState } from "react";

import { CareHistoryPanel } from "@/components/care-file-sections";
import {
  Facts,
  Field,
  FormDialog,
  PageHeader,
  Panel,
  QueryState,
  StatusBadge,
} from "@/components/kit";
import { ReportDialog } from "@/components/report-dialog";
import { CaregiverName } from "@/components/request-panels";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { VisitForm } from "@/components/visit-form";
import { api, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { Booking, Caregiver, Conversation, Rating } from "@/lib/types";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/app/bookings/$id")({ component: BookingPage });

function RatingForm({ bookingId, onDone }: { bookingId: string; onDone: () => void }) {
  const { t } = useI18n();
  const [score, setScore] = useState(5);
  const [comment, setComment] = useState("");
  const rate = useAction(
    () => post<Rating>(`/bookings/${bookingId}/rating`, { score, comment: comment || null }),
    {
      success: t("Thank you for your rating"),
      onSuccess: onDone,
    },
  );
  return (
    <form
      className="grid gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        rate.mutate(undefined);
      }}
    >
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium">{t("Score")}</legend>
        <div className="flex gap-1">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              aria-label={t("{n} out of 5", { n })}
              aria-pressed={score === n}
              onClick={() => setScore(n)}
              className="p-1"
            >
              <Star className={cn("size-7", n <= score ? "fill-coral text-coral" : "text-input")} />
            </button>
          ))}
        </div>
      </fieldset>
      <Field label={t("Comment (optional)")}>
        <Textarea
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          rows={3}
          dir="auto"
        />
      </Field>
      <Button type="submit" variant="cta" disabled={rate.isPending} className="justify-self-start">
        {t("Send rating")}
      </Button>
    </form>
  );
}

function BookingPage() {
  const { id } = Route.useParams();
  const { t, dateTime, money } = useI18n();
  const { user } = useAuth();
  const navigate = useNavigate();
  const isFamily = user?.role === "family";
  const isCaregiver = user?.role === "caregiver";
  const booking = useQuery({
    queryKey: ["bookings", id],
    queryFn: () => api<Booking>(`/bookings/${id}`),
  });
  const caregiverId = booking.data?.caregiver_id;
  const caregiver = useQuery({
    queryKey: ["caregivers", caregiverId],
    queryFn: () => api<Caregiver>(`/caregivers/${caregiverId ?? ""}`),
    enabled: Boolean(caregiverId) && isFamily,
  });
  const act = useAction(
    (action: "start" | "complete" | "cancel") => post<Booking>(`/bookings/${id}/${action}`),
    {
      success: t("Booking updated"),
    },
  );
  const chat = useAction(
    (b: Booking) =>
      post<Conversation>(
        "/conversations",
        isFamily
          ? { caregiver_id: b.caregiver_id, booking_id: b.id }
          : { family_id: b.family_id, booking_id: b.id },
      ),
    {
      onSuccess: (conversation) =>
        void navigate({ to: "/app/messages", search: { c: conversation.id } }),
    },
  );
  return (
    <>
      <Link
        to="/app/bookings"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4 rtl:rotate-180" /> {t("Bookings")}
      </Link>
      <QueryState query={booking}>
        {(data) => {
          const live = data.status === "confirmed" || data.status === "in_progress";
          const reportTarget = isFamily ? caregiver.data?.user_id : data.family_id;
          return (
            <>
              <PageHeader
                eyebrow={t("Booking")}
                title={`${dateTime(data.start_at)}`}
                description={t("Until {date}", { date: dateTime(data.end_at) })}
              >
                <StatusBadge value={data.status} />
                {isCaregiver && live ? (
                  <FormDialog
                    title={t("Log a visit")}
                    description={t(
                      "Record what happened on this visit. The family and the next caregiver will read it.",
                    )}
                    trigger={
                      <Button variant="cta">
                        <ClipboardPen /> {t("Log a visit")}
                      </Button>
                    }
                  >
                    {(close) => <VisitForm booking={data} onDone={close} />}
                  </FormDialog>
                ) : null}
                {isFamily && data.status === "completed" ? (
                  <FormDialog
                    title={t("Rate this caregiver")}
                    trigger={
                      <Button variant="cta">
                        <Star /> {t("Rate caregiver")}
                      </Button>
                    }
                  >
                    {(close) => <RatingForm bookingId={id} onDone={close} />}
                  </FormDialog>
                ) : null}
              </PageHeader>
              <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.5fr)]">
                <div className="grid content-start gap-6">
                  <Panel title={t("Arrangement")}>
                    <Facts
                      items={[
                        [t("Caregiver"), <CaregiverName key="c" id={data.caregiver_id} />],
                        [t("Agreed rate per shift"), money(data.agreed_rate_egp)],
                        ...(data.agreed_schedule
                          ? [[t("Agreed schedule"), data.agreed_schedule] as [string, string]]
                          : []),
                        [t("Starts"), dateTime(data.start_at)],
                        [t("Ends"), dateTime(data.end_at)],
                        ...(data.cancellation_reason
                          ? [
                              [t("Cancellation reason"), data.cancellation_reason] as [
                                string,
                                string,
                              ],
                            ]
                          : []),
                      ]}
                    />
                    {isCaregiver && live && new Date(data.start_at) > new Date() ? (
                      <p className="mt-4 border bg-muted p-3 text-xs text-muted-foreground">
                        {t("Care-file access opens at {date}", { date: dateTime(data.start_at) })}
                      </p>
                    ) : null}
                    <div className="mt-6 flex flex-wrap gap-2 border-t pt-4">
                      <Button asChild variant="outline" size="sm">
                        <Link to="/app/care-files/$id" params={{ id: data.care_file_id }}>
                          <FileHeart /> {t("Open care file")}
                        </Link>
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={chat.isPending}
                        onClick={() => chat.mutate(data)}
                      >
                        <MessageSquare /> {t("Message")}
                      </Button>
                      {reportTarget ? (
                        <ReportDialog targetUserId={reportTarget} bookingId={data.id} />
                      ) : null}
                    </div>
                  </Panel>
                  {live ? (
                    <Panel title={t("Next step")}>
                      <div className="flex flex-wrap gap-2">
                        {data.status === "confirmed" ? (
                          <Button
                            variant="ink"
                            size="sm"
                            disabled={act.isPending}
                            onClick={() => act.mutate("start")}
                          >
                            {t("Mark as started")}
                          </Button>
                        ) : null}
                        <Button
                          variant="ink"
                          size="sm"
                          disabled={act.isPending}
                          onClick={() => act.mutate("complete")}
                        >
                          {t("Mark as completed")}
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={act.isPending}
                          onClick={() => act.mutate("cancel")}
                        >
                          {t("Cancel booking")}
                        </Button>
                      </div>
                      <p className="mt-3 text-sm text-muted-foreground">
                        {t(
                          "Completing or cancelling a booking ends the caregiver's access to the care file.",
                        )}
                      </p>
                    </Panel>
                  ) : null}
                </div>
                {isFamily || live ? <CareHistoryPanel fileId={data.care_file_id} /> : null}
              </div>
            </>
          );
        }}
      </QueryState>
    </>
  );
}
