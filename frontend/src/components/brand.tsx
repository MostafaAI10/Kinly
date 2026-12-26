import { Globe } from "lucide-react";

import logoOnDark from "@/assets/kinly-horizontal-on-dark.svg";
import logo from "@/assets/kinly-horizontal.svg";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function Logo({ onDark = false, className }: { onDark?: boolean; className?: string }) {
  return (
    <img src={onDark ? logoOnDark : logo} alt="Kinly" className={cn("h-8 w-auto", className)} />
  );
}

export function LanguageToggle({ className }: { className?: string }) {
  const { lang, setLang } = useI18n();
  return (
    <Button
      variant="ghost"
      size="sm"
      className={className}
      onClick={() => setLang(lang === "ar" ? "en" : "ar")}
      aria-label={lang === "ar" ? "Switch to English" : "التبديل إلى العربية"}
    >
      <Globe />
      {lang === "ar" ? "English" : "العربية"}
    </Button>
  );
}
