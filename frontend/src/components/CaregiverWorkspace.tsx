import { useEffect, useState } from "react";
import { Upload, FileText, ClipboardCheck } from "lucide-react";
import { apiRequest, ApiError } from "../lib/api";
import { EGYPT_AREAS, SKILLS, WEEKDAYS, formatSignal, t } from "../lib/i18n";
import type {
  Booking,
  CareFile,
  CareRequest,
  CaregiverProfile,
  HandoffResponse,
  Lang,
  PriceResponse,
  User,
  VerificationDocument,
} from "../types/api";
import { SourceModeBadge, StatusPill } from "./KinlyMark";
import { MessagingPanel } from "./MessagingPanel";

interface Props {
  lang: Lang;
  user: User;
  activeTab: string;
}

export function CaregiverWorkspace({ lang, user, activeTab }: Props) {
  const copy = t(lang);
  const [profile, setProfile] = useState<CaregiverProfile | null>(null);
  const [docs, setDocs] = useState<VerificationDocument[]>([]);
  const [openRequests, setOpenRequests] = useState<CareRequest[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [careFiles, setCareFiles] = useState<CareFile[]>([]);
  const [handoff, setHandoff] = useState<HandoffResponse | null>(null);
  const [feePreview, setFeePreview] = useState<PriceResponse | null>(null);
  const [docType, setDocType] = useState<"syndicate_id" | "national_id">("syndicate_id");
  const [offerRates, setOfferRates] = useState<Record<string, string>>({});
  const [offerSchedules, setOfferSchedules] = useState<Record<string, string>>({});
  const [visitText, setVisitText] = useState("");
  const [visitStatusTag, setVisitStatusTag] = useState("unchanged");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadAll() {
    setError(null);
    try {
      const [me, myDocs, bks, cfs] = await Promise.all([
        apiRequest<CaregiverProfile>("/caregivers/me", { lang }),
        apiRequest<VerificationDocument[]>("/caregivers/me/documents", { lang }),
        apiRequest<Booking[]>("/bookings", { lang }),
        apiRequest<CareFile[]>("/care-files", { lang }),
      ]);
      setProfile(me);
      setDocs(myDocs);
      setBookings(bks);
      setCareFiles(cfs);
      if (me.verification_status === "verified") {
        const reqs = await apiRequest<{ items: CareRequest[] }>("/requests?limit=30", { lang });
        setOpenRequests(reqs.items);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!profile) return;
    setError(null);
    try {
      const updated = await apiRequest<CaregiverProfile>("/caregivers/me", {
        method: "PUT",
        lang,
        body: {
          area: profile.area,
          experience_years: profile.experience_years,
          hourly_fee_egp: Number(profile.hourly_fee_egp),
          specialties: profile.specialties,
          available_days: profile.available_days,
          available_shift_types: profile.available_shift_types,
          bio: profile.bio,
        },
      });
      setProfile(updated);
      setNotice(lang === "ar" ? "تم تحديث ملفك المهني." : "Professional profile saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleUploadDoc(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    const fd = new FormData();
    fd.append("document_type", docType);
    fd.append("file", file);
    try {
      await apiRequest<VerificationDocument>("/caregivers/me/documents", {
        method: "POST",
        lang,
        formData: fd,
      });
      setNotice(lang === "ar" ? "تم رفع صورة المستند إلى التخزين الخاص للمراجعة." : "Document uploaded to private storage for admin review.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handlePreviewFee(reqId: string) {
    setError(null);
    try {
      const offerRate = Number(offerRates[reqId] || 0);
      const res = await apiRequest<PriceResponse>("/price", {
        method: "POST",
        lang,
        body: {
          care_request_id: reqId,
          offer_rate_egp: offerRate > 0 ? offerRate : undefined,
          caregiver_experience_years: profile?.experience_years,
          certification_count: profile?.certifications.length,
          language: lang,
        },
      });
      setFeePreview(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleSubmitOffer(reqId: string) {
    setError(null);
    const rate = Number(offerRates[reqId] || 650);
    const proposed_schedule = offerSchedules[reqId] || "09:00 - 17:00";
    try {
      await apiRequest(`/requests/${reqId}/offers`, {
        method: "POST",
        lang,
        body: { rate_egp: rate, proposed_schedule, message: "Ready to support this care file." },
      });
      setNotice(lang === "ar" ? "تم إرسال عرضك للأسرة." : "Offer submitted to family.");
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleLogVisit(bookingId: string) {
    if (!visitText.trim()) return;
    setError(null);
    try {
      await apiRequest(`/bookings/${bookingId}/visits`, {
        method: "POST",
        lang,
        body: {
          event_type: "routine_visit",
          status_tag: visitStatusTag,
          language: lang,
          free_text: visitText.trim(),
          tasks_completed: ["personal_care", "medication_reminder"],
        },
      });
      setVisitText("");
      setNotice(lang === "ar" ? "تم تسجيل الزيارة وتحديث سجل الرعاية." : "Visit logged and care history updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleHandoff(careFileId: string) {
    setError(null);
    try {
      const res = await apiRequest<HandoffResponse>(`/handoff/${careFileId}`, {
        method: "POST",
        lang,
        body: { language: lang, window: 10 },
      });
      setHandoff(res);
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

      {activeTab === "profile" && profile && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <form onSubmit={handleSaveProfile} className="rounded-xl border border-kinly-border bg-white p-5 space-y-4 lg:col-span-7">
            <div className="flex items-center justify-between border-b border-kinly-border pb-3">
              <h2 className="text-lg font-semibold text-kinly-ink">{copy.myProfile}</h2>
              <StatusPill status={profile.verification_status} />
            </div>
            {profile.verification_rejection_reason && (
              <p className="rounded-lg bg-kinly-coralSoft p-3 text-xs text-kinly-coral">
                {profile.verification_rejection_reason}
              </p>
            )}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="text-xs text-kinly-slate">
                <span className="mb-1 block">{lang === "ar" ? "المنطقة" : "Area"}</span>
                <select
                  value={profile.area}
                  onChange={(e) => setProfile({ ...profile, area: e.target.value })}
                  className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm text-kinly-ink"
                >
                  {EGYPT_AREAS.map((a) => <option key={a} value={a}>{a}</option>)}
                </select>
              </label>
              <label className="text-xs text-kinly-slate">
                <span className="mb-1 block">{lang === "ar" ? "سنوات الخبرة" : "Experience (years)"}</span>
                <input
                  type="number"
                  min={0}
                  max={60}
                  value={profile.experience_years}
                  onChange={(e) => setProfile({ ...profile, experience_years: Number(e.target.value) })}
                  className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm text-kinly-ink"
                />
              </label>
              <label className="text-xs text-kinly-slate">
                <span className="mb-1 block">{lang === "ar" ? "الأجر بالساعة (ج.م/ساعة)" : "Fee (EGP / hour)"}</span>
                <input
                  type="number"
                  min={0}
                  value={profile.hourly_fee_egp}
                  onChange={(e) => setProfile({ ...profile, hourly_fee_egp: e.target.value })}
                  className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm text-kinly-ink"
                />
              </label>
            </div>
            <div>
              <span className="mb-1.5 block text-xs font-medium text-kinly-slate">{lang === "ar" ? "التخصصات" : "Specialties"}</span>
              <div className="flex flex-wrap gap-1.5">
                {SKILLS.map((s) => {
                  const active = profile.specialties.includes(s);
                  return (
                    <button
                      key={s}
                      type="button"
                      onClick={() =>
                        setProfile({
                          ...profile,
                          specialties: active
                            ? profile.specialties.filter((x) => x !== s)
                            : [...profile.specialties, s],
                        })
                      }
                      className={`rounded-md border px-2 py-1 text-xs ${
                        active ? "border-kinly-pine bg-kinly-pineSoft text-kinly-pineDeep" : "border-kinly-border text-kinly-slate"
                      }`}
                    >
                      {s.replace(/_/g, " ")}
                    </button>
                  );
                })}
              </div>
            </div>
            <div>
              <span className="mb-1.5 block text-xs font-medium text-kinly-slate">{lang === "ar" ? "الأيام المتاحة" : "Available days"}</span>
              <div className="flex flex-wrap gap-1.5">
                {WEEKDAYS.map((d) => {
                  const active = profile.available_days.includes(d);
                  return (
                    <button
                      key={d}
                      type="button"
                      onClick={() =>
                        setProfile({
                          ...profile,
                          available_days: active
                            ? profile.available_days.filter((x) => x !== d)
                            : [...profile.available_days, d],
                        })
                      }
                      className={`rounded-md border px-2.5 py-1 text-xs ${
                        active ? "border-kinly-pine bg-kinly-pine text-white" : "border-kinly-border text-kinly-slate"
                      }`}
                    >
                      {d}
                    </button>
                  );
                })}
              </div>
            </div>
            <textarea
              rows={3}
              value={profile.bio || ""}
              onChange={(e) => setProfile({ ...profile, bio: e.target.value })}
              placeholder={lang === "ar" ? "نبذة مهنية قصيرة..." : "Short professional bio..."}
              className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm"
            />
            <button type="submit" className="rounded-lg bg-kinly-pine px-4 py-2 text-sm font-semibold text-white hover:bg-kinly-pineDeep">
              {lang === "ar" ? "حفظ التغييرات" : "Save changes"}
            </button>
          </form>

          {/* Private Identity Verification Document Upload */}
          <div className="rounded-xl border border-kinly-border bg-white p-5 space-y-4 lg:col-span-5">
            <h3 className="text-base font-semibold text-kinly-ink">{copy.uploadDocument}</h3>
            <p className="text-xs text-kinly-slate">
              {lang === "ar"
                ? "تُحفظ الصور في تخزين خاص مشفر وتُعرض للإدارة فقط عبر روابط مؤقتة، وتُحذف تلقائيًا بعد القرار النهائي."
                : "Images are stored in a private bucket visible only to admins via short-lived URLs and purged automatically upon final decision."}
            </p>
            <div className="flex gap-2">
              <select
                value={docType}
                onChange={(e) => setDocType(e.target.value as "syndicate_id" | "national_id")}
                className="flex-1 rounded-lg border border-kinly-border px-3 py-2 text-sm"
              >
                <option value="syndicate_id">{copy.syndicateId}</option>
                <option value="national_id">{copy.nationalId}</option>
              </select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-kinly-pine px-3.5 py-2 text-sm font-semibold text-white hover:bg-kinly-pineDeep">
                <Upload className="h-4 w-4" />
                {lang === "ar" ? "رفع صورة" : "Upload"}
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={handleUploadDoc} className="hidden" />
              </label>
            </div>
            <div className="space-y-2">
              {docs.map((d) => (
                <div key={d.id} className="flex items-center justify-between rounded-lg border border-kinly-border px-3 py-2 text-xs">
                  <div>
                    <div className="font-medium text-kinly-ink">{d.document_type} · {d.original_filename}</div>
                    <div className="text-kinly-slate">{d.purged_at ? "Purged per retention policy" : `${Math.round(d.file_size_bytes / 1024)} KB`}</div>
                  </div>
                  <StatusPill status={d.status} />
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === "requests" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-xl border border-kinly-border bg-white p-5 space-y-4 lg:col-span-8">
            <h2 className="text-lg font-semibold text-kinly-ink">{copy.openRequests}</h2>
            {profile?.verification_status !== "verified" ? (
              <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                {lang === "ar"
                  ? "فقط مقدمو الرعاية الموثقون من الإدارة يمكنهم تصفح الطلبات وتقديم العروض."
                  : "Only admin-verified caregivers can browse care requests and submit offers."}
              </p>
            ) : openRequests.length === 0 ? (
              <p className="text-sm text-kinly-slate">{copy.noData}</p>
            ) : (
              <div className="space-y-3">
                {openRequests.map((r) => (
                  <div key={r.id} className="rounded-xl border border-kinly-border p-4 space-y-2.5 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-kinly-ink">
                        {r.area} · {r.requested_shift_type} ({r.hours_per_shift}h) · {r.budget_egp} EGP
                      </span>
                      <StatusPill status={r.status} />
                    </div>
                    <div className="text-xs text-kinly-slate">
                      {r.start_date} → {r.end_date} · {r.requested_days.join(", ")} · {r.required_skills.join(", ")}
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                      <input
                        type="number"
                        placeholder={lang === "ar" ? "العرض (ج.م / وردية)" : "Offer (EGP / shift)"}
                        value={offerRates[r.id] || ""}
                        onChange={(e) => setOfferRates({ ...offerRates, [r.id]: e.target.value })}
                        className="rounded-lg border border-kinly-border px-2.5 py-1.5 text-xs"
                      />
                      <input
                        placeholder={lang === "ar" ? "الجدول المقترح (مثلاً 9ص-5م)" : "Proposed schedule (e.g. 9am-5pm)"}
                        value={offerSchedules[r.id] || ""}
                        onChange={(e) => setOfferSchedules({ ...offerSchedules, [r.id]: e.target.value })}
                        className="rounded-lg border border-kinly-border px-2.5 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => handlePreviewFee(r.id)}
                        className="rounded-lg border border-kinly-pine px-2.5 py-1.5 text-xs font-semibold text-kinly-pine"
                      >
                        {copy.checkFee}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleSubmitOffer(r.id)}
                        className="rounded-lg bg-kinly-pine px-2.5 py-1.5 text-xs font-semibold text-white"
                      >
                        {copy.submitOffer}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="lg:col-span-4">
            {feePreview && (
              <div className="rounded-xl border border-kinly-pine/25 bg-white p-5 space-y-3 text-sm">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold">{copy.feeRangeTitle}</h3>
                  <SourceModeBadge mode={feePreview.source_mode} lang={lang} />
                </div>
                <div className="tabular-nums text-base font-bold text-kinly-pine">
                  {feePreview.low} — {feePreview.median} — {feePreview.high} EGP
                </div>
                <div className="text-xs text-kinly-slate">{formatSignal(feePreview.signal, lang)}</div>
                <ul className="space-y-1 text-xs">
                  {feePreview.drivers.map((d, i) => <li key={i}>• {d.description}</li>)}
                </ul>
                {feePreview.notes.map((n, i) => <p key={i} className="text-xs text-amber-800">{n}</p>)}
                <p className="text-[11px] text-kinly-slate">{feePreview.disclaimer}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === "bookings" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-xl border border-kinly-border bg-white p-5 space-y-4 lg:col-span-7">
            <h2 className="flex items-center gap-2 text-lg font-semibold text-kinly-ink">
              <ClipboardCheck className="h-5 w-5 text-kinly-pine" />
              {copy.bookings}
            </h2>
            {bookings.length === 0 ? (
              <p className="text-sm text-kinly-slate">{copy.noData}</p>
            ) : (
              bookings.map((b) => (
                <div key={b.id} className="rounded-xl border border-kinly-border p-4 space-y-3 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">#{b.id.slice(0, 8)} · {b.agreed_rate_egp} EGP</span>
                    <StatusPill status={b.status} />
                  </div>
                  {b.agreed_schedule && <p className="text-xs text-kinly-ink">{copy.agreedSchedule}: {b.agreed_schedule}</p>}
                  <p className="text-xs text-kinly-slate">
                    {copy.accessWindow}: {new Date(b.start_at).toLocaleString()} → {new Date(b.end_at).toLocaleString()}
                  </p>
                  {(b.status === "confirmed" || b.status === "in_progress") && (
                    <div className="space-y-2 border-t border-kinly-border pt-3">
                      <textarea
                        rows={2}
                        value={visitText}
                        onChange={(e) => setVisitText(e.target.value)}
                        placeholder={lang === "ar" ? "سجل ملاحظات الزيارة والأدوية..." : "Record visit observations and tasks..."}
                        className="w-full rounded-lg border border-kinly-border px-3 py-2 text-xs"
                      />
                      <div className="flex flex-wrap gap-2">
                        <select value={visitStatusTag} onChange={(e) => setVisitStatusTag(e.target.value)} className="rounded-lg border border-kinly-border px-2.5 py-1.5 text-xs">
                          <option value="unchanged">unchanged</option>
                          <option value="improved">improved</option>
                          <option value="needs_follow_up">needs_follow_up</option>
                        </select>
                        <button
                          type="button"
                          onClick={() => handleLogVisit(b.id)}
                          className="rounded-lg bg-kinly-pine px-3 py-1.5 text-xs font-semibold text-white"
                        >
                          {copy.logVisit}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleHandoff(b.care_file_id)}
                          className="rounded-lg border border-kinly-pine px-3 py-1.5 text-xs font-semibold text-kinly-pine"
                        >
                          {copy.generateHandoff}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="rounded-xl border border-kinly-border bg-white p-5 space-y-3 lg:col-span-5">
            <h3 className="flex items-center gap-2 text-base font-semibold text-kinly-ink">
              <FileText className="h-4 w-4 text-kinly-pine" />
              {lang === "ar" ? "ملفات الرعاية المصرح بها حاليًا" : "Currently authorised care files"} ({careFiles.length})
            </h3>
            {careFiles.map((cf) => (
              <div key={cf.id} className="rounded-lg border border-kinly-border p-3 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-kinly-ink">{cf.patient_pseudonym}</span>
                  <button type="button" onClick={() => handleHandoff(cf.id)} className="font-semibold text-kinly-pine hover:underline">
                    {copy.generateHandoff}
                  </button>
                </div>
                <div className="text-kinly-slate">{cf.patient_age_band} · {cf.area} · {cf.conditions.join(", ")}</div>
              </div>
            ))}
            {handoff && (
              <div className="rounded-xl border border-kinly-pine/20 bg-kinly-porcelain p-3.5 text-xs space-y-2">
                <SourceModeBadge mode={handoff.source_mode} lang={lang} />
                {handoff.current_status.map((s, i) => (
                  <p key={i}>{s.text} <span className="text-kinly-pine">[{s.source_note_ids.join(", ")}]</span></p>
                ))}
                <p className="text-[11px] text-kinly-slate">{handoff.disclaimer}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === "messages" && <MessagingPanel lang={lang} user={user} />}
    </div>
  );
}
