import { createFileRoute, Link } from "@tanstack/react-router";
import {
  ArrowRight,
  BadgeCheck,
  ClipboardList,
  FileHeart,
  HandCoins,
  Languages,
  Lock,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  UserCheck,
  Users,
} from "lucide-react";

import ogImage from "@/assets/kinly-og.png.asset.json";
import { Logo } from "@/components/brand";
import { SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";

const TITLE = "Kinly — Trusted home care, continuous care records";
const DESCRIPTION =
  "Kinly connects families in Egypt with verified nurses and caregivers, with ranked matches, fair-rate guidance and a shared care history.";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: TITLE },
      { name: "description", content: DESCRIPTION },
      { property: "og:title", content: TITLE },
      { property: "og:description", content: DESCRIPTION },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
      ...(ogImage.url.startsWith("https://")
        ? [
            { property: "og:image", content: ogImage.url },
            { name: "twitter:image", content: ogImage.url },
          ]
        : []),
    ],
  }),
  component: Landing,
});

function Landing() {
  return (
    <div className="kinly-home relative isolate min-h-screen text-white">
      <Backdrop />
      <SiteHeader />
      <main>
        <Hero />
        <Platform />
        <Audience />
        <HowItWorks />
        <Trust />
        <CallToAction />
      </main>
      <SiteFooter />
    </div>
  );
}

function Backdrop() {
  const { t } = useI18n();
  return (
    <div className="kinly-backdrop">
      <img
        src="/images/kinly-home-hero.webp"
        alt={t("An older woman enjoying a peaceful moment in the sunlight")}
        className="kinly-editorial-photo h-full w-full object-cover"
        fetchPriority="high"
      />
    </div>
  );
}

function Hero() {
  const { t } = useI18n();
  return (
    <section className="kinly-editorial-hero relative isolate min-h-[760px] overflow-hidden text-white sm:min-h-[820px]">
      <div className="kinly-editorial-shade absolute inset-0" aria-hidden="true" />
      <div className="relative z-10 mx-auto flex min-h-[760px] max-w-[1600px] flex-col px-5 pb-7 pt-28 sm:min-h-[820px] sm:px-8 sm:pb-9 sm:pt-32 lg:px-12">
        <div className="max-w-[440px]">
          <p className="eyebrow mb-5 inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/10 px-4 py-2 text-white/90 backdrop-blur-xl">
            <ShieldCheck className="size-4 text-coral" />
            {t("Trusted home care in Egypt")}
          </p>
          <h1 className="max-w-[430px] text-3xl leading-[1.12] font-medium tracking-tight text-white sm:text-4xl">
            {t("Care that sees the whole person.")}
          </h1>
          <p className="mt-4 max-w-[390px] text-sm leading-relaxed text-white/80 sm:text-base">
            {t("Connect with verified caregivers and keep every visit, update and handoff in one shared care story.")}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button asChild variant="cta" size="lg" className="rounded-full px-6 shadow-lg shadow-black/20">
              <Link to="/register" search={{ role: "family" }}>
                {t("Find a caregiver")} <ArrowRight className="rtl:rotate-180" />
              </Link>
            </Button>
            <Button asChild variant="outline" size="lg" className="rounded-full border-white/45 bg-white/10 px-6 text-white backdrop-blur-md hover:bg-white/20 hover:text-white">
              <Link to="/register" search={{ role: "caregiver" }}>
                {t("Join as a caregiver")}
              </Link>
            </Button>
          </div>
        </div>
        <div className="mt-auto pt-20">
          <h2 className="kinly-editorial-title max-w-[1200px] text-[clamp(3.5rem,10.7vw,10rem)] leading-[0.84] font-medium tracking-[-0.075em] text-white">
            {t("Care, connected.")}
          </h2>
          <div className="mt-7 flex flex-col gap-4 border-t border-white/30 pt-4 text-xs text-white/80 sm:flex-row sm:items-center sm:justify-between sm:text-sm">
            <span className="inline-flex items-center gap-2"><BadgeCheck className="size-4 text-coral" />{t("Verified professionals")}</span>
            <span className="inline-flex items-center gap-2"><Lock className="size-4 text-coral" />{t("Private care records")}</span>
            <span>{t("Every visit. One continuous story.")}</span>
          </div>
        </div>
      </div>
    </section>
  );
}
function Platform() {
  const { t } = useI18n();
  const pillars = [
    t("Verified caregivers"),
    t("Shared care history"),
    t("Fair-rate guidance"),
    t("Arabic and English"),
  ];
  const features = [
    {
      icon: UserCheck,
      name: t("Caregiver matching and ranking"),
      text: t(
        "Each caregiver is scored for each request on skills, distance, availability, experience and language, and every suggestion comes with its reasons.",
      ),
    },
    {
      icon: FileHeart,
      name: t("Care-history handoff summary"),
      text: t(
        "Scattered visit notes in Arabic or English become a structured handoff. Every statement links to its source note and says 'not recorded' instead of guessing.",
      ),
    },
    {
      icon: HandCoins,
      name: t("Fee recommendation"),
      text: t(
        "A suggested fair rate range for each request, with a clear signal showing whether an offer is below, within or above it.",
      ),
    },
  ];
  return (
    <section id="platform" className="kinly-glass-band scroll-mt-16">
      <div className="border-b border-white/15">
        <div className="mx-auto flex max-w-7xl flex-col gap-6 px-5 py-9 md:flex-row md:items-center lg:px-8">
          <p className="eyebrow shrink-0 md:w-52 md:border-e md:border-white/25 md:pe-8">
            {t("Built around the care record")}
          </p>
          <ul className="grid flex-1 grid-cols-2 gap-x-8 gap-y-4 text-base font-medium sm:text-lg md:grid-cols-4">
            {pillars.map((pillar) => (
              <li key={pillar}>{pillar}</li>
            ))}
          </ul>
        </div>
      </div>
      <div className="mx-auto max-w-7xl px-5 py-14 sm:py-20 lg:px-8">
        <div className="mx-auto max-w-2xl text-center">
          <p className="eyebrow text-coral">{t("The Kinly care platform")}</p>
          <h2 className="mt-5 text-3xl leading-tight font-medium sm:text-4xl">
            {t("Find the right caregiver, agree a fair rate and keep the care story in one place")}
          </h2>
        </div>
        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((feature) => (
            <article key={feature.name} className="kinly-glass-card p-6 sm:p-8 sm:last:col-span-2 lg:last:col-span-1">
              <feature.icon className="size-7 text-coral" />
              <h3 className="mt-6 text-xl font-medium">{feature.name}</h3>
              <p className="mt-3 leading-relaxed text-white/80">{feature.text}</p>
            </article>
          ))}
        </div>
        <p className="mx-auto mt-8 flex max-w-3xl items-start justify-center gap-2 text-center text-sm text-white/75">
          <Sparkles className="mt-0.5 size-4 shrink-0 text-coral" />
          {t(
            "Every AI output is a suggestion. People make the decisions, and Kinly never gives medical advice or a diagnosis.",
          )}
        </p>
      </div>
    </section>
  );
}

