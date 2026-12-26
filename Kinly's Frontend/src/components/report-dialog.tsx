import { Flag } from "lucide-react";
import { useState } from "react";

import { Field, FormDialog, Pick } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import { REPORT_CATEGORIES } from "@/lib/vocab";

/** Sends a report about another user to the platform administrators. */
export function ReportDialog({
  targetUserId,
  bookingId,
}: {
  targetUserId: string;
  bookingId?: string;
}) {
  const { t } = useI18n();
  return (
    <FormDialog
      title={t("Report a problem")}
      description={t(
        "An administrator reviews every report. Do not include health details that are not needed.",
      )}
      trigger={
        <Button variant="ghost" size="sm">
          <Flag /> {t("Report")}
        </Button>
      }
    >
      {(close) => (
        <ReportForm targetUserId={targetUserId} bookingId={bookingId ?? null} onDone={close} />
      )}
    </FormDialog>
  );
}

function ReportForm({
  targetUserId,
  bookingId,
  onDone,
}: {
  targetUserId: string;
  bookingId: string | null;
  onDone: () => void;
}) {
  const { t } = useI18n();
  const [category, setCategory] = useState("other");
  const [description, setDescription] = useState("");
  const send = useAction(
    () =>
      post("/reports", {
        target_user_id: targetUserId,
        booking_id: bookingId,
        category,
        description,
      }),
    { success: t("Report sent to the administrators"), onSuccess: onDone },
  );
  return (
    <form
      className="grid gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        send.mutate(undefined);
      }}
    >
      <Field label={t("Category")}>
        <Pick value={category} onChange={setCategory} options={REPORT_CATEGORIES} />
      </Field>
      <Field label={t("What happened")}>
        <Textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          rows={4}
          required
          minLength={10}
        />
      </Field>
      <Button type="submit" variant="cta" disabled={send.isPending} className="justify-self-start">
        {t("Send report")}
      </Button>
    </form>
  );
}
