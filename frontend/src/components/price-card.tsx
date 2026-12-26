import { useQuery } from "@tanstack/react-query";

import { QueryState, StatusBadge } from "@/components/kit";
import { post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { PriceResult } from "@/lib/types";

type PriceInput = {
  care_request_id?: string;
  offer_rate_egp?: number;
  area?: string;
  hours_per_shift?: number;
  shift_type?: string;
  care_complexity?: string;
  medication_count?: number;
  urgency?: string;
};

export function signalText(signal: string): string {
  if (signal === "below") return "Below the suggested range";
  return signal === "above" ? "Above the suggested range" : "Within the suggested range";
}

/** Fee recommendation: a suggested range with a below / within / above signal. A guide, never a binding price. */
export function PriceCard({ input }: { input: PriceInput }) {
  const { t, lang, money } = useI18n();
  const price = useQuery({
    queryKey: ["price", input, lang],
    queryFn: () => post<PriceResult>("/price", { ...input, language: lang }),
  });
  return (
    <QueryState query={price}>
      {(data) => {
        const span = Math.max(data.high - data.low, 1);
        const min = data.low - span * 0.5;
        const max = data.high + span * 0.5;
        const at = (value: number) =>
          `${Math.min(Math.max(((value - min) / (max - min)) * 100, 0), 100)}%`;
        const compared = data.compared_amount_egp;
        return (
          <div className="grid gap-4">
            <div className="grid grid-cols-3 gap-px border bg-border text-center">
              {(
                [
                  [t("Low"), data.low],
                  [t("Typical"), data.median],
                  [t("High"), data.high],
                ] as const
              ).map(([name, value]) => (
                <div key={name} className="bg-background p-3">
                  <p className="eyebrow text-[0.65rem] text-muted-foreground">{name}</p>
                  <p className="mt-1 text-lg font-medium">{money(value)}</p>
                </div>
              ))}
            </div>
            <div dir="ltr">
              <div className="relative h-2.5 bg-sand-deep">
                <div
                  className="absolute inset-y-0 bg-teal"
                  style={{ left: at(data.low), right: `calc(100% - ${at(data.high)})` }}
                />
                {typeof compared === "number" ? (
                  <div
                    className="absolute -inset-y-1.5 w-1 bg-coral"
                    style={{ left: at(compared) }}
                  />
                ) : null}
              </div>
            </div>
            {typeof compared === "number" ? (
              <p className="flex flex-wrap items-center gap-2 text-sm">
                <StatusBadge value={data.signal}>{t(signalText(data.signal))}</StatusBadge>
                {t("{amount} per shift compared with the suggested range", {
                  amount: money(compared),
                })}
              </p>
            ) : null}
            {data.drivers.length > 0 ? (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">
                  {t("What shapes this range")}
                </summary>
                <ul className="mt-2 divide-y">
                  {data.drivers.map((driver) => (
                    <li key={driver.factor} className="flex justify-between gap-3 py-1.5">
                      <span className="text-muted-foreground">{driver.description}</span>
                      <span className="shrink-0 font-mono">{money(driver.impact_egp)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
            {data.notes && data.notes.length > 0 ? (
              <div className="border bg-muted/60 p-3 text-xs text-muted-foreground">
                <p className="font-medium text-foreground">{t("Notes & assumptions")}</p>
                <ul className="mt-1.5 space-y-1">
                  {data.notes.map((note) => (
                    <li key={note} dir="auto">
                      • {note}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-muted-foreground">
              <StatusBadge value={data.source_mode} />
              <span>{data.model_version}</span>
              {data.fallback_reason ? <span dir="ltr">· {data.fallback_reason}</span> : null}
            </div>
          </div>
        );
      }}
    </QueryState>
  );
}
