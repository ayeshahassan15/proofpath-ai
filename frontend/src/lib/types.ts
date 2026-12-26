// Shapes returned by the ProofPath API (only the fields the UI uses).

export type SkillStatus =
  | "not_assessed"
  | "self_reported"
  | "evidence_submitted"
  | "partially_demonstrated"
  | "demonstrated"
  | "independently_reviewed";

export const STATUS_ORDER: SkillStatus[] = [
  "not_assessed",
  "self_reported",
  "evidence_submitted",
  "partially_demonstrated",
  "demonstrated",
  "independently_reviewed",
];

export type User = {
  id: string;
  email: string;
  name: string;
  email_verified: boolean;
  /** True while the server still wants the emailed code before it lets this account in. */
  email_verification_required: boolean;
  roles: string[];
  is_demo: boolean;
  onboarding_completed: boolean;
  ui_language: string;
  explanation_language: string;
  created_at: string;
};

export type Track = { id: string; slug: string; name: string; summary: string; level: string; skill_count: number; core_skill_count: number };

export type CatalogSkill = {
  id: string;
  slug: string;
  name: string;
  description: string;
  category: string;
  category_name: string;
  levels: Record<string, string>;
  evidence_requirements: string[];
  assessment_criteria: string[];
  prerequisites: string[];
};

export type Evidence = {
  id: string;
  source_type: string;
  source_id: string | null;
  title: string;
  description: string | null;
  url: string | null;
  strength: string;
  score: number | null;
  details: Record<string, unknown>;
  created_at: string;
};

export type UserSkill = {
  id: string;
  skill: { id: string; slug: string; name: string; category: string };
  status: SkillStatus;
  self_reported: boolean;
  self_reported_level: number | null;
  demonstrated_level: number | null;
  best_score: number | null;
  confidence: number;
  verification_method: string | null;
  last_verified_at: string | null;
  status_reason: string | null;
  updated_at: string;
  in_target_track?: boolean;
  evidence?: Evidence[];
  definition?: { description: string; levels: Record<string, string>; evidence_requirements: string[]; assessment_criteria: string[] };
};

export type GapSkill = {
  slug: string;
  name: string;
  importance: number;
  target_level: number;
  is_core: boolean;
  status: SkillStatus;
  evidence_weight: number;
  performance_factor: number;
  recency_factor: number;
  level_factor: number;
  prerequisite_factor: number;
  score: number;
  contribution: number;
  gap_severity: "none" | "low" | "medium" | "high" | "critical";
  next_action: string;
  weak_prerequisites: string[];
  evidence_count: number;
};

export type GapAnalysis = {
  track: { id: string; slug: string; name: string } | null;
  readiness: { overall: number; core_coverage: number; met_count: number; total: number; skills: GapSkill[] } | null;
  sequence?: string[];
  formula?: string;
  disclaimer?: string;
  [k: string]: unknown;
};

export type ChallengeSummary = {
  id: string;
  title: string;
  description: string;
  challenge_type: string;
  difficulty: number;
  time_estimate_minutes: number | null;
  skill: { slug: string; name: string };
  is_ai_generated: boolean;
  is_personal: boolean;
  best_score: number | null;
};

export type QuizQuestion = { id: string; text: string; topic?: string; code?: string | null; options?: { id: string; text: string }[] };

export type Challenge = ChallengeSummary & {
  learning_objective: string | null;
  instructions: string;
  starter_code: string | null;
  language: string | null;
  /** Answer options; for a quiz these are its questions. */
  options: QuizQuestion[];
  files: { name: string; content?: string }[];
  deliverables: string[];
  hint_count: number;
  reference_concepts: string[];
  visible_tests: { name: string; code?: string; input?: unknown; expected?: unknown }[];
  rubric: { criterion: string; description: string; weight: number; method?: string }[];
  generated_by: string;
  hidden_test_count: number;
};

/** A challenge as its page gets it: the question itself is empty until an attempt is running. */
export type ChallengePage = Challenge & {
  time_limit_minutes: number;
  in_progress: boolean;
  tries: number;
  retry_at: string | null;
  other_challenge_id: string | null;
};

