import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";

import { LanguageToggle, Logo } from "@/components/brand";
import { useI18n } from "@/lib/i18n";

export function AuthShell({
  title,
  intro,
  children,
}: {
  title: string;
  intro: string;
  children: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <div className="kinly-auth-shell grid min-h-screen lg:grid-cols-[minmax(0,1fr)_minmax(0,0.85fr)]">
      <div className="kinly-auth-form-pane flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <Link to="/" aria-label="Kinly">
            <Logo />
          </Link>
          <LanguageToggle />
        </div>
        <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-10">
          <h1 className="text-4xl font-medium">{title}</h1>
          <p className="mt-3 text-muted-foreground">{intro}</p>
          <div className="kinly-auth-card mt-8">{children}</div>
        </div>
      </div>
      <aside className="kinly-auth-aside relative hidden overflow-hidden bg-teal-deep p-14 text-primary-foreground lg:flex lg:flex-col lg:justify-end">
        <div className="absolute end-10 top-10 h-56 w-40 bg-dots opacity-60" aria-hidden="true" />
        <p className="eyebrow text-coral">{t("Trusted home care, continuous care records")}</p>
        <p className="mt-5 max-w-md text-3xl leading-snug font-medium">
          {t(
            "Each visit adds to a shared care history, so the next caregiver starts from the patient's current state.",
          )}
        </p>
        <p className="mt-8 max-w-md text-sm text-primary-foreground/75">
          {t(
            "Kinly supports decisions. It never gives medical advice, a diagnosis or an emergency response.",
          )}
        </p>
      </aside>
    </div>
  );
}
