import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, Navigate, Outlet, useNavigate } from "@tanstack/react-router";
import {
  Bell,
  CalendarCheck,
  ClipboardList,
  FileHeart,
  History,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  ShieldCheck,
  TriangleAlert,
  UserRound,
  Users,
  type LucideIcon,
} from "lucide-react";

import { LanguageToggle, Logo } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type { Notification, Paginated } from "@/lib/types";

export const Route = createFileRoute("/app")({
  // The signed-in area reads the session saved in the browser, so it renders there only.
  ssr: false,
  head: () => ({ meta: [{ title: "Kinly" }, { name: "robots", content: "noindex" }] }),
  component: AppLayout,
});

type NavItem = {
  to:
    | "/app"
    | "/app/care-files"
    | "/app/requests"
    | "/app/caregivers"
    | "/app/bookings"
    | "/app/messages"
    | "/app/profile"
    | "/app/admin/verifications"
    | "/app/admin/reports"
    | "/app/admin/audit";
  text: string;
  icon: LucideIcon;
};

function AppLayout() {
  const { t } = useI18n();
  const { ready, user, logout } = useAuth();
  const navigate = useNavigate();

  const unread = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () =>
      api<Paginated<Notification>>("/notifications", { query: { unread_only: true, limit: 1 } }),
    enabled: Boolean(user),
    refetchInterval: 60_000,
  });

  if (!ready) return <div className="min-h-screen bg-background" aria-busy="true" />;
  if (!user) return <Navigate to="/login" />;

  const overview: NavItem = { to: "/app", text: t("Overview"), icon: LayoutDashboard };
  const messages: NavItem = { to: "/app/messages", text: t("Messages"), icon: MessageSquare };
  const bookings: NavItem = { to: "/app/bookings", text: t("Bookings"), icon: CalendarCheck };
  const careFiles: NavItem = { to: "/app/care-files", text: t("Care files"), icon: FileHeart };
  const nav: NavItem[] =
    user.role === "admin"
      ? [
          overview,
          { to: "/app/admin/verifications", text: t("Verifications"), icon: ShieldCheck },
          { to: "/app/admin/reports", text: t("Reports"), icon: TriangleAlert },
          { to: "/app/admin/audit", text: t("Audit log"), icon: History },
        ]
      : user.role === "caregiver"
        ? [
            overview,
            { to: "/app/requests", text: t("Open requests"), icon: ClipboardList },
            bookings,
            careFiles,
            messages,
            { to: "/app/profile", text: t("My profile"), icon: UserRound },
          ]
        : [
            overview,
            careFiles,
            { to: "/app/requests", text: t("Care requests"), icon: ClipboardList },
            { to: "/app/caregivers", text: t("Caregivers"), icon: Users },
            bookings,
            messages,
          ];
  const unreadCount = unread.data?.total ?? 0;

  return (
    <div className="kinly-app min-h-screen lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
      <aside className="kinly-app-sidebar bg-sidebar text-sidebar-foreground lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        <div className="flex h-16 items-center justify-between px-5">
          <Link to="/app" aria-label="Kinly">
            <Logo onDark className="h-7" />
          </Link>
          <span className="eyebrow text-[0.65rem] text-sidebar-foreground/60">
            {t(roleName(user.role))}
          </span>
        </div>
        <nav
          aria-label={t("Main")}
          className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-1 lg:flex-col lg:overflow-visible lg:pt-3"
        >
          {nav.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              activeOptions={{ exact: item.to === "/app" }}
              className="flex shrink-0 items-center gap-3 border-s-2 border-transparent px-3 py-2.5 text-sm whitespace-nowrap text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              activeProps={{
                className:
                  "border-sidebar-primary! bg-sidebar-accent text-sidebar-accent-foreground!",
              }}
            >
              <item.icon className="size-4 shrink-0" />
              {item.text}
            </Link>
          ))}
        </nav>
        <div className="hidden border-t border-sidebar-border p-4 text-xs text-sidebar-foreground/60 lg:block">
          {t("Decision support only. Not medical advice.")}
        </div>
      </aside>
      <div className="min-w-0">
        <header className="kinly-app-topbar sticky top-0 z-30 flex h-16 items-center gap-2 border-b px-5 lg:px-8">
          <p className="min-w-0 flex-1 truncate text-sm text-muted-foreground">{user.full_name}</p>
          <LanguageToggle />
          <Button asChild variant="ghost" size="icon" className="relative">
            <Link to="/app/notifications" aria-label={t("Notifications")}>
              <Bell />
              {unreadCount > 0 ? (
                <span className="absolute -end-0.5 -top-0.5 grid min-w-4 place-items-center bg-coral px-1 font-mono text-[0.6rem] leading-4 text-ink">
                  {unreadCount}
                </span>
              ) : null}
            </Link>
          </Button>
          <Button asChild variant="ghost" size="icon">
            <Link to="/app/account" aria-label={t("Account")}>
              <UserRound />
            </Link>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("Sign out")}
            onClick={async () => {
              await logout();
              await navigate({ to: "/login" });
            }}
          >
            <LogOut className="rtl:rotate-180" />
          </Button>
        </header>
        <main className="kinly-app-main mx-auto max-w-6xl px-5 py-8 lg:px-8 lg:py-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

function roleName(role: string): string {
  if (role === "admin") return "Administrator";
  return role === "caregiver" ? "Caregiver" : "Family";
}
