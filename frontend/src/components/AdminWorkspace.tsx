import { useEffect, useState } from "react";
import { ShieldCheck, Activity, FileSearch, Eye } from "lucide-react";
import { apiRequest, ApiError } from "../lib/api";
import { t } from "../lib/i18n";
import type { AdminVerificationSubmission, Lang } from "../types/api";
import { StatusPill } from "./KinlyMark";

interface Props {
  lang: Lang;
  activeTab: string;
}

interface PlatformStats {
  users_by_role: Record<string, number>;
  caregivers_by_verification_status: Record<string, number>;
  requests_by_status: Record<string, number>;
  bookings_by_status: Record<string, number>;
  total_visits_logged: number;
  average_platform_rating: number | null;
  open_moderation_reports: number;
}

interface MLMonitoring {
  features: Record<
    string,
    {
      total_invocations: number;
      external_learned_count: number;
      external_rule_fallback_count: number;
      baseline_fallback_count: number;
      latency_ms_p50: number | null;
      latency_ms_p95: number | null;
      validation_failure_count: number;
      fallback_rate: number;
      error_rate: number;
    }
  >;
}

interface AuditEntry {
  id: string;
  actor_role?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  outcome: string;
  created_at: string;
}

export function AdminWorkspace({ lang, activeTab }: Props) {
  const copy = t(lang);
  const [submissions, setSubmissions] = useState<AdminVerificationSubmission[]>([]);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [signedPreview, setSignedPreview] = useState<{ url: string; ttl: number } | null>(null);
  const [stats, setStats] = useState<PlatformStats | null>(null);
  const [mlMon, setMlMon] = useState<MLMonitoring | null>(null);
  const [audits, setAudits] = useState<AuditEntry[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    setError(null);
    try {
      const [subs, st, ml, au] = await Promise.all([
        apiRequest<AdminVerificationSubmission[]>("/admin/verifications?status=all", { lang }),
        apiRequest<PlatformStats>("/admin/stats", { lang }),
        apiRequest<MLMonitoring>("/admin/ml-monitoring", { lang }),
        apiRequest<{ items: AuditEntry[] }>("/admin/audit-logs?limit=40", { lang }),
      ]);
      setSubmissions(subs);
      setStats(st);
      setMlMon(ml);
      setAudits(au.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleSignedUrl(docId: string) {
    setError(null);
    try {
      const res = await apiRequest<{ signed_url: string; expires_in_seconds: number }>(
        `/admin/verifications/documents/${docId}/signed-url`,
        { lang }
      );
      setSignedPreview({ url: res.signed_url, ttl: res.expires_in_seconds });
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleDecision(caregiverId: string, decision: "approve" | "reject" | "resubmit") {
    setError(null);
    try {
      await apiRequest(`/admin/verifications/${caregiverId}/decision`, {
        method: "POST",
        lang,
        body: { decision, reason: reasons[caregiverId] || undefined },
      });
      setSignedPreview(null);
      setNotice(
        lang === "ar"
          ? `تم تنفيذ قرار التوثيق (${decision}).`
          : `Verification decision (${decision}) recorded.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  return (
    <div className="space-y-5">
      {error && (
        <div role="alert" className="rounded-xl border border-kinly-coral/30 bg-kinly-coralSoft px-4 py-3 text-sm text-kinly-coral">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-kinly-pine/25 bg-kinly-pineSoft px-4 py-3 text-sm text-kinly-pineDeep">
          {notice}
        </div>
      )}

      {activeTab === "verifications" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-kinly-border bg-white p-5">
            <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold text-kinly-ink">
              <ShieldCheck className="h-5 w-5 text-kinly-pine" />
              {copy.verifications}
            </h2>
            {signedPreview && (
              <div className="mb-4 rounded-xl border border-kinly-pine/30 bg-kinly-porcelain p-4 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-kinly-pineDeep">
                    Private presigned preview (expires in {signedPreview.ttl}s)
                  </span>
                  <button type="button" onClick={() => setSignedPreview(null)} className="text-kinly-slate underline">
                    Close
                  </button>
                </div>
                <img src={signedPreview.url} alt="Verification document preview" className="max-h-60 rounded border border-kinly-border" />
              </div>
            )}

            <div className="space-y-3">
              {submissions.map((s) => (
                <div key={s.caregiver_id} className="rounded-xl border border-kinly-border p-4 text-sm space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-semibold text-kinly-ink">{s.full_name}</span>
                      <span className="ms-2 text-xs text-kinly-slate">{s.email} · {s.area}, {s.governorate} · {s.experience_years}y</span>
                    </div>
                    <StatusPill status={s.verification_status} />
                  </div>

                  {s.documents.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {s.documents.map((d) => (
                        <button
                          key={d.id}
                          type="button"
                          disabled={Boolean(d.purged_at)}
                          onClick={() => handleSignedUrl(d.id)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-kinly-border bg-kinly-porcelain px-3 py-1.5 text-xs font-medium text-kinly-ink hover:border-kinly-pine disabled:opacity-50"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          {d.document_type} {d.purged_at ? "(purged)" : ""}
                        </button>
                      ))}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    <input
                      placeholder={copy.decisionReason}
                      value={reasons[s.caregiver_id] || ""}
                      onChange={(e) => setReasons({ ...reasons, [s.caregiver_id]: e.target.value })}
                      className="flex-1 min-w-[200px] rounded-lg border border-kinly-border px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => handleDecision(s.caregiver_id, "approve")}
                      className="rounded-lg bg-kinly-pine px-3 py-1.5 text-xs font-semibold text-white"
                    >
                      {copy.approve}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDecision(s.caregiver_id, "resubmit")}
                      className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900"
                    >
                      {copy.requestResubmit}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDecision(s.caregiver_id, "reject")}
                      className="rounded-lg border border-kinly-coral/40 bg-kinly-coralSoft px-3 py-1.5 text-xs font-semibold text-kinly-coral"
                    >
                      {copy.reject}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === "monitoring" && (
        <div className="space-y-5">
          <div className="rounded-xl border border-kinly-border bg-white p-5">
            <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold text-kinly-ink">
              <Activity className="h-5 w-5 text-kinly-pine" />
              {copy.monitoring}
            </h2>
            <p className="mb-4 text-xs text-kinly-slate">
              {lang === "ar"
                ? "إحصاءات مجمّعة فقط — يمتنع وصول مدير المنصة افتراضيًا إلى ملفات الرعاية وملاحظات الزيارات (القسم ٤.٥)."
                : "Aggregate telemetry only — administrators have zero default access to patient care files or visit notes (Section 4.5)."}
            </p>
            {stats && (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-kinly-border bg-kinly-porcelain p-3">
                  <div className="text-xs text-kinly-slate">Visits logged</div>
                  <div className="text-2xl font-bold tabular-nums text-kinly-ink">{stats.total_visits_logged}</div>
                </div>
                <div className="rounded-lg border border-kinly-border bg-kinly-porcelain p-3">
                  <div className="text-xs text-kinly-slate">Verified caregivers</div>
                  <div className="text-2xl font-bold tabular-nums text-kinly-pine">
                    {stats.caregivers_by_verification_status.verified || 0}
                  </div>
                </div>
                <div className="rounded-lg border border-kinly-border bg-kinly-porcelain p-3">
                  <div className="text-xs text-kinly-slate">Average rating</div>
                  <div className="text-2xl font-bold tabular-nums text-kinly-ink">
                    {stats.average_platform_rating ?? "—"}
                  </div>
                </div>
                <div className="rounded-lg border border-kinly-border bg-kinly-porcelain p-3">
                  <div className="text-xs text-kinly-slate">Open reports</div>
                  <div className="text-2xl font-bold tabular-nums text-kinly-coral">
                    {stats.open_moderation_reports}
                  </div>
                </div>
              </div>
            )}
          </div>

          {mlMon && (
            <div className="rounded-xl border border-kinly-border bg-white p-5">
              <h3 className="mb-3 text-base font-semibold text-kinly-ink">ML &amp; AI Service Execution Paths</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-start text-sm tabular-nums">
                  <thead className="border-b border-kinly-border text-xs text-kinly-slate">
                    <tr>
                      <th className="py-2 text-start">Feature</th>
                      <th className="py-2 text-start">Total</th>
                      <th className="py-2 text-start">Learned model</th>
                      <th className="py-2 text-start">Service rule fallback</th>
                      <th className="py-2 text-start">App baseline</th>
                      <th className="py-2 text-start">p50 / p95 ms</th>
                      <th className="py-2 text-start">Val failures</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-kinly-border">
                    {Object.entries(mlMon.features).map(([feat, m]) => (
                      <tr key={feat}>
                        <td className="py-2.5 font-semibold text-kinly-ink">{feat}</td>
                        <td className="py-2.5">{m.total_invocations}</td>
                        <td className="py-2.5 text-kinly-pine font-semibold">{m.external_learned_count}</td>
                        <td className="py-2.5 text-amber-700">{m.external_rule_fallback_count}</td>
                        <td className="py-2.5 text-kinly-slate">{m.baseline_fallback_count}</td>
                        <td className="py-2.5">{m.latency_ms_p50 ?? "—"} / {m.latency_ms_p95 ?? "—"}</td>
                        <td className="py-2.5">{m.validation_failure_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === "audit" && (
        <div className="rounded-xl border border-kinly-border bg-white p-5">
          <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold text-kinly-ink">
            <FileSearch className="h-5 w-5 text-kinly-pine" />
            {copy.auditLogs}
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-start text-xs">
              <thead className="border-b border-kinly-border text-kinly-slate">
                <tr>
                  <th className="py-2 text-start">Time</th>
                  <th className="py-2 text-start">Role</th>
                  <th className="py-2 text-start">Action</th>
                  <th className="py-2 text-start">Resource</th>
                  <th className="py-2 text-start">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-kinly-border">
                {audits.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2 text-kinly-slate">{new Date(a.created_at).toLocaleString()}</td>
                    <td className="py-2">{a.actor_role || "—"}</td>
                    <td className="py-2 font-medium text-kinly-ink">{a.action}</td>
                    <td className="py-2 text-kinly-slate">{a.resource_type}</td>
                    <td className="py-2"><StatusPill status={a.outcome === "allowed" ? "verified" : "rejected"} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
