import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { BadgeCheck, Star } from "lucide-react";

import { EmptyState, Field, PageHeader, Pick, QueryState, Tags } from "@/components/kit";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Caregiver, Paginated } from "@/lib/types";
import { AREA_NAMES, SHIFT_TYPES, SKILLS } from "@/lib/vocab";

type Search = { area?: string; specialty?: string; shift?: string; sort?: string };
const SORTS = ["rating", "fee_asc", "fee_desc", "experience"];

export const Route = createFileRoute("/app/caregivers/")({
  validateSearch: (search: Record<string, unknown>): Search => {
    const out: Search = {};
    for (const key of ["area", "specialty", "shift", "sort"] as const) {
      const value = search[key];
      if (typeof value === "string" && value !== "") out[key] = value;
    }
    return out;
  },
  component: Caregivers,
});

function Caregivers() {
  const { t, label, money } = useI18n();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const sort = SORTS.includes(search.sort ?? "") ? search.sort : "rating";
  const caregivers = useQuery({
    queryKey: ["caregivers", "search", search],
    queryFn: () =>
      api<Paginated<Caregiver>>("/caregivers", {
        query: {
          area: search.area,
          specialty: search.specialty,
          shift_type: search.shift,
          sort_by: sort,
          limit: 50,
        },
      }),
  });
  const filter = (
    key: keyof Search,
    options: string[],
    name: string,
    labels?: Record<string, string>,
  ) => (
    <Field label={name}>
      <Pick
        value={search[key] ?? "all"}
        onChange={(value) =>
          void navigate({
            to: ".",
            search: (prev) => ({ ...prev, [key]: value === "all" ? undefined : value }),
          })
        }
        options={key === "sort" ? options : ["all", ...options]}
        labels={{ all: t("Any"), ...labels }}
      />
    </Field>
  );
  return (
    <>
      <PageHeader
        eyebrow={t("Marketplace")}
        title={t("Verified caregivers")}
        description={t("Only caregivers whose documents an administrator approved appear here.")}
      />
      <div className="mb-6 grid gap-4 border bg-card p-5 sm:grid-cols-2 lg:grid-cols-4">
        {filter("area", AREA_NAMES, t("Area"))}
        {filter("specialty", SKILLS, t("Skill"))}
        {filter("shift", SHIFT_TYPES, t("Shift"))}
        {filter("sort", SORTS, t("Sort by"), {
          rating: t("Highest rating"),
          fee_asc: t("Lowest fee"),
          fee_desc: t("Highest fee"),
          experience: t("Most experience"),
        })}
      </div>
      <QueryState query={caregivers}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={t("No caregivers match these filters")}
              description={t("Try removing a filter.")}
            />
          ) : (
            <ul className="grid gap-4 md:grid-cols-2">
              {data.items.map((caregiver) => (
                <li key={caregiver.id} className="border bg-card p-5">
                  <div className="flex items-start justify-between gap-3">
                    <Link
                      to="/app/caregivers/$id"
                      params={{ id: caregiver.id }}
                      className="inline-flex min-w-0 items-center gap-1.5 text-xl font-medium hover:underline"
                    >
                      <span className="truncate">{caregiver.full_name ?? t("Caregiver")}</span>
                      <BadgeCheck
                        className="size-5 shrink-0 text-teal"
                        aria-label={t("Verified")}
                      />
                    </Link>
                    <p className="shrink-0 text-end font-medium">
                      {money(caregiver.hourly_fee_egp)}
                      <span className="block text-xs font-normal text-muted-foreground">
                        {t("per hour")}
                      </span>
                    </p>
                  </div>
                  <p className="mt-1 flex flex-wrap items-center gap-x-3 text-sm text-muted-foreground">
                    <span>{label(caregiver.area)}</span>
                    <span>{t("{n} years of experience", { n: caregiver.experience_years })}</span>
                    <span className="inline-flex items-center gap-1 text-foreground">
                      <Star className="size-3.5 fill-coral text-coral" />
                      {Number(caregiver.rating_avg).toFixed(1)} ({caregiver.rating_count})
                    </span>
                  </p>
                  <div className="mt-4">
                    <Tags items={caregiver.specialties} />
                  </div>
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </>
  );
}
