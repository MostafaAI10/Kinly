import { createFileRoute, Link, Navigate, useNavigate } from "@tanstack/react-router";
import { Stethoscope, Users } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { AuthShell } from "@/components/auth-shell";
import { Field } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

type AccountRole = "family" | "caregiver";

export const Route = createFileRoute("/register")({
  validateSearch: (search: Record<string, unknown>): { role?: AccountRole } => {
    const role = search["role"];
    return role === "caregiver" || role === "family" ? { role } : {};
  },
  head: () => ({
    meta: [
      { title: "Create an account — Kinly" },
      {
        name: "description",
        content: "Join Kinly as a family looking for home care or as a nurse or caregiver.",
      },
      { property: "og:title", content: "Create an account — Kinly" },
      {
        property: "og:description",
        content: "Join Kinly as a family looking for home care or as a nurse or caregiver.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: RegisterPage,
});

function RegisterPage() {
  const { t, lang } = useI18n();
  const { user, ready, register } = useAuth();
  const navigate = useNavigate();
  const search = Route.useSearch();
  const [role, setRole] = useState<AccountRole>(search.role ?? "family");
  const [form, setForm] = useState({ full_name: "", phone: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  if (ready && user && !busy && !done) return <Navigate to="/app" />;

  const roles = [
    {
      value: "family" as const,
      icon: Users,
      name: t("Family"),
      text: t("I need care for a relative"),
    },
    {
      value: "caregiver" as const,
      icon: Stethoscope,
      name: t("Caregiver"),
      text: t("I am a nurse or caregiver"),
    },
  ];
  const set = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }));

  return (
    <AuthShell
      title={t("Create an account")}
      intro={t("Choose how you will use Kinly, then tell us how to reach you.")}
    >
      <form
        className="grid gap-5"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError("");
          try {
            const tokens = await register({ ...form, role, language: lang });
            setDone(true);
            if (tokens.dev_verification_code) {
              toast.info(
                t("Demo verification code: {code}", { code: tokens.dev_verification_code }),
                { duration: 20_000 },
              );
            }
            await navigate({ to: role === "caregiver" ? "/app/profile" : "/app" });
          } catch (err) {
            setError(errorMessage(err, lang));
          } finally {
            setBusy(false);
          }
        }}
      >
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium">{t("Account type")}</legend>
          <div className="grid grid-cols-2 gap-3">
            {roles.map((option) => (
              <button
                key={option.value}
                type="button"
                aria-pressed={role === option.value}
                onClick={() => setRole(option.value)}
                className={cn(
                  "border p-4 text-start transition-colors",
                  role === option.value ? "border-primary bg-accent" : "hover:bg-muted",
                )}
              >
                <option.icon className="size-5 text-teal" />
                <span className="mt-2 block font-medium">{option.name}</span>
                <span className="block text-xs text-muted-foreground">{option.text}</span>
              </button>
            ))}
          </div>
        </fieldset>
        <Field label={t("Full name")}>
          <Input
            value={form.full_name}
            onChange={set("full_name")}
            autoComplete="name"
            required
            minLength={2}
          />
        </Field>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label={t("Phone")} hint="+201XXXXXXXXX">
            <Input
              value={form.phone}
              onChange={set("phone")}
              autoComplete="tel"
              required
              dir="ltr"
              inputMode="tel"
            />
          </Field>
          <Field label={t("Email")}>
            <Input
              type="email"
              value={form.email}
              onChange={set("email")}
              autoComplete="email"
              required
              dir="ltr"
            />
          </Field>
        </div>
        <Field label={t("Password")} hint={t("At least 8 characters, with a letter and a number.")}>
          <Input
            type="password"
            value={form.password}
            onChange={set("password")}
            autoComplete="new-password"
            required
            dir="ltr"
          />
        </Field>
        {error ? (
          <p role="alert" className="border border-destructive/40 bg-coral-soft px-3 py-2 text-sm">
            {error}
          </p>
        ) : null}
        <Button type="submit" variant="cta" size="lg" disabled={busy}>
          {busy ? t("Creating account…") : t("Create an account")}
        </Button>
      </form>
      <p className="mt-6 text-sm text-muted-foreground">
        {t("Already have an account?")}{" "}
        <Link to="/login" className="font-medium text-primary underline underline-offset-4">
          {t("Sign in")}
        </Link>
      </p>
    </AuthShell>
  );
}
