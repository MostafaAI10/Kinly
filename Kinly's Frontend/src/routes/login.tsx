import { createFileRoute, Link, Navigate, useNavigate } from "@tanstack/react-router";
import { useState } from "react";

import { AuthShell } from "@/components/auth-shell";
import { Field } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

export const Route = createFileRoute("/login")({
  head: () => ({
    meta: [
      { title: "Sign in — Kinly" },
      {
        name: "description",
        content: "Sign in to your Kinly family, caregiver or administrator account.",
      },
      { property: "og:title", content: "Sign in — Kinly" },
      {
        property: "og:description",
        content: "Sign in to your Kinly family, caregiver or administrator account.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: LoginPage,
});

function LoginPage() {
  const { t, lang } = useI18n();
  const { user, ready, login } = useAuth();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (ready && user) return <Navigate to="/app" />;

  return (
    <AuthShell title={t("Sign in")} intro={t("Use the email or phone number you registered with.")}>
      <form
        className="grid gap-5"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError("");
          try {
            await login(identifier.trim(), password);
            await navigate({ to: "/app" });
          } catch (err) {
            setError(errorMessage(err, lang));
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label={t("Email or phone")}>
          <Input
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            autoComplete="username"
            required
            dir="ltr"
          />
        </Field>
        <Field label={t("Password")}>
          <Input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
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
          {busy ? t("Signing in…") : t("Sign in")}
        </Button>
      </form>
      <p className="mt-6 text-sm text-muted-foreground">
        {t("New to Kinly?")}{" "}
        <Link to="/register" className="font-medium text-primary underline underline-offset-4">
          {t("Create an account")}
        </Link>
      </p>
    </AuthShell>
  );
}
