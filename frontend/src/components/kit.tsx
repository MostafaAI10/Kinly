import type { UseQueryResult } from "@tanstack/react-query";
import { AlertCircle, Info } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function Eyebrow({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn("eyebrow text-coral-text", className)}>{children}</p>;
}

export function PageHeader({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <header className="kinly-page-header mb-8 flex flex-col gap-4 border-b pb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow ? <Eyebrow className="mb-2">{eyebrow}</Eyebrow> : null}
        <h1 className="text-3xl font-medium text-foreground">{title}</h1>
        {description ? <p className="mt-2 max-w-2xl text-muted-foreground">{description}</p> : null}
      </div>
      {children ? <div className="flex shrink-0 flex-wrap gap-2">{children}</div> : null}
    </header>
  );
}

export function Panel({
  title,
  description,
  actions,
  children,
  className,
}: {
  title?: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("kinly-panel border bg-card", className)}>
      {title ? (
        <div className="flex flex-wrap items-start justify-between gap-3 border-b px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-lg font-medium">{title}</h2>
            {description ? (
              <p className="mt-1 text-sm text-muted-foreground">{description}</p>
            ) : null}
          </div>
          {actions ? <div className="flex shrink-0 flex-wrap gap-2">{actions}</div> : null}
        </div>
      ) : null}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function QueryState<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  const { lang, t } = useI18n();
  if (query.isPending) {
    return (
      <div className="space-y-3" aria-busy="true">
        <Skeleton className="h-6 w-1/3" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-20 w-full" />
      </div>
    );
  }
  if (query.isError) {
    return (
      <div
        role="alert"
        className="flex flex-wrap items-center gap-3 border border-destructive/40 bg-coral-soft p-4 text-sm"
      >
        <AlertCircle className="size-4 shrink-0 text-destructive" />
        <p className="min-w-0 flex-1">{errorMessage(query.error, lang)}</p>
        <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
          {t("Try again")}
        </Button>
      </div>
    );
  }
  return <>{children(query.data)}</>;
}

export function EmptyState({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <div className="border border-dashed bg-muted px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {description ? (
        <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">{description}</p>
      ) : null}
      {children ? <div className="mt-4 flex justify-center gap-2">{children}</div> : null}
    </div>
  );
}

const GOOD = new Set([
  "verified",
  "approved",
  "accepted",
  "completed",
  "active",
  "within",
  "resolved",
  "improved",
  "confirmed",
  "success",
  "low",
  "external_service",
  "external_llm",
]);
const WAIT = new Set([
  "pending",
  "open",
  "invited",
  "in_progress",
  "changed",
  "investigating",
  "soon",
  "medium",
  "needs_some_support",
  "unchanged",
  "shown",
  "viewed",
  "resubmit",
  "resubmission_required",
  "below",
  "unsubmitted",
  "matched",
  "external_rule_fallback",
  "baseline_fallback",
]);
const BAD = new Set([
  "rejected",
  "cancelled",
  "declined",
  "above",
  "needs_follow_up",
  "suspended",
  "urgent",
  "high",
  "withdrawn",
  "failure",
  "denied",
  "discontinued",
  "expired",
  "revoked",
  "dismissed",
]);

export function StatusBadge({
  value,
  children,
}: {
  value: string | null | undefined;
  children?: ReactNode;
}) {
  const { label } = useI18n();
  const key = value ?? "";
  const tone = GOOD.has(key)
    ? "bg-teal-soft text-teal-deep border-teal/30"
    : WAIT.has(key)
      ? "bg-sand text-ink border-sand-deep"
      : BAD.has(key)
        ? "bg-coral-soft text-ink border-coral/50"
        : "bg-muted text-muted-foreground border-border";
  return (
    <span
      className={cn(
        "eyebrow inline-flex items-center border px-2 py-0.5 text-[0.68rem] whitespace-nowrap",
        tone,
      )}
    >
      {children ?? label(key)}
    </span>
  );
}

export function Tags({ items }: { items: string[] }) {
  const { label } = useI18n();
  if (items.length === 0) return <span className="text-sm text-muted-foreground">—</span>;
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((item) => (
        <li key={item} className="border bg-muted px-2 py-0.5 text-xs">
          {label(item)}
        </li>
      ))}
    </ul>
  );
}

/** Responsible-AI notice. The API's `disclaimer` text is shown exactly as the server sent it. */
export function Disclaimer({ children }: { children: ReactNode }) {
  return (
    <p className="flex gap-2 border-s-2 border-coral bg-sand px-3 py-2 text-sm text-ink">
      <Info className="mt-0.5 size-4 shrink-0 text-coral-text" />
      <span>{children}</span>
    </p>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
      {items.map(([name, value]) => (
        <div key={name} className="min-w-0">
          <dt className="eyebrow text-[0.68rem] text-muted-foreground">{name}</dt>
          <dd className="mt-1 text-sm break-words">{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="grid gap-1.5 text-sm">
      <span className="font-medium">{label}</span>
      {children}
      {hint ? <span className="text-xs text-muted-foreground">{hint}</span> : null}
    </label>
  );
}

export function ChipSelect({
  legend,
  options,
  value,
  onChange,
}: {
  legend: string;
  options: string[];
  value: string[];
  onChange: (next: string[]) => void;
}) {
  const { label } = useI18n();
  return (
    <fieldset className="grid gap-1.5 text-sm">
      <legend className="mb-1.5 font-medium">{legend}</legend>
      <div className="flex flex-wrap gap-1.5">
        {options.map((option) => {
          const on = value.includes(option);
          return (
            <button
              key={option}
              type="button"
              aria-pressed={on}
              onClick={() => onChange(on ? value.filter((v) => v !== option) : [...value, option])}
              className={cn(
                "border px-2.5 py-1 text-xs transition-colors",
                on
                  ? "border-primary bg-primary text-primary-foreground"
                  : "bg-background hover:bg-accent",
              )}
            >
              {label(option)}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export function Pick({
  value,
  onChange,
  options,
  placeholder,
  labels,
}: {
  value: string;
  onChange: (value: string) => void;
  options: string[];
  placeholder?: string;
  labels?: Record<string, string>;
}) {
  const { label } = useI18n();
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="w-full">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {options.map((option) => (
          <SelectItem key={option} value={option}>
            {labels?.[option] ?? label(option)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export function FormDialog({
  trigger,
  title,
  description,
  children,
}: {
  trigger: ReactNode;
  title: string;
  description?: string;
  children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description ?? title}</DialogDescription>
        </DialogHeader>
        {open ? children(() => setOpen(false)) : null}
      </DialogContent>
    </Dialog>
  );
}
