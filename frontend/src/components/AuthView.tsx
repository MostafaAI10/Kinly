import { useState } from "react";
import { ShieldCheck, FileHeart, Scale } from "lucide-react";
import { apiRequest, ApiError, saveSession, type StoredSession } from "../lib/api";
import { t } from "../lib/i18n";
import type { AuthTokenResponse, Lang } from "../types/api";
import { KinlyLogo } from "./KinlyMark";

const DEMO_ACCOUNTS = [
  { labelEn: "Family (Nasr City)", labelAr: "أسرة (مدينة نصر)", email: "family1@kinly.demo" },
  { labelEn: "Verified Nurse", labelAr: "ممرضة موثقة", email: "caregiver.verified1@kinly.demo" },
  { labelEn: "Pending Nurse", labelAr: "ممرض قيد التوثيق", email: "caregiver.pending@kinly.demo" },
  { labelEn: "Platform Admin", labelAr: "مدير المنصة", email: "admin@kinly.demo" },
];

interface Props {
  lang: Lang;
  onToggleLang: () => void;
  onAuthenticated: (session: StoredSession) => void;
}

export function AuthView({ lang, onToggleLang, onAuthenticated }: Props) {
  const copy = t(lang);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [identifier, setIdentifier] = useState("family1@kinly.demo");
  const [password, setPassword] = useState("KinlyDemo2026!");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("+2010");
  const [role, setRole] = useState<"family" | "caregiver">("family");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitAuth(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const data =
        mode === "login"
          ? await apiRequest<AuthTokenResponse>("/auth/login", {
              method: "POST",
              auth: false,
              lang,
              body: { identifier, password },
            })
          : await apiRequest<AuthTokenResponse>("/auth/register", {
              method: "POST",
              auth: false,
              lang,
              body: { role, full_name: fullName, email, phone, password, language: lang },
            });
      const session: StoredSession = {
        access_token: data.access_token,
        refresh_token: data.refresh_token,
        user: data.user,
      };
      saveSession(session);
      onAuthenticated(session);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    } finally {
      setLoading(false);
    }
  }

  async function quickDemoSignIn(demoEmail: string) {
    setError(null);
    setLoading(true);
    try {
      const data = await apiRequest<AuthTokenResponse>("/auth/login", {
        method: "POST",
        auth: false,
        lang,
        body: { identifier: demoEmail, password: "KinlyDemo2026!" },
      });
      const session: StoredSession = {
        access_token: data.access_token,
        refresh_token: data.refresh_token,
        user: data.user,
      };
      saveSession(session);
      onAuthenticated(session);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-kinly-border bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
          <KinlyLogo lang={lang} />
          <button
            type="button"
            onClick={onToggleLang}
            className="rounded-lg border border-kinly-border bg-kinly-porcelain px-3 py-1.5 text-sm font-medium text-kinly-ink hover:bg-kinly-pineSoft"
          >
            {lang === "ar" ? "English" : "العربية"}
          </button>
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-6xl flex-1 grid-cols-1 gap-10 px-4 py-10 sm:px-6 lg:grid-cols-12 lg:items-center">
        <section className="lg:col-span-7 space-y-6">
          <h1 className="text-3xl font-bold tracking-tight text-kinly-ink sm:text-4xl max-w-xl leading-snug">
            {copy.tagline}
          </h1>
          <p className="text-base text-kinly-slate max-w-xl leading-relaxed">{copy.heroLead}</p>

          <dl className="grid grid-cols-1 gap-4 pt-2 sm:grid-cols-3">
            <div className="border-t-2 border-kinly-pine pt-3">
              <dt className="flex items-center gap-2 text-sm font-semibold text-kinly-ink">
                <ShieldCheck className="h-4 w-4 text-kinly-pine" />
                {lang === "ar" ? "توثيق يدوي صارم" : "Manual ID verification"}
              </dt>
              <dd className="mt-1 text-sm text-kinly-slate">
                {lang === "ar"
                  ? "لا يظهر في البحث سوى مقدمي الرعاية الموثقين من الإدارة؛ الصور محفوظة في تخزين خاص."
                  : "Only admin-verified caregivers appear in search; ID documents stay in private storage."}
              </dd>
            </div>
            <div className="border-t-2 border-kinly-pine pt-3">
              <dt className="flex items-center gap-2 text-sm font-semibold text-kinly-ink">
                <FileHeart className="h-4 w-4 text-kinly-pine" />
                {lang === "ar" ? "سجل رعاية محكوم بالوقت" : "Time-limited care record"}
              </dt>
              <dd className="mt-1 text-sm text-kinly-slate">
                {lang === "ar"
                  ? "تبدأ الصلاحية عند موعد الحجز وتنتهي تلقائيًا عند إتمامه مع ملخص تسليم موثق بالمصادر."
                  : "Access begins on the booking date, auto-expires on completion, and powers grounded handoffs."}
              </dd>
            </div>
            <div className="border-t-2 border-kinly-coral pt-3">
              <dt className="flex items-center gap-2 text-sm font-semibold text-kinly-ink">
                <Scale className="h-4 w-4 text-kinly-coral" />
                {lang === "ar" ? "استرشاد عادل للأجر" : "Transparent fee guidance"}
              </dt>
              <dd className="mt-1 text-sm text-kinly-slate">
                {lang === "ar"
                  ? "تقدير استرشادي بالجنيه المصري مع شرح واضح للعوامل المؤثرة دون إلزام."
                  : "Quantile EGP range with SHAP drivers and explicit assumptions; people always decide."}
              </dd>
            </div>
          </dl>

          <p className="rounded-lg border border-kinly-border bg-white px-4 py-3 text-xs text-kinly-slate">
            {copy.syntheticBanner}
          </p>
        </section>

        <section className="lg:col-span-5">
          <div className="rounded-2xl border border-kinly-border bg-white p-6">
            <div className="mb-5 flex gap-2 border-b border-kinly-border pb-3">
              <button
                type="button"
                onClick={() => setMode("login")}
                className={`flex-1 rounded-lg py-2 text-sm font-semibold ${
                  mode === "login"
                    ? "bg-kinly-pine text-white"
                    : "text-kinly-slate hover:bg-kinly-porcelain"
                }`}
              >
                {copy.signIn}
              </button>
              <button
                type="button"
                onClick={() => setMode("register")}
                className={`flex-1 rounded-lg py-2 text-sm font-semibold ${
                  mode === "register"
                    ? "bg-kinly-pine text-white"
                    : "text-kinly-slate hover:bg-kinly-porcelain"
                }`}
              >
                {copy.createAccount}
              </button>
            </div>

            {error && (
              <div
                role="alert"
                className="mb-4 rounded-lg border border-kinly-coral/30 bg-kinly-coralSoft px-3.5 py-2.5 text-sm text-kinly-coral"
              >
                {error}
              </div>
            )}

            <form onSubmit={submitAuth} className="space-y-3.5">
              {mode === "register" ? (
                <>
                  <div>
                    <label className="block text-sm font-medium text-kinly-ink mb-1">{copy.accountType}</label>
                    <div className="grid grid-cols-2 gap-2">
                      {(["family", "caregiver"] as const).map((r) => (
                        <button
                          key={r}
                          type="button"
                          onClick={() => setRole(r)}
                          className={`rounded-lg border px-3 py-2 text-sm font-medium ${
                            role === r
                              ? "border-kinly-pine bg-kinly-pineSoft text-kinly-pineDeep"
                              : "border-kinly-border text-kinly-slate"
                          }`}
                        >
                          {r === "family" ? copy.familyRole : copy.caregiverRole}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-kinly-ink mb-1">{copy.fullName}</label>
                    <input
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-kinly-ink mb-1">{copy.email}</label>
                    <input
                      required
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-kinly-ink mb-1">{copy.phone}</label>
                    <input
                      required
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm"
                    />
                  </div>
                </>
              ) : (
                <div>
                  <label className="block text-sm font-medium text-kinly-ink mb-1">{copy.emailOrPhone}</label>
                  <input
                    required
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm"
                  />
                </div>
              )}

              <div>
                <label className="block text-sm font-medium text-kinly-ink mb-1">{copy.password}</label>
                <input
                  required
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-lg bg-kinly-pine py-2.5 text-sm font-semibold text-white hover:bg-kinly-pineDeep disabled:opacity-60"
              >
                {loading ? "..." : mode === "login" ? copy.signIn : copy.createAccount}
              </button>
            </form>

            <div className="mt-5 border-t border-kinly-border pt-4">
              <p className="mb-2 text-xs font-medium text-kinly-slate">{copy.demoShortcuts}</p>
              <div className="grid grid-cols-2 gap-2">
                {DEMO_ACCOUNTS.map((demo) => (
                  <button
                    key={demo.email}
                    type="button"
                    disabled={loading}
                    onClick={() => quickDemoSignIn(demo.email)}
                    className="rounded-lg border border-kinly-border bg-kinly-porcelain px-2.5 py-2 text-start text-xs font-medium text-kinly-ink hover:border-kinly-pine hover:bg-kinly-pineSoft"
                  >
                    {lang === "ar" ? demo.labelAr : demo.labelEn}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
