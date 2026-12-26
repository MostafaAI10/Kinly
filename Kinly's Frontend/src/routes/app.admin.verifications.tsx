import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Eye } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, Field, PageHeader, Pick, QueryState, StatusBadge } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, errorMessage, post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { AdminVerification, SignedUrl } from "@/lib/types";

export const Route = createFileRoute("/app/admin/verifications")({ component: Verifications });

const STATUSES = ["pending", "verified", "rejected", "resubmission_required", "unsubmitted"];

function Submission({ item }: { item: AdminVerification }) {
  const { t, lang, label } = useI18n();
  const [reason, setReason] = useState("");
  const decide = useAction(
    (decision: "approve" | "reject" | "resubmit") =>
      post<AdminVerification>(`/admin/verifications/${item.caregiver_id}/decision`, {
        decision,
        reason: reason || null,
      }),
    { success: t("Decision recorded") },
  );
  const view = async (documentId: string) => {
    try {
      const signed = await api<SignedUrl>(
        `/admin/verifications/documents/${documentId}/signed-url`,
      );
      window.open(signed.signed_url, "_blank", "noopener");
    } catch (error) {
      toast.error(errorMessage(error, lang));
    }
  };
  const needsReason = reason.trim() === "";
  return (
    <li className="border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xl font-medium">{item.full_name}</p>
          <p className="text-sm text-muted-foreground">
            <span dir="ltr">{item.email}</span> · {label(item.area)}, {label(item.governorate)} ·{" "}
            {t("{n} years of experience", { n: item.experience_years })}
          </p>
        </div>
        <StatusBadge value={item.verification_status} />
      </div>
      <div className="mt-4">
        <p className="eyebrow mb-2 text-[0.68rem] text-muted-foreground">{t("Documents")}</p>
        {item.documents.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("No documents uploaded yet")}</p>
        ) : (
          <ul className="divide-y border-y">
            {item.documents.map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
                <span className="min-w-0 flex-1 font-medium">{label(doc.document_type)}</span>
                <StatusBadge value={doc.status} />
                {doc.purged_at ? (
                  <span className="text-xs text-muted-foreground">
                    {t("Image deleted after the decision")}
                  </span>
                ) : (
                  <Button variant="outline" size="sm" onClick={() => void view(doc.id)}>
                    <Eye /> {t("View for 5 minutes")}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      {item.verification_status === "pending" ? (
        <div className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
          <Field label={t("Reason (needed to reject or ask again)")}>
            <Input value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="cta"
              disabled={decide.isPending}
              onClick={() => decide.mutate("approve")}
            >
              {t("Approve")}
            </Button>
            <Button
              variant="outline"
              disabled={decide.isPending || needsReason}
              onClick={() => decide.mutate("resubmit")}
            >
              {t("Ask to resubmit")}
            </Button>
            <Button
              variant="outline"
              disabled={decide.isPending || needsReason}
              onClick={() => decide.mutate("reject")}
            >
              {t("Reject")}
            </Button>
          </div>
        </div>
      ) : item.verification_rejection_reason ? (
        <p className="mt-4 border-s-2 border-coral bg-coral-soft px-3 py-2 text-sm">
          {item.verification_rejection_reason}
        </p>
      ) : null}
    </li>
  );
}

function Verifications() {
  const { t } = useI18n();
  const [status, setStatus] = useState("pending");
  const submissions = useQuery({
    queryKey: ["admin", "verifications", status],
    queryFn: () => api<AdminVerification[]>("/admin/verifications", { query: { status } }),
  });
  return (
    <>
      <PageHeader
        eyebrow={t("Administrator")}
        title={t("Caregiver verification")}
        description={t(
          "Compare the Syndicate ID and National ID images with the profile. Manual review only; nothing is checked against official registries.",
        )}
      >
        <div className="w-56">
          <Pick value={status} onChange={setStatus} options={STATUSES} />
        </div>
      </PageHeader>
      <QueryState query={submissions}>
        {(data) =>
          data.length === 0 ? (
            <EmptyState title={t("Nothing in this list")} />
          ) : (
            <ul className="grid gap-4">
              {data.map((item) => (
                <Submission key={item.caregiver_id} item={item} />
              ))}
            </ul>
          )
        }
      </QueryState>
    </>
  );
}
