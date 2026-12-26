import type { Lang, SourceMode } from "../types/api";
import { formatSourceMode } from "../lib/i18n";

export function KinlyLogo({ lang }: { lang: Lang }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-kinly-pine text-white font-bold text-lg tracking-tight">
        k
        <span
          aria-hidden="true"
          className="absolute -top-0.5 -end-0.5 h-2.5 w-2.5 rounded-full bg-kinly-coral ring-2 ring-white"
        />
      </div>
      <div className="leading-tight">
        <span className="block text-base font-bold text-kinly-ink">
          {lang === "ar" ? "كينلي" : "Kinly"}
        </span>
        <span className="block text-xs text-kinly-slate">
          {lang === "ar" ? "رعاية منزلية متصلة" : "Continuous Home Care"}
        </span>
      </div>
    </div>
  );
}

export function SourceModeBadge({ mode, lang }: { mode: SourceMode; lang: Lang }) {
  const styles: Record<SourceMode, string> = {
    external_service: "bg-kinly-pineSoft text-kinly-pineDeep border-kinly-pine/25",
    external_rule_fallback: "bg-amber-50 text-amber-800 border-amber-200",
    external_llm: "bg-sky-50 text-sky-800 border-sky-200",
    baseline_fallback: "bg-slate-100 text-slate-700 border-slate-200",
  };
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${styles[mode]}`}>
      {formatSourceMode(mode, lang)}
    </span>
  );
}

export function StatusPill({ status }: { status: string }) {
  const palette: Record<string, string> = {
    verified: "bg-kinly-pineSoft text-kinly-pineDeep",
    approved: "bg-kinly-pineSoft text-kinly-pineDeep",
    open: "bg-kinly-pineSoft text-kinly-pineDeep",
    confirmed: "bg-kinly-pineSoft text-kinly-pineDeep",
    in_progress: "bg-sky-50 text-sky-800",
    completed: "bg-slate-100 text-slate-700",
    matched: "bg-sky-50 text-sky-800",
    pending: "bg-amber-50 text-amber-800",
    resubmission_required: "bg-amber-50 text-amber-800",
    rejected: "bg-kinly-coralSoft text-kinly-coral",
    cancelled: "bg-kinly-coralSoft text-kinly-coral",
    declined: "bg-slate-100 text-slate-600",
    within: "bg-kinly-pineSoft text-kinly-pineDeep",
    below: "bg-amber-50 text-amber-800",
    above: "bg-kinly-coralSoft text-kinly-coral",
  };
  const cls = palette[status] || "bg-slate-100 text-slate-700";
  return (
    <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ${cls}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}
