// Shared types and constants. Safe to import from client components (no Node APIs).

export type BoardColumnName =
  | "Not started" | "In progress" | "Partly delivered" | "Delivered" | "Stalled" | "Off track";

export interface JurisdictionSummary {
  code: string;
  name: string;
  kind: "federal" | "state" | "territory";
  government: { label: string; party: string; colour: string; leader: string | null; since: string } | null;
  opposition: { party: string | null; leader: string | null };
  crossbench_note: string | null;
  scorecard: Record<BoardColumnName, number>;
  total: number;
  pace: { delivered_pct: number | null; term_elapsed_pct: number | null };
}

export interface Milestone { type: string; date: string; label: string | null }

export interface PromiseSummary {
  in_government: boolean;
  past_government?: string | null;   // label of the ended term the promise belongs to
  last_activity: string;
  inactive_days: number;
  id: string;
  title: string;
  jurisdiction: string;
  party: string;
  portfolio: string | null;
  topics: string[];
  issues: string[];
  origin: string | null;
  is_aspiration: boolean;
  made_on: string;
  deadline: string | null;
  cost_aud: number | null;
  status: string;
  board_column: BoardColumnName;
  outcome: string | null;
  delivered_on: string | null;
  last_change: string | null;
  days_overdue: number;
  confidence: number | null;
  confidence_band: string | null;
  needs_primary_source: boolean;
  tried_elsewhere: string[];
  milestones: Milestone[];
}

export interface Flag { type: string; label: string; detail: string; source_url?: string | null }

export interface Evidence {
  id: number;
  title: string;
  url: string;
  publisher: string | null;
  kind: string;
  published_at: string | null;
  reliability: number | null;
  band: string | null;
  layer: 1 | 2 | 3;
  stance: "supports" | "contradicts" | "context" | "cancellation";
  breakdown: { factors: Record<"T" | "I" | "H" | "C" | "X" | "F", number>; method_version: string } | null;
  flags: Flag[];
  summary: string | null;
  label: string | null;
  government_claim: boolean;
  relation: string | null;
  ai_summary: string | null;
  ai_quote: string | null;
  figures: { label: string; value: number; unit: string; kind: string }[];
  outlet?: {
    id: string; name: string; funding_model: string | null;
    owner_chain: { entity: string; stake: string | null; note?: string }[];
    commercial_interests: { description: string; flag?: string; from?: string | null; to?: string | null }[];
    track_record_reviewed: boolean;
  };
  author?: { name: string; beat: string | null; corrections_3y: number; findings_upheld_3y: number; factcheck_negative_3y: number };
}

export interface Comparison {
  country: string; policy: string; years: string; still_running: boolean; similarity: "High" | "Medium" | "Low";
  similarity_notes: string; what_happened: string; verdict: string; key_difference: string;
  scope: "international" | "state"; origin: "hand" | "automatic"; cited_text: string | null; checker_note: string | null;
  source: { title: string; url: string; reliability: number | null } | null;
}

export type Grade = "A" | "B" | "C" | "D";

export interface Claim {
  id: number; text: string; quote: string; party: string | null; promise_id: string | null;
  type: "causal" | "outcome"; direction: "credit" | "blame" | "neutral"; grade: Grade; grade_label: string;
  evidence_cited: string; evidence_ref: string | null; checker_note: string | null; context_note: string | null;
  source: { id: number; title: string; url: string; publisher: string | null; kind: string; published_at: string | null;
            outlet?: string };
}

export interface Issue { id: string; name: string; description: string | null; origin: string; promises: number }

export interface CoverageGroup {
  key: string; name: string; outlet_id: string | null; articles: number; enough: boolean; summary_only: number;
  parties: { party: string; articles: number; favourable: number; neutral: number; unfavourable: number;
             net: number; vs_average: number }[];
  framing: Record<string, number>; framing_per_10: number; claims: Record<Grade, number>;
  evidence_backed_pct: number | null;
}

export interface Coverage { by: string; min_articles: number; average_net: Record<string, number>; groups: CoverageGroup[] }

export interface AiInfo { enabled: boolean; model: string; prompt_version: string; sources_read: number; claims: number;
  spent_usd_total: number }

