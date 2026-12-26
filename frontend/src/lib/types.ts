// Shapes returned by the Kinly API (FastAPI backend, /api/v1). Money fields arrive as decimal strings.

export type Role = "family" | "caregiver" | "admin";

export type User = {
  id: string;
  role: string;
  full_name: string;
  phone: string;
  email: string;
  language: string;
  email_verified: boolean;
  phone_verified: boolean;
  is_active: boolean;
  is_suspended: boolean;
  created_at: string;
};

export type AuthTokens = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: User;
  dev_verification_code?: string | null;
};

export type Paginated<T> = { items: T[]; total: number; limit: number; offset: number };

export type Medication = {
  id: string;
  care_file_id: string;
  name: string;
  dose: string;
  schedule: string;
  status: string;
  effective_date: string | null;
  notes: string | null;
};

export type CareFile = {
  id: string;
  external_ref?: string | null;
  family_id: string;
  patient_pseudonym: string;
  patient_age_band: string;
  conditions: string[];
  mobility_level: string;
  care_complexity: string;
  preferred_language: string;
  area: string;
  governorate: string;
  allergies: string | null;
  dietary_notes: string | null;
  routine_notes: string | null;
  comfort_notes: string | null;
  special_instructions: string | null;
  consent_flag: boolean;
  consent_recorded_at: string;
  consent_version: string;
  medications?: Medication[];
  created_at: string;
  updated_at: string;
};

export type AccessGrant = {
  id: string;
  care_file_id: string;
  caregiver_id: string;
  booking_id: string | null;
  starts_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoke_reason: string | null;
  is_currently_active?: boolean;
};

export type CareRequest = {
  id: string;
  external_ref?: string | null;
  care_file_id: string;
  family_id: string;
  area: string;
  governorate: string;
  area_tier: string;
  start_date: string;
  end_date: string;
  requested_days: string[];
  requested_shift_type: string;
  hours_per_shift: number;
  required_skills: string[];
  max_distance_km: number;
  budget_egp: string;
  urgency: string;
  notes: string | null;
  status: string;
  created_at: string;
};

export type Caregiver = {
  id: string;
  user_id: string;
  full_name?: string | null;
  area: string;
  governorate: string;
  area_tier: string;
  experience_years: number;
  specialties: string[];
  certifications: string[];
  available_days: string[];
  available_shift_types: string[];
  languages: string[];
  hourly_fee_egp: string;
  bio: string | null;
  past_cases_summary: string | null;
  verification_status: string;
  is_verified?: boolean;
  rating_avg: string;
  rating_count: number;
  response_rate: string;
  past_case_count: number;
  verification_rejection_reason?: string | null;
};

export type VerificationDocument = {
  id: string;
  caregiver_id: string;
  document_type: string;
  original_filename: string;
  file_size_bytes: number;
  status: string;
  review_reason?: string | null;
  purged_at?: string | null;
  created_at: string;
};

export type Invitation = {
  id: string;
  request_id: string;
  caregiver_id: string;
  message: string | null;
  status: string;
  created_at: string;
};

export type Offer = {
  id: string;
  request_id: string;
  caregiver_id: string;
  rate_egp: string;
  proposed_schedule: string | null;
  message: string | null;
  fee_signal: string | null;
  status: string;
  created_at: string;
};

export type Booking = {
  id: string;
  request_id: string;
  offer_id: string;
  care_file_id: string;
  family_id: string;
  caregiver_id: string;
  start_at: string;
  end_at: string;
  agreed_rate_egp: string;
  agreed_schedule?: string | null;
  status: string;
  completed_at: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  created_at: string;
};

export type BookingAccept = {
  booking: Booking;
  offer: Offer;
  access_starts_at?: string;
  access_expires_at: string;
  conversation_id: string;
};

export type VisitNote = {
  id: string;
  red_flags: string[];
  urgency_level: string;
  red_flag_disclaimer?: string | null;
};

