import { useEffect, useState } from "react";
import { Sparkles, ShieldAlert, CheckCircle2, Clock, Star, FileText } from "lucide-react";
import { apiRequest, ApiError } from "../lib/api";
import { CONDITIONS, EGYPT_AREAS, SKILLS, WEEKDAYS, formatSignal, t } from "../lib/i18n";
import type {
  AccessGrant,
  Booking,
  CareFile,
  CareHistoryResponse,
  CareRequest,
  CaregiverProfile,
  HandoffResponse,
  Lang,
  MatchResponse,
  Offer,
  PriceResponse,
  User,
} from "../types/api";
import { SourceModeBadge, StatusPill } from "./KinlyMark";
import { MessagingPanel } from "./MessagingPanel";

interface Props {
  lang: Lang;
  user: User;
  activeTab: string;
}

export function FamilyWorkspace({ lang, user, activeTab }: Props) {
  const copy = t(lang);
  const [careFiles, setCareFiles] = useState<CareFile[]>([]);
  const [selectedCfId, setSelectedCfId] = useState<string>("");
  const [requests, setRequests] = useState<CareRequest[]>([]);
  const [selectedReqId, setSelectedReqId] = useState<string>("");
  const [offers, setOffers] = useState<Offer[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [caregivers, setCaregivers] = useState<CaregiverProfile[]>([]);
  const [accessGrants, setAccessGrants] = useState<AccessGrant[]>([]);
  const [history, setHistory] = useState<CareHistoryResponse | null>(null);
  const [handoff, setHandoff] = useState<HandoffResponse | null>(null);
  const [matchResult, setMatchResult] = useState<MatchResponse | null>(null);
  const [priceResult, setPriceResult] = useState<PriceResponse | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Care file form
  const [pseudonym, setPseudonym] = useState("");
  const [ageBand, setAgeBand] = useState<CareFile["patient_age_band"]>("80-89");
  const [cfArea, setCfArea] = useState<string>("Nasr City");
  const [mobility, setMobility] = useState<CareFile["mobility_level"]>("needs_some_support");
  const [complexity, setComplexity] = useState<CareFile["care_complexity"]>("medium");
  const [conditions, setConditions] = useState<string[]>(["diabetes_monitoring"]);
  const [consent, setConsent] = useState(true);

  // Medication form
  const [medName, setMedName] = useState("");
  const [medDose, setMedDose] = useState("1 tablet");
  const [medSchedule, setMedSchedule] = useState("morning");

  // Care request form
  const todayStr = new Date().toISOString().slice(0, 10);
  const nextWeekStr = new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10);
  const [startDate, setStartDate] = useState(todayStr);
  const [endDate, setEndDate] = useState(nextWeekStr);
  const [reqDays, setReqDays] = useState<string[]>(["Mon", "Wed", "Sat"]);
  const [shiftType, setShiftType] = useState<CareRequest["requested_shift_type"]>("day");
  const [hours, setHours] = useState(8);
  const [reqSkills, setReqSkills] = useState<string[]>(["medication_reminders", "mobility_support"]);
  const [budget, setBudget] = useState(700);
  const [urgency, setUrgency] = useState<CareRequest["urgency"]>("standard");

  // Rating form
  const [ratingScore, setRatingScore] = useState(5);
  const [ratingComment, setRatingComment] = useState("");

  async function loadAll() {
    try {
      const [cfs, reqs, bks, cgs] = await Promise.all([
        apiRequest<CareFile[]>("/care-files", { lang }),
        apiRequest<{ items: CareRequest[] }>("/requests?limit=50", { lang }),
        apiRequest<Booking[]>("/bookings", { lang }),
        apiRequest<{ items: CaregiverProfile[] }>("/caregivers?limit=30", { lang }),
      ]);
      setCareFiles(cfs);
      setRequests(reqs.items);
      setBookings(bks);
      setCaregivers(cgs.items);
      if (!selectedCfId && cfs.length > 0) setSelectedCfId(cfs[0].id);
      if (!selectedReqId && reqs.items.length > 0) setSelectedReqId(reqs.items[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (!selectedCfId) return;
    Promise.all([
      apiRequest<AccessGrant[]>(`/care-files/${selectedCfId}/access`, { lang }),
      apiRequest<CareHistoryResponse>(`/care-files/${selectedCfId}/history`, { lang }),
    ])
      .then(([grants, hist]) => {
        setAccessGrants(grants);
        setHistory(hist);
      })
      .catch(() => {});
  }, [selectedCfId]);

  useEffect(() => {
    if (!selectedReqId) return;
    apiRequest<Offer[]>(`/requests/${selectedReqId}/offers`, { lang })
      .then(setOffers)
      .catch(() => {});
  }, [selectedReqId]);

  function toggleItem(list: string[], value: string, setter: (v: string[]) => void) {
    setter(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
  }

  async function handleCreateCareFile(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const created = await apiRequest<CareFile>("/care-files", {
        method: "POST",
        lang,
        body: {
          patient_pseudonym: pseudonym,
          patient_age_band: ageBand,
          conditions,
          mobility_level: mobility,
          care_complexity: complexity,
          preferred_language: lang === "ar" ? "Arabic" : "English",
          area: cfArea,
          consent_flag: consent,
        },
      });
      setPseudonym("");
      setSelectedCfId(created.id);
      setNotice(lang === "ar" ? "تم حفظ ملف الرعاية بنجاح." : "Care file saved.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleAddMedication(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCfId || !medName.trim()) return;
    setError(null);
    try {
      await apiRequest(`/care-files/${selectedCfId}/medications`, {
        method: "POST",
        lang,
        body: { name: medName.trim(), dose: medDose.trim(), schedule: medSchedule.trim() },
      });
      setMedName("");
      setNotice(lang === "ar" ? "تمت إضافة الدواء." : "Medication added.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleRevokeGrant(grantId: string) {
    if (!selectedCfId) return;
    try {
      await apiRequest(`/care-files/${selectedCfId}/access/${grantId}/revoke`, {
        method: "POST",
        lang,
        body: { reason: "Revoked by family" },
      });
      const updated = await apiRequest<AccessGrant[]>(`/care-files/${selectedCfId}/access`, { lang });
      setAccessGrants(updated);
      setNotice(lang === "ar" ? "تم إلغاء صلاحية الوصول فورًا." : "Caregiver access revoked immediately.");
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleGenerateHandoff() {
    if (!selectedCfId) return;
    setError(null);
    try {
      const res = await apiRequest<HandoffResponse>(`/handoff/${selectedCfId}`, {
        method: "POST",
        lang,
        body: { language: lang, window: 10 },
      });
      setHandoff(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleCreateRequest(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCfId) return;
    setError(null);
    try {
      const created = await apiRequest<CareRequest>("/requests", {
        method: "POST",
        lang,
        body: {
          care_file_id: selectedCfId,
          start_date: startDate,
          end_date: endDate,
          requested_days: reqDays,
          requested_shift_type: shiftType,
          hours_per_shift: hours,
          required_skills: reqSkills,
          max_distance_km: 20,
          budget_egp: budget,
          urgency,
        },
      });
      setSelectedReqId(created.id);
      setNotice(lang === "ar" ? "تم نشر طلب الرعاية." : "Care request published.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleFeeGuidance() {
    if (!selectedReqId) return;
    setError(null);
    try {
      const res = await apiRequest<PriceResponse>("/price", {
        method: "POST",
        lang,
        body: { care_request_id: selectedReqId, language: lang },
      });
      setPriceResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleMatch() {
    if (!selectedReqId) return;
    setError(null);
    try {
      const res = await apiRequest<MatchResponse>("/match", {
        method: "POST",
        lang,
        body: { care_request_id: selectedReqId, top_n: 10, language: lang },
      });
      setMatchResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleInvite(caregiverId: string, rank: number) {
    if (!selectedReqId) return;
    setError(null);
    try {
      await apiRequest(`/requests/${selectedReqId}/invitations`, {
        method: "POST",
        lang,
        body: { caregiver_id: caregiverId, shown_rank: rank, message: "Invited from Kinly ranking." },
      });
      setNotice(lang === "ar" ? "تم إرسال الدعوة لمقدم الرعاية." : "Invitation sent to caregiver.");
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleOfferAction(offerId: string, action: "accept" | "decline") {
    setError(null);
    try {
      await apiRequest(`/offers/${offerId}/${action}`, { method: "POST", lang });
      setNotice(
        action === "accept"
          ? lang === "ar"
            ? "تم قبول العرض وتأكيد الحجز."
            : "Offer accepted and booking confirmed."
          : lang === "ar"
            ? "تم رفض العرض."
            : "Offer declined."
      );
      await loadAll();
      if (selectedReqId) {
        setOffers(await apiRequest<Offer[]>(`/requests/${selectedReqId}/offers`, { lang }));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleBookingTransition(bookingId: string, action: "complete" | "cancel") {
    setError(null);
    try {
      await apiRequest(`/bookings/${bookingId}/${action}`, {
        method: "POST",
        lang,
        body: action === "cancel" ? { reason: "Cancelled by family" } : undefined,
      });
      setNotice(
        action === "complete"
          ? lang === "ar"
            ? "تم إتمام الحجز وانتهت صلاحية وصول مقدم الرعاية تلقائيًا."
            : "Booking completed; caregiver care-file access expired automatically."
          : lang === "ar"
            ? "تم إلغاء الحجز وإلغاء الصلاحية."
            : "Booking cancelled and access revoked."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  async function handleSubmitRating(bookingId: string) {
    setError(null);
    try {
      await apiRequest(`/bookings/${bookingId}/rating`, {
        method: "POST",
        lang,
        body: { score: ratingScore, comment: ratingComment || undefined },
      });
      setRatingComment("");
      setNotice(lang === "ar" ? "تم حفظ تقييمك." : "Review saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.localized(lang) : String(err));
    }
  }

  const activeCf = careFiles.find((c) => c.id === selectedCfId) || null;
  const activeReq = requests.find((r) => r.id === selectedReqId) || null;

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

      {activeTab === "care_files" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            <div className="rounded-xl border border-kinly-border bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-kinly-border pb-3">
                <h2 className="text-lg font-semibold text-kinly-ink">{copy.careFiles}</h2>
                <div className="flex flex-wrap gap-2">
                  {careFiles.map((cf) => (
                    <button
                      key={cf.id}
                      type="button"
                      onClick={() => setSelectedCfId(cf.id)}
                      className={`rounded-lg border px-3 py-1.5 text-sm font-medium ${
                        cf.id === selectedCfId
                          ? "border-kinly-pine bg-kinly-pine text-white"
                          : "border-kinly-border text-kinly-ink hover:bg-kinly-porcelain"
                      }`}
                    >
                      {cf.patient_pseudonym}
                    </button>
                  ))}
                </div>
              </div>

              {activeCf ? (
                <div className="mt-4 space-y-5">
                  <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                    <div>
                      <span className="block text-xs text-kinly-slate">{copy.ageBand}</span>
                      <span className="font-semibold">{activeCf.patient_age_band}</span>
                    </div>
                    <div>
                      <span className="block text-xs text-kinly-slate">{copy.area}</span>
                      <span className="font-semibold">{activeCf.area}, {activeCf.governorate}</span>
                    </div>
                    <div>
                      <span className="block text-xs text-kinly-slate">{copy.mobility}</span>
                      <span className="font-semibold">{activeCf.mobility_level.replace(/_/g, " ")}</span>
                    </div>
                    <div>
                      <span className="block text-xs text-kinly-slate">{copy.complexity}</span>
                      <span className="font-semibold">{activeCf.care_complexity}</span>
                    </div>
                  </div>

                  {/* Medications */}
                  <div className="border-t border-kinly-border pt-4">
                    <h3 className="mb-2 text-sm font-semibold text-kinly-ink">
                      {lang === "ar" ? "جدول الأدوية" : "Medication schedule"}
                    </h3>
                    <div className="space-y-2">
                      {activeCf.medications.map((m) => (
                        <div key={m.id} className="flex items-center justify-between rounded-lg border border-kinly-border px-3 py-2 text-sm">
                          <div>
                            <span className="font-medium text-kinly-ink">{m.name}</span>
                            <span className="ms-2 text-kinly-slate">{m.dose} · {m.schedule}</span>
                          </div>
                          <StatusPill status={m.status} />
                        </div>
                      ))}
                    </div>
                    <form onSubmit={handleAddMedication} className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-4">
                      <input
                        required
                        placeholder={copy.medName}
                        value={medName}
                        onChange={(e) => setMedName(e.target.value)}
                        className="rounded-lg border border-kinly-border px-3 py-1.5 text-sm"
                      />
                      <input
                        required
                        placeholder={copy.medDose}
                        value={medDose}
                        onChange={(e) => setMedDose(e.target.value)}
                        className="rounded-lg border border-kinly-border px-3 py-1.5 text-sm"
                      />
                      <input
                        required
                        placeholder={copy.medSchedule}
                        value={medSchedule}
                        onChange={(e) => setMedSchedule(e.target.value)}
                        className="rounded-lg border border-kinly-border px-3 py-1.5 text-sm"
                      />
                      <button type="submit" className="rounded-lg bg-kinly-pine px-3 py-1.5 text-sm font-semibold text-white hover:bg-kinly-pineDeep">
                        {copy.addMedication}
                      </button>
                    </form>
                  </div>

                  {/* Grounded Handoff Summary */}
                  <div className="border-t border-kinly-border pt-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="flex items-center gap-2 text-sm font-semibold text-kinly-ink">
                        <FileText className="h-4 w-4 text-kinly-pine" />
                        {copy.handoffTitle}
                      </h3>
                      <button
                        type="button"
                        onClick={handleGenerateHandoff}
                        className="rounded-lg bg-kinly-pine px-3.5 py-1.5 text-sm font-semibold text-white hover:bg-kinly-pineDeep"
                      >
                        {copy.generateHandoff}
                      </button>
                    </div>
                    {handoff && (
                      <div className="mt-3 space-y-3 rounded-xl border border-kinly-pine/20 bg-kinly-porcelain p-4 text-sm">
                        <div className="flex flex-wrap items-center gap-2">
                          <SourceModeBadge mode={handoff.source_mode} lang={lang} />
                          <span className="text-xs text-kinly-slate">
                            {handoff.model_version} · {lang === "ar" ? "نسبة المراجع الصالحة" : "Valid source rate"}: {(handoff.valid_source_reference_rate * 100).toFixed(0)}% · PII redacted: {handoff.pii_redactions_count}
                          </span>
                        </div>
                        {(
                          [
                            ["current_status", lang === "ar" ? "الحالة الحالية" : "Current status"],
                            ["medication_changes", lang === "ar" ? "تغييرات الأدوية" : "Medication changes"],
                            ["watch_items", lang === "ar" ? "نقاط للمتابعة" : "Things to watch"],
                            ["changes_since_last_visit", lang === "ar" ? "التغيرات منذ آخر زيارة" : "Changes since last visit"],
                            ["open_questions", lang === "ar" ? "أسئلة مفتوحة" : "Open questions"],
                          ] as const
                        ).map(([key, label]) => (
                          <div key={key}>
                            <div className="font-semibold text-kinly-ink">{label}</div>
                            <ul className="mt-1 space-y-1 ps-4 list-disc text-kinly-slate">
                              {handoff[key].map((st, idx) => (
                                <li key={idx}>
                                  {st.text}{" "}
                                  {st.source_note_ids.length > 0 && (
                                    <span className="text-xs font-medium text-kinly-pine">
                                      [{st.source_note_ids.join(", ")}]
                                    </span>
                                  )}
                                </li>
                              ))}
                            </ul>
                          </div>
                        ))}
                        <p className="rounded-lg border border-kinly-border bg-white px-3 py-2 text-xs text-kinly-slate">
                          {handoff.disclaimer}
                        </p>
                      </div>
                    )}
                  </div>

                  {/* Care History Timeline */}
                  <div className="border-t border-kinly-border pt-4">
                    <h3 className="mb-2 text-sm font-semibold text-kinly-ink">
                      {lang === "ar" ? "السجل الزمني للرعاية" : "Chronological care history"} ({history?.total_visits ?? 0})
                    </h3>
                    <div className="space-y-2.5">
                      {history?.timeline.slice(0, 8).map((item) => (
                        <div key={item.item_id} className="border-s-2 border-kinly-pine ps-3 py-1 text-sm">
                          <div className="flex items-center gap-2 text-xs text-kinly-slate">
                            <span>{new Date(item.occurred_at).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB")}</span>
                            <StatusPill status={item.item_type} />
                            {item.external_ref && <span>{item.external_ref}</span>}
                          </div>
                          <p className="mt-0.5 text-kinly-ink">{item.summary}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                <p className="mt-4 text-sm text-kinly-slate">{copy.noData}</p>
              )}
            </div>
          </div>

          {/* Side Rail: Create Care File + Access Grants */}
          <div className="space-y-5 lg:col-span-4">
            <div className="rounded-xl border border-kinly-border bg-white p-5">
              <h3 className="mb-3 text-base font-semibold text-kinly-ink">{copy.accessGrants}</h3>
              {accessGrants.length === 0 ? (
                <p className="text-sm text-kinly-slate">{copy.noData}</p>
              ) : (
                <div className="space-y-2.5">
                  {accessGrants.map((g) => (
                    <div key={g.id} className="rounded-lg border border-kinly-border p-3 text-xs space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-kinly-ink">CG #{g.caregiver_id.slice(0, 8)}</span>
                        <StatusPill status={g.is_currently_active ? "confirmed" : g.revoked_at ? "cancelled" : "pending"} />
                      </div>
                      <div className="text-kinly-slate">
                        {new Date(g.starts_at).toLocaleDateString()} → {new Date(g.expires_at).toLocaleDateString()}
                      </div>
                      {!g.revoked_at && (
                        <button
                          type="button"
                          onClick={() => handleRevokeGrant(g.id)}
                          className="mt-1 rounded-md border border-kinly-coral/40 px-2.5 py-1 font-medium text-kinly-coral hover:bg-kinly-coralSoft"
                        >
                          {copy.revokeAccess}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <form onSubmit={handleCreateCareFile} className="rounded-xl border border-kinly-border bg-white p-5 space-y-3">
              <h3 className="text-base font-semibold text-kinly-ink">{copy.newCareFile}</h3>
              <input
                required
                placeholder={copy.patientPseudonym}
                value={pseudonym}
                onChange={(e) => setPseudonym(e.target.value)}
                className="w-full rounded-lg border border-kinly-border px-3 py-2 text-sm"
              />
              <div className="grid grid-cols-2 gap-2">
                <select value={ageBand} onChange={(e) => setAgeBand(e.target.value as CareFile["patient_age_band"])} className="rounded-lg border border-kinly-border px-2.5 py-2 text-sm">
                  {(["under-60", "60-69", "70-79", "80-89", "90+"] as const).map((b) => <option key={b} value={b}>{b}</option>)}
                </select>
                <select value={cfArea} onChange={(e) => setCfArea(e.target.value)} className="rounded-lg border border-kinly-border px-2.5 py-2 text-sm">
                  {EGYPT_AREAS.map((a) => <option key={a} value={a}>{a}</option>)}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <select value={mobility} onChange={(e) => setMobility(e.target.value as CareFile["mobility_level"])} className="rounded-lg border border-kinly-border px-2.5 py-2 text-sm">
                  <option value="independent">independent</option>
                  <option value="needs_some_support">needs some support</option>
                  <option value="needs_substantial_support">substantial support</option>
                </select>
                <select value={complexity} onChange={(e) => setComplexity(e.target.value as CareFile["care_complexity"])} className="rounded-lg border border-kinly-border px-2.5 py-2 text-sm">
                  <option value="low">low</option>
                  <option value="medium">medium</option>
                  <option value="high">high</option>
                </select>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {CONDITIONS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => toggleItem(conditions, c, setConditions)}
                    className={`rounded-md border px-2 py-1 text-xs ${
                      conditions.includes(c)
                        ? "border-kinly-pine bg-kinly-pineSoft text-kinly-pineDeep"
                        : "border-kinly-border text-kinly-slate"
                    }`}
                  >
                    {c.replace(/_/g, " ")}
                  </button>
                ))}
              </div>
              <label className="flex items-start gap-2 text-xs text-kinly-slate">
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5" />
                <span>{copy.consentLabel}</span>
              </label>
              <button type="submit" className="w-full rounded-lg bg-kinly-pine py-2 text-sm font-semibold text-white hover:bg-kinly-pineDeep">
                {copy.saveCareFile}
              </button>
            </form>
          </div>
        </div>
      )}

      {activeTab === "requests" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            <div className="rounded-xl border border-kinly-border bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-kinly-border pb-3">
                <h2 className="text-lg font-semibold text-kinly-ink">{copy.requestsAndAi}</h2>
                <select
                  value={selectedReqId}
                  onChange={(e) => setSelectedReqId(e.target.value)}
                  className="rounded-lg border border-kinly-border px-3 py-1.5 text-sm"
                >
                  {requests.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.external_ref || r.id.slice(0, 8)} — {r.area} ({r.requested_shift_type}, {r.hours_per_shift}h, {r.budget_egp} EGP) [{r.status}]
                    </option>
                  ))}
                </select>
              </div>

              {activeReq && (
                <div className="mt-4 space-y-4">
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleFeeGuidance}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-kinly-pine bg-kinly-pineSoft px-3.5 py-2 text-sm font-semibold text-kinly-pineDeep hover:bg-kinly-pine hover:text-white"
                    >
                      <Sparkles className="h-4 w-4" />
                      {copy.checkFee}
                    </button>
                    <button
                      type="button"
                      onClick={handleMatch}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-kinly-pine px-3.5 py-2 text-sm font-semibold text-white hover:bg-kinly-pineDeep"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      {copy.findMatches}
                    </button>
                  </div>

                  {/* Ranked Caregiver Results */}
                  {matchResult && (
                    <div className="rounded-xl border border-kinly-border bg-kinly-porcelain p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="text-sm font-semibold text-kinly-ink">
                          {copy.eligibleSummary}: <span className="tabular-nums">{matchResult.eligible_count}</span> / {matchResult.total_verified_evaluated}
                        </div>
                        <div className="flex items-center gap-2">
                          <SourceModeBadge mode={matchResult.source_mode} lang={lang} />
                          <span className="text-xs text-kinly-slate">{matchResult.model_version}</span>
                        </div>
                      </div>
                      {matchResult.fallback_reason && (
                        <p className="text-xs text-amber-800">{matchResult.fallback_reason}</p>
                      )}
                      <div className="divide-y divide-kinly-border rounded-lg border border-kinly-border bg-white">
                        {matchResult.results.map((cand) => (
                          <div key={cand.caregiver_id} className="flex flex-wrap items-start justify-between gap-3 p-3.5">
                            <div className="space-y-1">
                              <div className="flex items-center gap-2">
                                <span className="font-semibold text-kinly-ink">
                                  #{cand.rank} {cand.full_name || cand.caregiver_id.slice(0, 8)}
                                </span>
                                <StatusPill status="verified" />
                                <span className="tabular-nums text-xs font-semibold text-kinly-pine" title={lang === "ar" ? "درجة الملاءمة المتوقعة (0 إلى 1)" : "Relevance score (0–1, not a probability)"}>
                                  {lang === "ar" ? `الدرجة ${cand.score.toFixed(2)}` : `Score ${cand.score.toFixed(2)}`}
                                </span>
                              </div>
                              <div className="text-xs text-kinly-slate tabular-nums">
                                {cand.area} · {cand.hourly_fee_egp} EGP/h · ★ {cand.rating_avg}
                              </div>
                              <ul className="space-y-0.5 text-xs text-kinly-ink">
                                {cand.reasons.map((r, i) => (
                                  <li key={i}>• {r}</li>
                                ))}
                              </ul>
                            </div>
                            <button
                              type="button"
                              onClick={() => handleInvite(cand.caregiver_id, cand.rank)}
                              className="rounded-lg border border-kinly-pine px-3 py-1.5 text-xs font-semibold text-kinly-pine hover:bg-kinly-pine hover:text-white"
                            >
                              {copy.inviteCaregiver}
                            </button>
                          </div>
                        ))}
                      </div>
                      <p className="text-xs text-kinly-slate">{matchResult.disclaimer}</p>
                    </div>
                  )}

                  {/* Offers on Selected Request */}
                  <div className="border-t border-kinly-border pt-4">
                    <h3 className="mb-2 text-sm font-semibold text-kinly-ink">
                      {lang === "ar" ? "العروض المستلمة" : "Offers received"} ({offers.length})
                    </h3>
                    {offers.length === 0 ? (
                      <p className="text-sm text-kinly-slate">{copy.noData}</p>
                    ) : (
                      <div className="space-y-2.5">
                        {offers.map((o) => (
                          <div key={o.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-kinly-border p-3 text-sm">
                            <div>
                              <div className="flex items-center gap-2">
                                <span className="font-semibold tabular-nums">{o.rate_egp} EGP</span>
                                <StatusPill status={o.status} />
                                {o.fee_signal && <StatusPill status={o.fee_signal} />}
                              </div>
                              {o.proposed_schedule && (
                                <p className="mt-1 text-xs text-kinly-ink">
                                  <span className="font-medium">{copy.agreedSchedule}:</span> {o.proposed_schedule}
                                </p>
                              )}
                              {o.message && <p className="text-xs text-kinly-slate">{o.message}</p>}
                            </div>
                            {o.status === "pending" && (
                              <div className="flex gap-2">
                                <button
                                  type="button"
                                  onClick={() => handleOfferAction(o.id, "accept")}
                                  className="rounded-lg bg-kinly-pine px-3 py-1.5 text-xs font-semibold text-white hover:bg-kinly-pineDeep"
                                >
                                  {copy.acceptOffer}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleOfferAction(o.id, "decline")}
                                  className="rounded-lg border border-kinly-border px-3 py-1.5 text-xs font-medium text-kinly-slate"
                                >
                                  {copy.declineOffer}
                                </button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Right Rail: Live Fee Guidance & Publish New Request */}
          <div className="space-y-5 lg:col-span-4">
            {priceResult && (
              <div className="rounded-xl border border-kinly-pine/30 bg-white p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-kinly-ink">{copy.feeRangeTitle}</h3>
                  <SourceModeBadge mode={priceResult.source_mode} lang={lang} />
                </div>
                <div className="grid grid-cols-3 gap-2 rounded-lg bg-kinly-porcelain p-3 text-center tabular-nums">
                  <div>
                    <span className="block text-xs text-kinly-slate">{lang === "ar" ? "أدنى" : "Low"}</span>
                    <span className="text-base font-bold text-kinly-ink">{priceResult.low}</span>
                  </div>
                  <div className="border-x border-kinly-border">
                    <span className="block text-xs text-kinly-slate">{lang === "ar" ? "متوسط" : "Median"}</span>
                    <span className="text-lg font-bold text-kinly-pine">{priceResult.median}</span>
                  </div>
                  <div>
                    <span className="block text-xs text-kinly-slate">{lang === "ar" ? "أعلى" : "High"}</span>
                    <span className="text-base font-bold text-kinly-ink">{priceResult.high}</span>
                  </div>
                </div>
                <div className="flex items-center justify-between text-xs">
                  <StatusPill status={priceResult.signal} />
                  <span className="text-kinly-slate">{formatSignal(priceResult.signal, lang)}</span>
                </div>
                <ul className="space-y-1 text-xs text-kinly-ink">
                  {priceResult.drivers.map((d, i) => (
                    <li key={i}>• {d.description}</li>
                  ))}
                </ul>
                {priceResult.notes.length > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900 space-y-1">
                    <div className="font-semibold">{copy.assumptionsTitle}</div>
                    {priceResult.notes.map((n, i) => <p key={i}>{n}</p>)}
                  </div>
                )}
                <p className="text-[11px] text-kinly-slate">
                  {priceResult.model_version} · {priceResult.disclaimer}
                </p>
              </div>
            )}

            <form onSubmit={handleCreateRequest} className="rounded-xl border border-kinly-border bg-white p-5 space-y-3">
              <h3 className="text-base font-semibold text-kinly-ink">{copy.publishRequest}</h3>
              <div className="grid grid-cols-2 gap-2">
                <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="rounded-lg border border-kinly-border px-2.5 py-1.5 text-sm" />
                <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="rounded-lg border border-kinly-border px-2.5 py-1.5 text-sm" />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <label className="text-[11px] text-kinly-slate">
                  <span className="mb-0.5 block">{lang === "ar" ? "الوردية" : "Shift"}</span>
                  <select value={shiftType} onChange={(e) => setShiftType(e.target.value as CareRequest["requested_shift_type"])} className="w-full rounded-lg border border-kinly-border px-2 py-1.5 text-sm text-kinly-ink">
                    <option value="day">day</option>
                    <option value="night">night</option>
                    <option value="overnight">overnight</option>
                    <option value="flexible">flexible</option>
                  </select>
                </label>
                <label className="text-[11px] text-kinly-slate">
                  <span className="mb-0.5 block">{lang === "ar" ? "ساعات/وردية" : "Hours / shift"}</span>
                  <input type="number" min={1} max={24} value={hours} onChange={(e) => setHours(Number(e.target.value))} className="w-full rounded-lg border border-kinly-border px-2.5 py-1.5 text-sm text-kinly-ink" />
                </label>
                <label className="text-[11px] text-kinly-slate">
                  <span className="mb-0.5 block">{lang === "ar" ? "الميزانية (ج.م/وردية)" : "Budget (EGP/shift)"}</span>
                  <input type="number" min={100} value={budget} onChange={(e) => setBudget(Number(e.target.value))} className="w-full rounded-lg border border-kinly-border px-2.5 py-1.5 text-sm text-kinly-ink" />
                </label>
              </div>
              <select value={urgency} onChange={(e) => setUrgency(e.target.value as CareRequest["urgency"])} className="w-full rounded-lg border border-kinly-border px-2.5 py-1.5 text-sm">
                <option value="standard">standard</option>
                <option value="soon">soon</option>
                <option value="urgent">urgent</option>
              </select>
              <div className="flex flex-wrap gap-1">
                {WEEKDAYS.map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => toggleItem(reqDays, d, setReqDays)}
                    className={`rounded border px-2 py-0.5 text-xs ${reqDays.includes(d) ? "border-kinly-pine bg-kinly-pine text-white" : "border-kinly-border text-kinly-slate"}`}
                  >
                    {d}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-1">
                {SKILLS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => toggleItem(reqSkills, s, setReqSkills)}
                    className={`rounded border px-2 py-0.5 text-xs ${reqSkills.includes(s) ? "border-kinly-pine bg-kinly-pineSoft text-kinly-pineDeep" : "border-kinly-border text-kinly-slate"}`}
                  >
                    {s.replace(/_/g, " ")}
                  </button>
                ))}
              </div>
              <button type="submit" disabled={!selectedCfId} className="w-full rounded-lg bg-kinly-pine py-2 text-sm font-semibold text-white hover:bg-kinly-pineDeep disabled:opacity-50">
                {copy.publishRequest}
              </button>
            </form>
          </div>
        </div>
      )}

      {activeTab === "bookings" && (
        <div className="rounded-xl border border-kinly-border bg-white p-5 space-y-4">
          <h2 className="text-lg font-semibold text-kinly-ink">{copy.bookings}</h2>
          {bookings.length === 0 ? (
            <p className="text-sm text-kinly-slate">{copy.noData}</p>
          ) : (
            <div className="space-y-3">
              {bookings.map((b) => (
                <div key={b.id} className="rounded-xl border border-kinly-border p-4 space-y-2 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold">#{b.id.slice(0, 8)}</span>
                      <StatusPill status={b.status} />
                      <span className="tabular-nums font-semibold text-kinly-pine">{b.agreed_rate_egp} EGP</span>
                    </div>
                    <div className="flex items-center gap-1.5 text-xs text-kinly-slate">
                      <Clock className="h-3.5 w-3.5" />
                      {new Date(b.start_at).toLocaleDateString()} → {new Date(b.end_at).toLocaleDateString()}
                    </div>
                  </div>
                  {b.agreed_schedule && (
                    <p className="text-xs text-kinly-ink">
                      <span className="font-semibold">{copy.agreedSchedule}:</span> {b.agreed_schedule}
                    </p>
                  )}
                  {(b.status === "confirmed" || b.status === "in_progress") && (
                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => handleBookingTransition(b.id, "complete")}
                        className="rounded-lg bg-kinly-pine px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        {copy.completeBooking}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleBookingTransition(b.id, "cancel")}
                        className="rounded-lg border border-kinly-coral/40 px-3 py-1.5 text-xs font-medium text-kinly-coral"
                      >
                        {copy.cancelBooking}
                      </button>
                    </div>
                  )}
                  {b.status === "completed" && (
                    <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-kinly-border pt-2">
                      <Star className="h-4 w-4 text-amber-500" />
                      <select value={ratingScore} onChange={(e) => setRatingScore(Number(e.target.value))} className="rounded border border-kinly-border px-2 py-1 text-xs">
                        {[5, 4, 3, 2, 1].map((s) => <option key={s} value={s}>{s}/5</option>)}
                      </select>
                      <input
                        placeholder={lang === "ar" ? "تعليق اختياري..." : "Optional review note..."}
                        value={ratingComment}
                        onChange={(e) => setRatingComment(e.target.value)}
                        className="flex-1 rounded border border-kinly-border px-2.5 py-1 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => handleSubmitRating(b.id)}
                        className="rounded-lg bg-kinly-pine px-3 py-1 text-xs font-semibold text-white"
                      >
                        {copy.rateCaregiver}
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "directory" && (
        <div className="rounded-xl border border-kinly-border bg-white p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-kinly-ink">{copy.directory} ({caregivers.length})</h2>
            <span className="inline-flex items-center gap-1.5 text-xs text-kinly-pine">
              <ShieldAlert className="h-4 w-4" />
              {lang === "ar" ? "يظهر الموثقون فقط — بدون مستندات هوية" : "Admin-verified only — ID documents never exposed"}
            </span>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
            {caregivers.map((cg) => (
              <div key={cg.id} className="rounded-xl border border-kinly-border p-4 text-sm space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-kinly-ink">{cg.full_name}</span>
                  <StatusPill status={cg.verification_status} />
                </div>
                <div className="text-xs text-kinly-slate tabular-nums">
                  {cg.area}, {cg.governorate} · {cg.experience_years}y · {cg.hourly_fee_egp} EGP/h · ★ {cg.rating_avg}
                </div>
                <div className="flex flex-wrap gap-1">
                  {cg.specialties.map((s) => (
                    <span key={s} className="rounded bg-kinly-porcelain px-2 py-0.5 text-[11px] text-kinly-slate">
                      {s.replace(/_/g, " ")}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === "messages" && <MessagingPanel lang={lang} user={user} />}
    </div>
  );
}
