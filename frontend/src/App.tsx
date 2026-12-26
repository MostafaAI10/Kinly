import { useEffect, useState } from "react";
import { Bell, LogOut } from "lucide-react";
import { apiRequest, loadSession, saveSession, type StoredSession } from "./lib/api";
import { t } from "./lib/i18n";
import type { Lang, NotificationItem } from "./types/api";
import { KinlyLogo } from "./components/KinlyMark";
import { AuthView } from "./components/AuthView";
import { FamilyWorkspace } from "./components/FamilyWorkspace";
import { CaregiverWorkspace } from "./components/CaregiverWorkspace";
import { AdminWorkspace } from "./components/AdminWorkspace";

export function App() {
  const [session, setSession] = useState<StoredSession | null>(() => loadSession());
  const [lang, setLang] = useState<Lang>(() => {
    const stored = loadSession();
    return stored?.user.language === "en" ? "en" : "ar";
  });
  const [activeTab, setActiveTab] = useState<string>("");
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);

  const copy = t(lang);

  // Synchronize HTML dir/lang for genuine Arabic RTL & English LTR mirroring
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  useEffect(() => {
    if (!session) return;
    if (session.user.role === "family") setActiveTab("care_files");
    else if (session.user.role === "caregiver") setActiveTab("profile");
    else setActiveTab("verifications");

    apiRequest<{ items: NotificationItem[] }>("/notifications?limit=20", { lang })
      .then((res) => setNotifications(res.items))
      .catch(() => {});
  }, [session?.user.id]);

  function toggleLang() {
    setLang((prev) => (prev === "ar" ? "en" : "ar"));
  }

  async function handleLogout() {
    try {
      await apiRequest("/auth/logout", {
        method: "POST",
        lang,
        body: { refresh_token: session?.refresh_token },
      });
    } catch {
      /* ignore */
    }
    saveSession(null);
    setSession(null);
  }

  async function markAllNotificationsRead() {
    try {
      await apiRequest("/notifications/read-all", { method: "POST", lang });
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      /* ignore */
    }
  }

  if (!session) {
    return (
      <AuthView
        lang={lang}
        onToggleLang={toggleLang}
        onAuthenticated={(s) => {
          setSession(s);
          setLang(s.user.language === "en" ? "en" : "ar");
        }}
      />
    );
  }

  const tabs =
    session.user.role === "family"
      ? [
          { id: "care_files", label: copy.careFiles },
          { id: "requests", label: copy.requestsAndAi },
          { id: "bookings", label: copy.bookings },
          { id: "directory", label: copy.directory },
          { id: "messages", label: copy.messages },
        ]
      : session.user.role === "caregiver"
        ? [
            { id: "profile", label: copy.myProfile },
            { id: "requests", label: copy.openRequests },
            { id: "bookings", label: copy.bookings },
            { id: "messages", label: copy.messages },
          ]
        : [
            { id: "verifications", label: copy.verifications },
            { id: "monitoring", label: copy.monitoring },
            { id: "audit", label: copy.auditLogs },
          ];

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-20 border-b border-kinly-border bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <KinlyLogo lang={lang} />

          <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-1">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
                  activeTab === tab.id
                    ? "bg-kinly-pineSoft text-kinly-pineDeep font-semibold"
                    : "text-kinly-slate hover:bg-kinly-porcelain hover:text-kinly-ink"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleLang}
              className="rounded-lg border border-kinly-border bg-kinly-porcelain px-2.5 py-1.5 text-xs font-semibold text-kinly-ink hover:bg-kinly-pineSoft"
            >
              {lang === "ar" ? "EN" : "العربية"}
            </button>

            <div className="relative">
              <button
                type="button"
                aria-label={copy.notifications}
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-lg border border-kinly-border p-1.5 text-kinly-ink hover:bg-kinly-porcelain"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -end-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-kinly-coral px-1 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute end-0 mt-2 w-80 rounded-xl border border-kinly-border bg-white p-3 shadow-lg z-30">
                  <div className="mb-2 flex items-center justify-between border-b border-kinly-border pb-2">
                    <span className="text-xs font-semibold text-kinly-ink">{copy.notifications}</span>
                    <button type="button" onClick={markAllNotificationsRead} className="text-xs text-kinly-pine hover:underline">
                      {copy.markAllRead}
                    </button>
                  </div>
                  <div className="max-h-64 space-y-2 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="text-xs text-kinly-slate">{copy.noNotifications}</p>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          className={`rounded-lg p-2 text-xs ${n.is_read ? "bg-white" : "bg-kinly-pineSoft/60"}`}
                        >
                          <div className="font-semibold text-kinly-ink">{lang === "ar" ? n.title_ar : n.title_en}</div>
                          <div className="text-kinly-slate">{lang === "ar" ? n.body_ar : n.body_en}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="hidden sm:block text-end text-xs leading-tight px-1">
              <div className="font-semibold text-kinly-ink">{session.user.full_name}</div>
              <div className="text-kinly-slate">{session.user.role}</div>
            </div>

            <button
              type="button"
              onClick={handleLogout}
              title={copy.signOut}
              className="rounded-lg border border-kinly-border p-1.5 text-kinly-slate hover:border-kinly-coral hover:text-kinly-coral"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        {session.user.role === "family" && (
          <FamilyWorkspace lang={lang} user={session.user} activeTab={activeTab} />
        )}
        {session.user.role === "caregiver" && (
          <CaregiverWorkspace lang={lang} user={session.user} activeTab={activeTab} />
        )}
        {session.user.role === "admin" && <AdminWorkspace lang={lang} activeTab={activeTab} />}
      </main>

      <footer className="border-t border-kinly-border bg-white py-3 text-center text-xs text-kinly-slate">
        {copy.syntheticBanner}
      </footer>
    </div>
  );
}
