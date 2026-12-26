/**
 * Public Kinly Backend OpenAPI DTOs (/api/v1/*).
 * Strictly distinct from internal microservice schemas (matching:8001 / fee:8003).
 */

export type Lang = "ar" | "en";
export type Role = "family" | "caregiver" | "admin";
export type SourceMode = "external_service" | "external_rule_fallback" | "external_llm" | "baseline_fallback";

export interface User {
  id: string;
  role: Role;
  full_name: string;
  phone: string;
  email: string;
  language: Lang;
  email_verified: boolean;
  phone_verified: boolean;
  is_active: boolean;
  is_suspended: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  dev_verification_code?: string | null;
}

export interface Medication {
  id: string;
  care_file_id: string;
  name: string;
  dose: string;
  schedule: string;
  status: "active" | "changed" | "discontinued";
  effective_date?: string | null;
  notes?: string | null;
}

export interface CareFile {
  id: string;
  external_ref?: string | null;
  family_id: string;
  patient_pseudonym: string;
  patient_age_band: "under-60" | "60-69" | "70-79" | "80-89" | "90+";
  conditions: string[];
  mobility_level: "independent" | "needs_some_support" | "needs_substantial_support";
  care_complexity: "low" | "medium" | "high";
  preferred_language: string;
  area: string;
  governorate: string;
  allergies?: string | null;
  routine_notes?: string | null;
  special_instructions?: string | null;
  consent_flag: boolean;
  consent_recorded_at: string;
  consent_version: string;
  medications: Medication[];
  created_at: string;
}

export interface AccessGrant {
  id: string;
  care_file_id: string;
  caregiver_id: string;
  booking_id?: string | null;
  starts_at: string;
  expires_at: string;
  revoked_at?: string | null;
  revoke_reason?: string | null;
  is_currently_active: boolean;
}

export interface CaregiverProfile {
  id: string;
  user_id: string;
  external_ref?: string | null;
  full_name?: string | null;
  area: string;
  governorate: string;
  area_tier: "A" | "B" | "C";
  experience_years: number;
  specialties: string[];
  certifications: string[];
  available_days: string[];
  available_shift_types: string[];
  languages: string[];
  hourly_fee_egp: string;
  bio?: string | null;
  verification_status: "unsubmitted" | "pending" | "resubmission_required" | "verified" | "rejected";
  verification_rejection_reason?: string | null;
  is_verified: boolean;
  rating_avg: string;
  rating_count: number;
  response_rate: string;
  past_case_count: number;
}

export interface VerificationDocument {
  id: string;
  caregiver_id: string;
  document_type: "syndicate_id" | "national_id";
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  status: string;
  review_reason?: string | null;
  reviewed_at?: string | null;
  purged_at?: string | null;
  created_at: string;
}

export interface AdminVerificationSubmission {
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
}

export interface CareRequest {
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
  requested_shift_type: "day" | "night" | "overnight" | "flexible";
  hours_per_shift: number;
  required_skills: string[];
  max_distance_km: number;
  budget_egp: string;
  urgency: "standard" | "soon" | "urgent";
  notes?: string | null;
  status: "open" | "matched" | "closed" | "cancelled";
  created_at: string;
}

export interface Offer {
  id: string;
  request_id: string;
  caregiver_id: string;
  rate_egp: string;
  proposed_schedule?: string | null;
  message?: string | null;
  fee_signal?: "below" | "within" | "above" | null;
  status: "pending" | "accepted" | "declined" | "withdrawn";
  created_at: string;
}

export interface Booking {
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
  status: "confirmed" | "in_progress" | "completed" | "cancelled";
  created_at: string;
}

export interface MatchCandidate {
  caregiver_id: string;
  external_ref?: string | null;
  full_name?: string | null;
  area: string;
  hourly_fee_egp: string;
  rating_avg: string;
  score: number;
  rank: number;
  reasons: string[];
}

export interface MatchResponse {
  care_request_id: string;
  model_version: string;
  source_mode: SourceMode;
  eligible_count: number;
  total_verified_evaluated: number;
  disclaimer: string;
  fallback_reason?: string | null;
  results: MatchCandidate[];
}

export interface PriceDriver {
  factor: string;
  impact_egp: number;
  description: string;
}

export interface PriceResponse {
  low: number;
  median: number;
  high: number;
  currency: "EGP";
  signal: "below" | "within" | "above";
  compared_amount_egp?: number | null;
  area_median_baseline_egp?: number | null;
  drivers: PriceDriver[];
  notes: string[];
  model_version: string;
  source_mode: SourceMode;
  fallback_reason?: string | null;
  disclaimer: string;
}

export interface HandoffStatement {
  text: string;
  source_note_ids: string[];
}

export interface HandoffResponse {
  handoff_id: string;
  care_file_id: string;
  language: Lang;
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
  source_mode: SourceMode;
  disclaimer: string;
  created_at: string;
}

export interface CareHistoryResponse {
  care_file_id: string;
  patient_pseudonym: string;
  total_visits: number;
  total_items: number;
  timeline: Array<{
    item_type: "visit_note" | "medication" | "handoff_summary";
    item_id: string;
    external_ref?: string | null;
    occurred_at: string;
    summary: string;
    details: Record<string, unknown>;
  }>;
}

export interface NotificationItem {
  id: string;
  notification_type: string;
  title_en: string;
  title_ar: string;
  body_en: string;
  body_ar: string;
  is_read: boolean;
  created_at: string;
}

export interface Conversation {
  id: string;
  family_id: string;
  caregiver_id: string;
  request_id?: string | null;
  booking_id?: string | null;
  last_message_at?: string | null;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  sender_id: string;
  content: string;
  created_at: string;
}
