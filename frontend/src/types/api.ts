import type { LegacyTranscriptWord, SpeechEvidence, TranscriptWord } from '@/lib/assessment';
/**
 * Shared API payload types. Derived from backend/app routes and pydantic models
 * and from how the pages consume each field.
 */

/* ── Dashboard (/user/dashboard) ── */
export interface DashboardActivityDay {
  date: string;
  count: number;
}

export interface DashboardData {
  streak?: number;
  dailyMission?: { completed?: number; total?: number };
  bandEstimate?: { current?: number; change?: number };
  forecast?: unknown;
  heatmap?: DashboardActivityDay[];
}

/* ── Billing (/billing/usage, /trial-status) ── */
export interface UsageInfo {
  user_id?: string; // not currently returned by the backend; pages fall back to an empty string
  plan_code?: string;
  plan_name: string;
  price_vnd?: number;
  token_balance: number;
  monthly_token_used: number;
  monthly_token_limit: number;
  lifetime_token_used?: number;
  daily_trial_bonus?: number;
  costs?: { practice: number; test_start: number };
  social_reward_tokens?: number;
  facebook_rewarded?: boolean;
  x_rewarded?: boolean;
  expires_at?: string | null;
  available_token_balance?: number;
  social_reward_enabled?: boolean;
}

export interface TrialStatus {
  remaining_points: number;
  total_points: number;
}

/* ── Assessment (IELTSAssessmentResult) ── */
export interface BandScores {
  FC?: number;
  LR?: number;
  GRA?: number;
  PRON?: number;
}

export interface PhonemeScore {
  phoneme: string;
  accuracy_score?: number;
}

export interface ColorCodedWord {
  word: string;
  color?: 'green' | 'red' | 'yellow' | string;
  phonemes?: PhonemeScore[];
  [key: string]: unknown;
}

export interface AzurePronunciation {
  accuracy_score?: number | null;
  fluency_score?: number | null;
  prosody_score?: number | null;
  diagnostic_only?: boolean;
  [key: string]: unknown;
}

export interface CategoryFeedback {
  reasoning?: string;
  feedback?: string;
  solution?: string;
  [key: string]: unknown;
}

export type FeedbackJson = Partial<Record<'FC' | 'LR' | 'GRA' | 'PRON', CategoryFeedback>>;

export interface VocabularyItem {
  phrase: string;
  meaning: string;
  usage: string;
}

export interface Upgrader {
  target_band?: number | string;
  improved_sample_answer?: string;
  topic_vocabulary?: VocabularyItem[];
  [key: string]: unknown;
}

export interface IELTSAssessmentResult {
  id?: string;
  question_id?: string;
  user_id?: string;
  timestamp?: string;
  student_transcript?: string;
  is_relevant?: boolean;
  relevance_score?: number;
  azure_pronunciation?: AzurePronunciation | null;
  feedback_json?: FeedbackJson | null;
  band_scores?: BandScores;
  overall_band?: number | null;
  thought_process?: string | null;
  content_errors?: string | null;
  upgrader?: Upgrader | null;
  color_coded_transcript?: (TranscriptWord | LegacyTranscriptWord)[] | null;
  audio_url?: string | null;
}

/* ── Test sessions / report ── */
export interface TestQuestionResult {
  id: string;
  question: string;
  part: number;
  overall_band: number;
  fc_band: number;
  lr_band: number;
  gra_band: number;
  pron_band: number | null;
  student_transcript: string;
  audio_url: string | null;
  word_details: (TranscriptWord | LegacyTranscriptWord)[] | null;
  azure_pronunciation: SpeechEvidence | null;
  speech_evidence?: SpeechEvidence | null;
  feedback_json: FeedbackJson | null;
  thought_process?: string;
  content_errors?: string;
}

export interface TestReportData {
  id?: string;
  date: string;
  overallBand: number;
  type: string;
  results: TestQuestionResult[];
}

export interface TestSession {
  id: string;
  [key: string]: unknown;
}

export interface TestQuestion {
  id: string;
  question_text: string;
  part: 1 | 2 | 3;
  cue_card_json?: string;
  cueCard?: { topic: string; bullets: string[] };
}

export interface StartTestResponse {
  session: TestSession;
  questions: TestQuestion[];
}

/* ── Exam sets ── */
export interface ExamSetPublic {
  id: string;
  name: string;
  description: string;
  estimated_minutes: number;
  difficulty: 'easy' | 'medium' | 'hard';
  tag?: string;
}

export interface Topic {
  id: string;
  name: string;
  part: number;
  description?: string | null;
  order_index?: number | null;
}

/* ── Admin ── */
export interface AdminDashboardStats {
  totalUsers?: number;
  totalPractices?: number;
  totalTests?: number;
  totalTrials?: number;
  conversionRate?: number;
  avgDurationPerAnswer?: number;
  avgSatisfaction?: number;
  activeUsers7d?: number;
  retention7dPercent?: number;
  satisfactionIndex?: number;
  lowRatingCount?: number;
}

export interface AdminDashboardData {
  stats?: AdminDashboardStats;
  trends?: {
    userGrowth: { date: string; count: number }[];
    activity: { date: string; practices: number; tests: number; total?: number }[];
  };
  logic?: unknown;
  generatedAt?: string;
}

export interface AdminUser {
  id: string;
  email: string;
  full_name?: string | null;
  role?: string;
  status?: string;
  plan_code?: string;
  token_balance?: number;
  created_at?: string | null;
}

export interface PendingBillingRequest {
  id: string;
  user_id: string;
  user_email?: string | null;
  plan_code: string;
  amount_vnd?: number;
  transfer_ref?: string | null;
  duration_months?: number;
  status?: string;
  created_at: string;
}

export interface AdminUserDetail {
  user: AdminUser;
  wallet: {
    plan_code: string;
    token_balance: number;
    monthly_token_used: number;
    monthly_token_limit: number;
    expires_at?: string | null;
  };
  stats: { total_practices: number; total_tests: number };
  subscription_history: {
    id: string;
    plan_code: string;
    created_at: string;
    amount_vnd: number;
    status?: string;
  }[];
}

export interface AdminPlan {
  code: string;
  name: string;
  monthly_tokens: number;
  practice_cost: number;
  test_start_cost: number;
  daily_trial_bonus: number;
  price_vnd: number;
  price_3m?: number;
  price_6m?: number;
  price_12m?: number;
  bank_account_info?: string | null;
}

export interface TokenAllocationRow {
  id: string;
  admin_email?: string | null;
  recipient_email?: string | null;
  amount: number;
  reason?: string | null;
  created_at?: string | null;
}