export type TimelineItem = {
  item_type: "visit_note" | "medication" | "handoff_summary";
  item_id: string;
  external_ref?: string | null;
  occurred_at: string;
  summary: string;
  details: Record<string, unknown>;
};

export type CareHistory = {
  care_file_id: string;
  patient_pseudonym: string;
  total_visits: number;
  total_items: number;
  timeline: TimelineItem[];
};

export type Rating = {
  id: string;
  booking_id: string;
  caregiver_id: string;
  score: number;
  comment: string | null;
  created_at: string;
};

export type Conversation = {
  id: string;
  family_id: string;
  caregiver_id: string;
  request_id: string | null;
  booking_id: string | null;
  last_message_at: string | null;
  created_at: string;
};

export type ChatMessage = {
  id: string;
  conversation_id: string;
  sender_id: string;
  content: string;
  read_at: string | null;
  created_at: string;
};

export type Notification = {
  id: string;
  notification_type: string;
  title_en: string;
  title_ar: string;
  body_en: string;
  body_ar: string;
  entity_type: string | null;
  entity_id: string | null;
  is_read: boolean;
  created_at: string;
};

export type MatchCandidate = {
  caregiver_id: string;
  full_name?: string | null;
  area: string;
  hourly_fee_egp: string;
  rating_avg: string;
  score: number;
  rank: number;
  reasons: string[];
};

export type MatchResult = {
  care_request_id: string;
  model_version: string;
  source_mode: string;
  eligible_count: number;
  total_verified_evaluated: number;
  disclaimer: string;
  fallback_reason?: string | null;
  results: MatchCandidate[];
};

export type PriceDriver = { factor: string; impact_egp: number; description: string };

export type PriceResult = {
  low: number;
  median: number;
  high: number;
  currency?: string;
  signal: "below" | "within" | "above";
  compared_amount_egp?: number | null;
  drivers: PriceDriver[];
  notes?: string[];
  model_version: string;
  source_mode: string;
  fallback_reason?: string | null;
  disclaimer: string;
};

export type HandoffStatement = { text: string; source_note_ids?: string[] };

export type Handoff = {
  handoff_id: string;
  care_file_id: string;
  language: string;
  window: number;
  current_status: HandoffStatement[];
  medication_changes: HandoffStatement[];
  watch_items: HandoffStatement[];
  changes_since_last_visit: HandoffStatement[];
  open_questions: HandoffStatement[];
  sources: string[];
  valid_source_reference_rate: number;
  pii_redactions_count: number;
  model_version: string;
  source_mode: string;
  disclaimer: string;
  created_at: string;
};

export type AdminVerification = {
  caregiver_id: string;
  user_id: string;
  full_name: string;
  email: string;
  area: string;
  governorate: string;
  experience_years: number;
  verification_status: string;
  verification_rejection_reason?: string | null;
  documents: VerificationDocument[];
};

export type SignedUrl = { signed_url: string; expires_in_seconds: number };

export type ModerationReport = {
  id: string;
  reporter_user_id: string;
  target_user_id: string;
  booking_id: string | null;
  category: string;
  description: string;
  status: string;
  resolution_notes: string | null;
  created_at: string;
};

export type AuditLog = {
  id: string;
  actor_role: string | null;
  action: string;
  resource_type: string;
  outcome: string;
  created_at: string;
};

export type AdminStats = {
  users_by_role: Record<string, number>;
  caregivers_by_verification_status: Record<string, number>;
  requests_by_status: Record<string, number>;
  bookings_by_status: Record<string, number>;
  total_visits_logged: number;
  average_platform_rating: number | string | null;
  open_moderation_reports: number;
};

export type MlFeatureStats = {
  total_invocations: number;
  external_learned_count?: number;
  external_rule_fallback_count?: number;
  baseline_fallback_count?: number;
  latency_ms_p50: number | null;
  latency_ms_p95: number | null;
  validation_failure_rate: number | null;
  fallback_rate: number | null;
  error_rate: number | null;
};

export type MlMonitoring = { features: Record<string, MlFeatureStats>; sample_window_size: number };