function Audience() {
  const { t } = useI18n();
  const groups = [
    {
      icon: Users,
      who: t("For families"),
      title: t("Verified help you can compare"),
      points: [
        t("Verified caregivers only, reviewed by an administrator"),
        t("Ranked suggestions with the reasons behind them"),
        t("A fair-rate reference before you accept an offer"),
        t("One place to follow the care story"),
      ],
    },
    {
      icon: Stethoscope,
      who: t("For caregivers"),
      title: t("A professional profile and relevant work"),
      points: [
        t("A profile that shows your experience and past cases"),
        t("Requests that match your skills, area and schedule"),
        t("Pricing guidance when you make an offer"),
        t("A clear picture of the patient on day one"),
      ],
    },
    {
      icon: FileHeart,
      who: t("For the patient"),
      title: t("Continuity across visits and caregivers"),
      points: [
        t("Routines, language and comfort notes shape the match"),
        t("Medication changes stay visible to whoever comes next"),
        t("Information is shared only with people the family authorises"),
        t("No account needed"),
      ],
    },
  ];
  return (
    <section id="who" className="kinly-glass-band kinly-glass-band--soft scroll-mt-16">
      <div className="mx-auto max-w-7xl px-5 py-14 sm:py-20 lg:px-8">
        <p className="eyebrow text-coral">{t("Who it's for")}</p>
        <h2 className="mt-4 max-w-3xl text-3xl leading-tight font-medium sm:text-4xl">
          {t("A two-sided marketplace with the care record at its centre")}
        </h2>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {groups.map((group) => (
            <article key={group.who} className="kinly-glass-card p-6 sm:p-8 sm:last:col-span-2 lg:last:col-span-1">
              <group.icon className="size-7 text-coral" />
              <p className="eyebrow mt-6 text-coral">{group.who}</p>
              <h3 className="mt-2 text-xl font-medium">{group.title}</h3>
              <ul className="mt-5 space-y-3 text-[0.95rem] text-white/80">
                {group.points.map((point) => (
                  <li key={point} className="flex gap-2.5">
                    <span className="mt-2 size-1.5 shrink-0 bg-coral" aria-hidden="true" />
                    {point}
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

function HowItWorks() {
  const { t } = useI18n();
  const steps = [
    [
      t("Create a care file"),
      t(
        "The family records the patient's needs, medications, routines and location, and confirms consent to share them.",
      ),
    ],
    [
      t("Post a care request"),
      t(
        "Choose days, shift, required skills and a budget. Kinly suggests ranked caregivers and a fair rate range.",
      ),
    ],
    [
      t("Compare offers and book"),
      t(
        "Verified caregivers send offers. Accepting one creates the booking, a chat and time-limited access to the care file.",
      ),
    ],
    [
      t("Log every visit"),
      t(
        "The caregiver records tasks, observations, medication given and vitals. Each visit adds to the care history.",
      ),
    ],
    [
      t("Hand over without gaps"),
      t(
        "At a shift change, the next caregiver reads a handoff summary grounded in the logged notes.",
      ),
    ],
  ];
  return (
    <section id="how" className="kinly-glass-band kinly-glass-band--deep scroll-mt-16">
      <div className="mx-auto max-w-7xl px-5 py-14 sm:py-20 lg:px-8">
        <p className="eyebrow text-coral">{t("How it works")}</p>
        <h2 className="mt-4 max-w-3xl text-3xl leading-tight font-medium sm:text-4xl">
          {t("From the first request to the next caregiver's first day")}
        </h2>
        <ol className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {steps.map(([title, text], index) => (
            <li key={title} className="min-w-0">
              <details className="kinly-glass-card group h-full p-5" open={index === 0}>
                <summary className="flex cursor-pointer list-none flex-col">
                  <span className="font-mono text-sm text-coral">0{index + 1}</span>
                  <span className="mt-4 flex items-center justify-between gap-2 text-lg font-medium">
                    {title}
                    <span className="kinly-step-plus grid size-7 shrink-0 place-items-center rounded-full text-white transition-transform group-open:rotate-45">+</span>
                  </span>
                </summary>
                <p className="mt-3 border-t border-white/15 pt-3 text-sm leading-relaxed text-white/75">{text}</p>
              </details>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Trust() {
  const { t } = useI18n();
  const principles = [
    {
      icon: Lock,
      name: t("Privacy by design"),
      text: t(
        "Health details are visible only to the family and to caregivers they authorise, for a limited time.",
      ),
    },
    {
      icon: ShieldCheck,
      name: t("Decision support, not diagnosis"),
      text: t("The system never gives medical advice, a diagnosis or an emergency response."),
    },
    {
      icon: ClipboardList,
      name: t("Human in the loop"),
      text: t(
        "Rankings, rate ranges and summaries are suggestions that people check and decide on.",
      ),
    },
    {
      icon: Languages,
      name: t("Bilingual"),
      text: t("Arabic, right to left, and English across the interface and the visit notes."),
    },
  ];
  return (
    <section id="trust" className="kinly-glass-band kinly-glass-band--soft kinly-trust-section relative isolate scroll-mt-16 overflow-hidden">
      <div className="kinly-trust-art" aria-hidden="true">
        <img
          src="/images/kinly-verification-team.webp"
          alt=""
          loading="lazy"
          className="kinly-trust-team"
        />
      </div>
      <div className="kinly-trust-content relative z-10 mx-auto grid max-w-7xl gap-8 px-5 py-16 lg:px-8">
        <div className="kinly-trust-copy">
          <p className="eyebrow text-coral">{t("Trust")}</p>
          <h2 className="mt-4 text-3xl leading-tight font-medium sm:text-4xl">
            {t("Verification you can see, limits we state openly")}
          </h2>
          <p className="mt-5 leading-relaxed text-white/85">
            {t(
              "Caregivers upload their Egyptian Nursing Syndicate ID and National ID. An administrator reviews them against the profile, and only approved caregivers appear in search. Families see the Verified badge, never the documents.",
            )}
          </p>
        </div>
        <div className="kinly-trust-principles grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {principles.map((principle) => (
            <article key={principle.name} className="kinly-glass-card p-6 sm:p-7">
              <principle.icon className="size-6 text-coral" />
              <h3 className="mt-5 text-lg font-medium">{principle.name}</h3>
              <p className="mt-2 text-sm leading-relaxed text-white/75">{principle.text}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

function CallToAction() {
  const { t } = useI18n();
  return (
    <section className="kinly-glass-band kinly-glass-band--deep">
      <div className="mx-auto flex max-w-7xl flex-col items-start gap-8 px-5 py-14 sm:py-16 md:flex-row md:items-center md:justify-between lg:px-8">
        <h2 className="max-w-2xl text-3xl leading-tight font-medium sm:text-4xl">
          {t("Start with a care file. The next caregiver will thank you.")}
        </h2>
        <div className="flex flex-wrap gap-3 sm:gap-4">
          <Button asChild variant="cta" size="lg">
            <Link to="/register">
              {t("Create an account")} <ArrowRight className="rtl:rotate-180" />
            </Link>
          </Button>
          <Button
            asChild
            variant="outline"
            size="lg"
            className="border-white/40 bg-transparent hover:bg-white/10 hover:text-white"
          >
            <Link to="/login">{t("Sign in")}</Link>
          </Button>
        </div>
      </div>
    </section>
  );
}

function SiteFooter() {
  const { t } = useI18n();
  return (
    <footer className="kinly-glass-band kinly-glass-band--deep text-white/75">
      <div className="mx-auto max-w-7xl px-5 py-10 lg:px-8">
        <Logo onDark />
        <p className="mt-4 text-sm">{t("Trusted home care, continuous care records.")}</p>
      </div>
    </footer>
  );
}