export const FRAMING_LABELS: Record<string, { label: string; detail: string }> = {
  cost_without_benefit: { label: "Cost without benefit", detail: "Reports what something costs without its expected benefits or what it replaces." },
  benefit_without_cost: { label: "Benefit without cost", detail: "Reports benefits or sale proceeds without the costs, risks or income given up." },
  timing_as_cause: { label: "Timing as cause", detail: "Says a policy caused something only because one came after the other." },
  ignores_wider_trend: { label: "Ignores the wider trend", detail: "Credits or blames a government without checking whether the same happened elsewhere." },
  loaded_language: { label: "Loaded language", detail: "Emotive words in place of facts." },
  unnamed_sources: { label: "Unnamed sources", detail: "A key claim rests on sources that aren't named." },
  one_side_only: { label: "One side only", detail: "Presents only one side of a contested question." },
};

export const RELATION_LABELS: Record<string, string> = {
  progress: "Reports progress", delivered_claim: "Says it's delivered", setback: "Reports a setback",
  cancellation: "Says it's cancelled", government_claim: "Government's own claim", mention: "Mentions it",
  promise_made: "Reports the promise", not_about: "Not about this promise",
};

export interface PromiseDetail extends PromiseSummary {
  claims: Claim[];
  evidence_summary: { worked: number; did_not_work: number; unsupported: number };
  similar_elsewhere: { id: string; title: string; jurisdiction: string; party: string; status: string; made_on: string }[];
  quote: string | null;
  made_at_url: string | null;
  target_metric: string | null;
  target_value: number | null;
  changes?: MajorChange[];
  status_history: { status: string; outcome: string | null; date: string; reason: string; approved_by: string; automatic: boolean }[];
  evidence: Evidence[];
  comparisons: Comparison[];
  metrics: { id: string; name: string; unit: string; publisher: string; government_reported: boolean;
             points: { date: string; value: number; label: string | null }[] }[];
}

export interface Board { jurisdiction: string; columns: { name: BoardColumnName; items: PromiseSummary[] }[];
  lanes: string[]; what_moved: PromiseSummary[] }

export interface TimelineRow { id: string; title: string; lane?: string | null; status: string; start: number; end: number;
  deadline?: number | null; milestones?: { type: string; x: number; label: string | null }[];
  delivery_rate?: number | null; promises?: number; party?: string; leader?: string | null }

export interface Timeline { zoom: Zoom; today: number; ticks: { key: string; label: string; x: number }[]; rows: TimelineRow[];
  groups?: { key: string; label: string; counts: Record<string, number>; promise_ids: string[] }[] }

export const ZOOMS = ["month", "quarter", "fy", "year", "term", "decade"] as const;
export type Zoom = (typeof ZOOMS)[number];
export const ZOOM_LABELS: Record<Zoom, string> = {
  month: "Month", quarter: "Quarter", fy: "Financial year", year: "Year", term: "Term", decade: "Decade",
};
export const SORTS = ["overdue", "deadline", "newest", "oldest", "cost", "reliability", "recently_moved"] as const;
export type Sort = (typeof SORTS)[number];

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}


export interface DonationYear {
  total_reported: number | null;
  itemised: number;
  undisclosed: number | null;
  by_type: { type: string; amount: number }[];
  by_sector: { sector: string; amount: number }[];
  top_donors: { name: string; amount: number; sector: string; types: string[] }[];
  organisations: number;
  individuals: { count: number; amount: number };
}

export interface DonationsSummary {
  jurisdiction: string;
  source: string | null;
  fallback: boolean;
  years: string[];
  parties: { party: string; name: string; short: string; colour: string; years: Record<string, DonationYear> }[];
  register_url: string | null;
  threshold_note: string | null;
}

export interface Government {
  id: number; label: string; party: string; leader: string | null; start: string; end: string | null;
  current: boolean; promises: number; delivered_pct: number | null;
  promise_list: { id: string; title: string; status: string }[];
}

export interface Upcoming {
  title: string; kind: "bill" | "change" | "plan"; stage: string | null; summary: string | null; url: string | null;
  introduced_on: string | null; passed_on: string | null; starts_on: string | null; checked_on: string | null;
  promise: { id: string; title: string } | null; passed: boolean;
}

export type ChangeRelation = "keeps" | "partly" | "breaks" | "not-promised";
export interface MajorChange {
  title: string; date: string | null; summary: string | null; url: string | null; checked_on: string | null;
  relation: ChangeRelation; relation_label: string; government: string | null;
  promise: { id: string; title: string; status: string | null } | null;
}