export type StartedAttempt = { attempt_id: string; seconds_left: number; hints: string[]; challenge: ChallengePage };

export type AttemptResult = {
  attempt_id: string;
  status: string;
  challenge: Challenge;
  score: number | null;
  passed: boolean | null;
  outcome: string | null;
  criteria: { criterion: string; score: number; weight: number; method?: string; notes?: string }[];
  test_results: { name: string; status: string; message?: string | null; hidden?: boolean }[];
  execution: Record<string, unknown> | null;
  confidence: number | null;
  evaluator: string | null;
  evaluated_at: string | null;
  feedback: {
    summary: string;
    strengths: string[];
    mistakes: { mistake: string; explanation: string }[];
    weak_areas: string[];
    next_steps: string[];
    expected_outcome: string | null;
    expected_withheld: boolean;
    language_quality_note: string | null;
    generated_by: string;
  } | null;
  submission: { answer_text: string | null; code: string | null; selected_option: string | null } | null;
  next: { difficulty: number; action: string; reason: string } | null;
  evidence_note: string | null;
  hints_used?: number;
  try_number?: number;
  other_challenge_id?: string | null;
  hints?: string[];
  challenge_id?: string;
};

export type Resource = {
  id: string;
  title: string;
  url: string;
  source: string;
  type: string;
  language: string;
  level: number;
  free: boolean;
  skills: string[];
  description: string;
  minutes: number | null;
  license: string | null;
  progress: string | null;
};

export type Milestone = {
  id: string;
  position: number;
  title: string;
  objective: string;
  skill_slugs: string[];
  exercises: { title: string; difficulty: number; challenge_id: string }[];
  checkpoint: { why: string; skill: string; criteria: string[]; difficulty: number; pass_score: number } | null;
  estimated_hours: number;
  target_week: number;
  status: "todo" | "in_progress" | "done" | "skipped";
  adaptation_note: string | null;
  completed_at: string | null;
  resources: Resource[];
};

export type LearningPath = {
  id: string;
  title: string;
  objective: string;
  status: string;
  weekly_hours: number;
  version: number;
  generated_by: string;
  track: { slug: string; name: string } | null;
  rationale: {
    text: string;
    summary?: { weeks: number; skills: string[]; total_hours: number; weekly_hours: number };
    adaptations?: { reason: string; at?: string; skill?: string }[];
    verification?: { issues: string[]; personalised: boolean };
  };
  created_at: string;
  progress: { done: number; total: number; percent: number };
  milestones?: Milestone[];
};

export type ProjectMilestone = {
  id: string;
  position: number;
  title: string;
  instructions: string;
  deliverables: string[];
  acceptance_criteria: string[];
  hints: string[];
  rubric: { criterion: string; description: string; weight: number }[];
  skills: string[];
  status: string;
  score: number | null;
  submissions: {
    id: string;
    status: string;
    notes: string | null;
    links: string[];
    score: number | null;
    evaluation: Record<string, unknown> | null;
    created_at: string;
  }[];
};

export type Project = {
  id: string;
  title: string;
  problem_statement: string;
  description: string;
  target_skills: string[];
  dataset_guidance: string | null;
  status: string;
  generated_by: string;
  repo_url: string | null;
  created_at: string;
  progress: { accepted: number; total: number };
  milestones?: ProjectMilestone[];
};

export type Notification = { id: string; kind: string; title: string; body: string | null; link: string | null; read: boolean; created_at: string };

export type Interview = {
  id: string;
  status: "in_progress" | "answered" | "completed";
  track: string | null;
  language: string;
  questions: { question: string; kind: "technical" | "scenario" | "behavioural"; skill: string | null }[];
  answers: string[];
  score: number | null;
  feedback: {
    summary: string;
    reviews: { score: number; good: string; improve: string; better_answer: string }[];
    next_steps: string[];
  } | null;
  generated_by: string;
  is_mock: boolean;
};

export type AiStatus = { available: boolean; reason: "not_configured" | "country" | "no_country" | null; free_plan: boolean };

export type InterviewOverview = {
  ai: AiStatus;
  track: string | null;
  daily_limit: number;
  items: { id: string; status: Interview["status"]; track: string | null; score: number | null; created_at: string }[];
};
