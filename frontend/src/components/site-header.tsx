import { Link } from "@tanstack/react-router";
import { Menu, X } from "lucide-react";
import { useEffect, useState } from "react";

import { LanguageToggle, Logo } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const SECTION_IDS = ["platform", "who", "how", "trust"];

/** True once the page has been scrolled away from the very top. */
function useScrolled(): boolean {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 24);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);
  return scrolled;
}

/** The section currently crossing the middle of the screen. */
function useActiveSection(): string | null {
  const [active, setActive] = useState<string | null>(null);
  useEffect(() => {
    const visible = new Set<string>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) visible.add(entry.target.id);
          else visible.delete(entry.target.id);
        }
        setActive(SECTION_IDS.find((id) => visible.has(id)) ?? null);
      },
      { rootMargin: "-45% 0px -50% 0px" },
    );
    for (const id of SECTION_IDS) {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, []);
  return active;
}

/** Replays the arrival animation on the section a header link points to. */
function playArrival(id: string): void {
  const section = document.getElementById(id);
  if (!section) return;
  section.classList.remove("kinly-arrive");
  requestAnimationFrame(() => {
    section.classList.add("kinly-arrive");
    section.addEventListener("animationend", () => section.classList.remove("kinly-arrive"), {
      once: true,
    });
  });
}

export function SiteHeader() {
  const { t } = useI18n();
  const scrolled = useScrolled();
  const active = useActiveSection();
  const [open, setOpen] = useState(false);
  const links: [string, string][] = [
    ["platform", t("Platform")],
    ["who", t("Who it's for")],
    ["how", t("How it works")],
    ["trust", t("Trust")],
  ];
  const go = (id: string) => {
    setOpen(false);
    playArrival(id);
  };

  return (
    <header
      className={cn(
        "kinly-site-header fixed inset-x-0 top-0 z-40 text-white",
        (scrolled || open) && "kinly-site-header--solid",
      )}
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-5 lg:gap-8 lg:px-8">
        <Link to="/" aria-label="Kinly" className="shrink-0">
          <Logo onDark className="h-7 sm:h-8" />
        </Link>
        <nav className="hidden items-center gap-7 lg:flex" aria-label={t("Sections")}>
          {links.map(([id, text]) => (
            <a
              key={id}
              href={`#${id}`}
              onClick={() => go(id)}
              aria-current={active === id ? "true" : undefined}
              className="kinly-nav-link text-[0.95rem] text-white/85 transition-colors hover:text-white"
            >
              {text}
            </a>
          ))}
        </nav>
        <div className="ms-auto flex items-center gap-1 sm:gap-3">
          <LanguageToggle className="text-white hover:bg-white/10 hover:text-white" />
          <Link
            to="/login"
            className="hidden px-2 text-sm text-white/85 transition-colors hover:text-white sm:block"
          >
            {t("Sign in")}
          </Link>
          <Button asChild variant="cta" className="hidden sm:inline-flex">
            <Link to="/register">{t("Get started")}</Link>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="text-white hover:bg-white/10 hover:text-white lg:hidden"
            aria-label={open ? t("Close menu") : t("Open menu")}
            aria-expanded={open}
            aria-controls="site-menu"
            onClick={() => setOpen(!open)}
          >
            {open ? <X /> : <Menu />}
          </Button>
        </div>
      </div>
      {open ? (
        <div
          id="site-menu"
          className="kinly-site-menu animate-in fade-in slide-in-from-top-2 border-t border-white/15 px-4 pt-2 pb-5 duration-200 sm:px-5 lg:hidden"
        >
          <nav aria-label={t("Sections")} className="flex flex-col">
            {links.map(([id, text]) => (
              <a
                key={id}
                href={`#${id}`}
                onClick={() => go(id)}
                aria-current={active === id ? "true" : undefined}
                className="border-b border-white/10 py-3.5 text-base text-white/90 aria-[current=true]:text-coral"
              >
                {text}
              </a>
            ))}
          </nav>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:hidden">
            <Button
              asChild
              variant="outline"
              className="border-white/40 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <Link to="/login">{t("Sign in")}</Link>
            </Button>
            <Button asChild variant="cta">
              <Link to="/register">{t("Get started")}</Link>
            </Button>
          </div>
        </div>
      ) : null}
    </header>
  );
}
