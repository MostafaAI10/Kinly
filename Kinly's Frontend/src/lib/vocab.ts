// Controlled vocabularies, mirroring backend/app/core/vocabularies.py so the API accepts every value.

export const AREAS: { area: string; governorate: string }[] = [
  ["Nasr City", "Cairo"],
  ["Heliopolis", "Cairo"],
  ["Maadi", "Cairo"],
  ["New Cairo", "Cairo"],
  ["Zamalek", "Cairo"],
  ["Shubra", "Cairo"],
  ["Ain Shams", "Cairo"],
  ["Helwan", "Cairo"],
  ["Dokki", "Giza"],
  ["Mohandessin", "Giza"],
  ["6th of October", "Giza"],
  ["Haram", "Giza"],
  ["Faisal", "Giza"],
  ["Sheikh Zayed", "Giza"],
  ["Zagazig", "Sharqia"],
  ["10th of Ramadan", "Sharqia"],
  ["Mansoura", "Dakahlia"],
  ["Tanta", "Gharbia"],
  ["Alexandria East", "Alexandria"],
  ["Alexandria West", "Alexandria"],
  ["Ismailia", "Ismailia"],
  ["Suez", "Suez"],
  ["Faiyum", "Faiyum"],
  ["Beni Suef", "Beni Suef"],
  ["Minya", "Minya"],
].map(([area = "", governorate = ""]) => ({ area, governorate }));

export const AREA_NAMES = AREAS.map((a) => a.area);

export const SKILLS = [
  "mobility_support",
  "personal_care",
  "medication_reminders",
  "dementia_care",
  "postoperative_support",
  "vital_sign_recording",
  "companionship",
  "feeding_support",
  "wound_dressing_basic",
  "night_supervision",
];

export const CONDITIONS = [
  "mobility_limitation",
  "memory_support_need",
  "diabetes_monitoring",
  "hypertension_monitoring",
  "postoperative_recovery",
  "frailty_support",
  "multiple_medications",
  "limited_independence",
];

export const CERTIFICATIONS = [
  "basic_nursing",
  "first_aid",
  "elderly_care",
  "infection_control",
  "caregiver_training",
];

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const SHIFT_TYPES = ["day", "night", "overnight", "flexible"];
export const MOBILITY_LEVELS = ["independent", "needs_some_support", "needs_substantial_support"];
export const COMPLEXITY_LEVELS = ["low", "medium", "high"];
export const AGE_BANDS = ["under-60", "60-69", "70-79", "80-89", "90+"];
export const URGENCY_LEVELS = ["standard", "soon", "urgent"];
export const LANGUAGES = ["Arabic", "English"];
export const MEDICATION_STATUSES = ["active", "changed", "discontinued"];
export const VISIT_EVENT_TYPES = [
  "routine_visit",
  "mobility_observation",
  "meal_support",
  "medication_reminder",
  "sleep_observation",
  "mood_observation",
  "vital_recording",
  "family_update",
  "shift_handover",
];
export const VISIT_STATUS_TAGS = ["unchanged", "improved", "needs_follow_up", "not_recorded"];
export const REPORT_CATEGORIES = [
  "identity_concern",
  "no_show",
  "unprofessional_conduct",
  "privacy_breach",
  "billing_dispute",
  "other",
];
