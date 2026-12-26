import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useState } from "react";

import { Disclaimer, EmptyState, Panel, Pick, QueryState } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { api, post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useI18n } from "@/lib/i18n";
import type { Handoff, HandoffStatement } from "@/lib/types";

type PastHandoff = {
  id: string;
  language: string;
  source_note_ids: string[];
  valid_source_reference_rate: string;
  created_at: string;
};

function Statements({ title, items }: { title: string; items: HandoffStatement[] }) {
  const { t } = useI18n();
  return (
    <section className="border bg-background p-4">
      <h3 className="eyebrow text-coral-text">{title}</h3>
      {items.length === 0 ? (
        <p className="mt-3 text-sm text-muted-foreground">{t("Not recorded")}</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {items.map((item) => (
            <li key={item.text} className="text-sm leading-relaxed">
              <span dir="auto" className="block">
                {item.text}
              </span>
              {item.source_note_ids && item.source_note_ids.length > 0 ? (
                <span className="mt-1 block font-mono text-xs text-muted-foreground">
                  {t("Source")}: {item.source_note_ids.join(", ")}
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Care-history handoff summary: grounded in logged notes, each statement shown with its source note. */
export function HandoffPanel({ fileId }: { fileId: string }) {
  const { t, lang, dateTime } = useI18n();
  const [windowSize, setWindowSize] = useState("10");
  const [handoff, setHandoff] = useState<Handoff | null>(null);
  const past = useQuery({
    queryKey: ["care-files", fileId, "handoffs"],
    queryFn: () => api<PastHandoff[]>(`/care-files/${fileId}/handoffs`),
  });
  const generate = useAction(
    () => post<Handoff>(`/handoff/${fileId}`, { language: lang, window: Number(windowSize) }),
    { onSuccess: setHandoff },
  );
  return (
    <div className="grid gap-6">
      <Panel
        title={t("Handoff summary")}
        description={t(
          "A structured summary of recent visit notes for the incoming caregiver. Check it against the source notes.",
        )}
        actions={
          <div className="flex items-center gap-2">
            <div className="w-36">
              <Pick
                value={windowSize}
                onChange={setWindowSize}
                options={["5", "10", "20"]}
                labels={{
                  "5": t("Last 5 notes"),
                  "10": t("Last 10 notes"),
                  "20": t("Last 20 notes"),
                }}
              />
            </div>
            <Button
              variant="cta"
              disabled={generate.isPending}
              onClick={() => generate.mutate(undefined)}
            >
              <Sparkles /> {generate.isPending ? t("Generating…") : t("Generate handoff")}
            </Button>
          </div>
        }
      >
        {handoff ? (
          <div className="grid gap-4">
            <Disclaimer>{handoff.disclaimer}</Disclaimer>
            <div className="grid gap-4 md:grid-cols-2">
              <Statements title={t("Current status")} items={handoff.current_status} />
              <Statements title={t("Medication changes")} items={handoff.medication_changes} />
              <Statements title={t("Watch items")} items={handoff.watch_items} />
              <Statements
                title={t("Changes since last visit")}
                items={handoff.changes_since_last_visit}
              />
              <Statements title={t("Open questions")} items={handoff.open_questions} />
            </div>
            <p className="font-mono text-xs text-muted-foreground">
              {t("Statements with a valid source: {pct}%", {
                pct: Math.round(handoff.valid_source_reference_rate * 100),
              })}{" "}
              ·{" "}
              {t("Personal details removed before processing: {n}", {
                n: handoff.pii_redactions_count,
              })}{" "}
              · {handoff.model_version}
            </p>
          </div>
        ) : (
          <EmptyState
            title={t("No summary generated in this session")}
            description={t(
              "The summary uses only logged data and says 'not recorded' instead of guessing.",
            )}
          />
        )}
      </Panel>
      <Panel title={t("Earlier summaries")}>
        <QueryState query={past}>
          {(data) =>
            data.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t("Nothing recorded yet")}</p>
            ) : (
              <ul className="divide-y text-sm">
                {data.map((item) => (
                  <li key={item.id} className="flex flex-wrap justify-between gap-3 py-2.5">
                    <span>{dateTime(item.created_at)}</span>
                    <span className="font-mono text-xs text-muted-foreground">
                      {item.language.toUpperCase()} ·{" "}
                      {t("{n} source notes", { n: item.source_note_ids.length })}
                    </span>
                  </li>
                ))}
              </ul>
            )
          }
        </QueryState>
      </Panel>
    </div>
  );
}
