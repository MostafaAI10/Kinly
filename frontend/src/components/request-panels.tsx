import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { BadgeCheck, Star } from "lucide-react";
import { useState } from "react";

import { EmptyState, Field, Panel, QueryState, StatusBadge } from "@/components/kit";
import { PriceCard, signalText } from "@/components/price-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type {
  BookingAccept,
  Caregiver,
  CareRequest,
  Invitation,
  MatchResult,
  Offer,
} from "@/lib/types";

export function CaregiverName({ id }: { id: string }) {
  const { t } = useI18n();
  const caregiver = useQuery({
    queryKey: ["caregivers", id],
    queryFn: () => api<Caregiver>(`/caregivers/${id}`),
  });
  return (
    <Link
      to="/app/caregivers/$id"
      params={{ id }}
      className="inline-flex items-center gap-1.5 font-medium hover:underline"
    >
      {caregiver.data?.full_name ?? t("Caregiver")}
      {caregiver.data?.is_verified ? (
        <BadgeCheck className="size-4 text-teal" aria-label={t("Verified")} />
      ) : null}
    </Link>
  );
}

/** Caregiver matching and ranking: a ranked shortlist with the reasons for each suggestion. */
export function MatchPanel({ request }: { request: CareRequest }) {
  const { t, lang, label, money } = useI18n();
  const matches = useQuery({
    queryKey: ["match", request.id, lang],
    queryFn: () =>
      post<MatchResult>("/match", { care_request_id: request.id, top_n: 10, language: lang }),
    enabled: request.status === "open",
  });
  const [invited, setInvited] = useState<string[]>([]);
  const invite = useAction(
    (candidate: { caregiver_id: string; rank: number }) =>
      post<Invitation>(`/requests/${request.id}/invitations`, {
        caregiver_id: candidate.caregiver_id,
        shown_rank: candidate.rank,
      }),
    {
      success: t("Invitation sent"),
      onSuccess: (inv) => setInvited((prev) => [...prev, inv.caregiver_id]),
    },
  );
  if (request.status !== "open") return null;
  return (
    <Panel
      title={t("Suggested caregivers")}
      description={t(
        "Ranked for this request on skills, distance, availability, experience, rating and language.",
      )}
    >
      <QueryState query={matches}>
        {(data) => (
          <div className="grid gap-4">
            {data.results.length === 0 ? (
              <EmptyState
                title={t("No verified caregiver fits this request yet")}
                description={t(
                  "Try a wider distance or different days, or browse the caregiver directory.",
                )}
              />
            ) : (
              <ol className="divide-y">
                {data.results.map((candidate) => (
                  <li
                    key={candidate.caregiver_id}
                    className="flex flex-wrap items-start gap-4 py-4"
                  >
                    <span className="grid size-9 shrink-0 place-items-center bg-teal font-mono text-sm text-primary-foreground">
                      {candidate.rank}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <Link
                          to="/app/caregivers/$id"
                          params={{ id: candidate.caregiver_id }}
                          className="text-lg font-medium hover:underline"
                        >
                          {candidate.full_name ?? t("Caregiver")}
                        </Link>
                        <span className="text-sm text-muted-foreground">
                          {label(candidate.area)} · {money(candidate.hourly_fee_egp)}{" "}
                          {t("per hour")}
                        </span>
                        <span className="inline-flex items-center gap-1 text-sm">
                          <Star className="size-3.5 fill-coral text-coral" />{" "}
                          {Number(candidate.rating_avg).toFixed(1)}
                        </span>
                      </div>
                      <ul className="mt-2 space-y-1 text-sm text-foreground/85">
                        {candidate.reasons.map((reason) => (
                          <li key={reason} className="flex gap-2">
                            <span className="mt-2 size-1.5 shrink-0 bg-coral" aria-hidden="true" />
                            {reason}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-2">
                      <span className="font-mono text-xs text-muted-foreground">
                        {t("Match score {score}", { score: candidate.score.toFixed(2) })}
                      </span>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={invite.isPending || invited.includes(candidate.caregiver_id)}
                        onClick={() => invite.mutate(candidate)}
                      >
                        {invited.includes(candidate.caregiver_id) ? t("Invited") : t("Invite")}
                      </Button>
                    </div>
                  </li>
                ))}
              </ol>
            )}
            <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-muted-foreground">
              <StatusBadge value={data.source_mode} />
              <span>
                {t("{eligible} of {total} verified caregivers passed the filters", {
                  eligible: data.eligible_count,
                  total: data.total_verified_evaluated,
                })}{" "}
                · {data.model_version}
              </span>
              {data.fallback_reason ? <span dir="ltr">· {data.fallback_reason}</span> : null}
            </div>
          </div>
        )}
      </QueryState>
    </Panel>
  );
}

function FeeSignal({ offer }: { offer: Offer }) {
  const { t } = useI18n();
  if (!offer.fee_signal) return null;
  return <StatusBadge value={offer.fee_signal}>{t(signalText(offer.fee_signal))}</StatusBadge>;
}

export function FamilyOffers({ request }: { request: CareRequest }) {
  const { t, money, dateTime } = useI18n();
  const navigate = useNavigate();
  const offers = useQuery({
    queryKey: ["requests", request.id, "offers"],
    queryFn: () => api<Offer[]>(`/requests/${request.id}/offers`),
  });
  const accept = useAction((offerId: string) => post<BookingAccept>(`/offers/${offerId}/accept`), {
    success: t("Offer accepted. The booking is confirmed."),
    onSuccess: (result) =>
      void navigate({ to: "/app/bookings/$id", params: { id: result.booking.id } }),
  });
  const decline = useAction((offerId: string) => post<Offer>(`/offers/${offerId}/decline`), {
    success: t("Offer declined"),
  });
  return (
    <Panel
      title={t("Offers")}
      description={t(
        "Accepting an offer confirms the booking, opens a chat and gives the caregiver time-limited access to the care file.",
      )}
    >
      <QueryState query={offers}>
        {(data) =>
          data.length === 0 ? (
            <EmptyState
              title={t("No offers yet")}
              description={t("Invite suggested caregivers to get offers sooner.")}
            />
          ) : (
            <ul className="divide-y">
              {data.map((offer) => (
                <li key={offer.id} className="flex flex-wrap items-start gap-4 py-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-3">
                      <CaregiverName id={offer.caregiver_id} />
                      <span className="text-lg font-medium">{money(offer.rate_egp)}</span>
                      <FeeSignal offer={offer} />
                      <StatusBadge value={offer.status} />
                    </div>
                    {offer.proposed_schedule ? (
                      <p className="mt-1 text-sm">{offer.proposed_schedule}</p>
                    ) : null}
                    {offer.message ? (
                      <p className="mt-1 text-sm text-muted-foreground" dir="auto">
                        {offer.message}
                      </p>
                    ) : null}
                    <p className="mt-1 font-mono text-xs text-muted-foreground">
                      {dateTime(offer.created_at)}
                    </p>
                  </div>
                  {offer.status === "pending" && request.status === "open" ? (
                    <div className="flex shrink-0 gap-2">
                      <Button
                        variant="cta"
                        size="sm"
                        disabled={accept.isPending}
                        onClick={() => accept.mutate(offer.id)}
                      >
                        {t("Accept offer")}
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={decline.isPending}
                        onClick={() => decline.mutate(offer.id)}
                      >
                        {t("Decline")}
                      </Button>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </Panel>
  );
}

export function CaregiverOffer({ request }: { request: CareRequest }) {
  const { t, money } = useI18n();
  const offers = useQuery({
    queryKey: ["requests", request.id, "offers"],
    queryFn: () => api<Offer[]>(`/requests/${request.id}/offers`),
  });
  const [form, setForm] = useState({
    rate: request.budget_egp.split(".")[0] ?? "",
    schedule: "",
    message: "",
  });
  const [checkedRate, setCheckedRate] = useState<number | null>(null);
  const send = useAction(
    () =>
      post<Offer>(`/requests/${request.id}/offers`, {
        rate_egp: Number(form.rate),
        proposed_schedule: form.schedule || null,
        message: form.message || null,
      }),
    { success: t("Offer sent") },
  );
  const withdraw = useAction((offerId: string) => post<Offer>(`/offers/${offerId}/withdraw`), {
    success: t("Offer withdrawn"),
  });
  const pending = offers.data?.some((o) => o.status === "pending") ?? false;
  return (
    <Panel
      title={t("Your offer")}
      description={t(
        "Propose your rate per shift. Kinly shows where it sits against the suggested range.",
      )}
    >
      <QueryState query={offers}>
        {(data) => (
          <div className="grid gap-5">
            {data.length > 0 ? (
              <ul className="divide-y border-b">
                {data.map((offer) => (
                  <li key={offer.id} className="flex flex-wrap items-center gap-3 py-3">
                    <span className="text-lg font-medium">{money(offer.rate_egp)}</span>
                    <FeeSignal offer={offer} />
                    <StatusBadge value={offer.status} />
                    {offer.status === "pending" ? (
                      <Button
                        variant="outline"
                        size="sm"
                        className="ms-auto"
                        disabled={withdraw.isPending}
                        onClick={() => withdraw.mutate(offer.id)}
                      >
                        {t("Withdraw")}
                      </Button>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : null}
            {request.status === "open" && !pending ? (
              <form
                className="grid gap-4"
                onSubmit={(event) => {
                  event.preventDefault();
                  send.mutate(undefined);
                }}
              >
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label={t("Your rate per shift (EGP)")}>
                    <Input
                      type="number"
                      min={1}
                      value={form.rate}
                      onChange={(e) => setForm((p) => ({ ...p, rate: e.target.value }))}
                      required
                    />
                  </Field>
                  <Field label={t("Proposed schedule")}>
                    <Input
                      value={form.schedule}
                      onChange={(e) => setForm((p) => ({ ...p, schedule: e.target.value }))}
                    />
                  </Field>
                </div>
                <Field label={t("Message to the family")}>
                  <Textarea
                    value={form.message}
                    onChange={(e) => setForm((p) => ({ ...p, message: e.target.value }))}
                    rows={2}
                  />
                </Field>
                {checkedRate !== null ? (
                  <div className="border bg-muted p-4">
                    <PriceCard
                      input={{ care_request_id: request.id, offer_rate_egp: checkedRate }}
                    />
                  </div>
                ) : null}
                <div className="flex flex-wrap gap-3">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={form.rate === ""}
                    onClick={() => setCheckedRate(Number(form.rate))}
                  >
                    {t("Check my rate")}
                  </Button>
                  <Button type="submit" variant="cta" disabled={send.isPending || form.rate === ""}>
                    {t("Send offer")}
                  </Button>
                </div>
              </form>
            ) : null}
          </div>
        )}
      </QueryState>
    </Panel>
  );
}
