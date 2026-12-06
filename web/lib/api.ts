import "server-only";
import fs from "node:fs";
import path from "node:path";
import { ApiError, type AiInfo, type Government, type Upcoming, type MajorChange, type Board, type Claim, type Coverage, type DonationsSummary, type Issue, type JurisdictionSummary, type PromiseDetail,
  type PromiseSummary, type Sort, type Timeline, type Zoom } from "./types";

export * from "./types";

// ---------------------------------------------------------------------------
// Data source: the site is pre-built from data/snapshot.json, which the scheduled
// update run (python -m ptracker.cli update) regenerates. No server is needed.
// ---------------------------------------------------------------------------

export interface Methodology { version: string; rules_version: string; formula: string; weights: Record<string, number>;
  type_scores: Record<string, number>; bands: { min: number; label: string }[] }

interface Snapshot {
  generated: string;
  jurisdictions: JurisdictionSummary[];
  promises: Record<string, PromiseDetail>;
  boards: Record<string, Board>;
  timelines: Record<string, Record<Zoom, Timeline>>;
  methodology: Methodology;
  donations?: Record<string, DonationsSummary>;
  issues?: Issue[];
  governments?: Record<string, Government[]>;
  upcoming?: Record<string, Upcoming[]>;
  changes?: Record<string, MajorChange[]>;
  coverage?: Coverage;
  claims?: Claim[];
  ai?: AiInfo;
}

let cache: Snapshot | null = null;
export function snapshot(): Snapshot {
  if (!cache) {
    const file = process.env.SNAPSHOT_PATH ?? path.join(process.cwd(), "data", "snapshot.json");
    cache = JSON.parse(fs.readFileSync(file, "utf8")) as Snapshot;
  }
  return cache;
}

const notFound = (what: string) => { throw new ApiError(404, `${what} not found`); };

export const api = {
  generated: () => snapshot().generated,
  jurisdictions: async () => snapshot().jurisdictions,
  jurisdiction: async (code: string) => snapshot().jurisdictions.find((j) => j.code === code) ?? notFound(code),
  board: async (code: string) => snapshot().boards[code] ?? notFound(code),
  timelines: async (code: string) => snapshot().timelines[code] ?? notFound(code),
  promises: async (q: { jurisdiction?: string } = {}) =>
    Object.values(snapshot().promises).filter((p) => !q.jurisdiction || p.jurisdiction === q.jurisdiction),
  promise: async (id: string) => snapshot().promises[id] ?? notFound(id),
  methodology: async () => snapshot().methodology,
  issues: async (): Promise<Issue[]> => snapshot().issues ?? [],
  governments: async (code: string): Promise<Government[]> => snapshot().governments?.[code] ?? [],
  upcoming: async (code: string): Promise<Upcoming[]> => snapshot().upcoming?.[code] ?? [],
  changes: async (code: string): Promise<MajorChange[]> => snapshot().changes?.[code] ?? [],
  coverage: async (): Promise<Coverage> => snapshot().coverage ?? { by: "outlet", min_articles: 20, average_net: {}, groups: [] },
  claims: async (): Promise<Claim[]> => snapshot().claims ?? [],
  ai: async (): Promise<AiInfo> => snapshot().ai ?? { enabled: false, model: "", prompt_version: "", sources_read: 0, claims: 0, spent_usd_total: 0 },
  donations: async (code: string): Promise<DonationsSummary> => snapshot().donations?.[code] ??
    { jurisdiction: code, source: null, fallback: false, years: [], parties: [], register_url: null, threshold_note: null },
};

// Client-side sorting (same rules as the backend's timeline.SORTS)
export function sortPromises<T extends PromiseSummary>(items: T[], sort: Sort): T[] {
  const far = "9999-12-31", none = "0000-01-01";
  const by: Record<Sort, (a: T, b: T) => number> = {
    newest: (a, b) => b.made_on.localeCompare(a.made_on),
    oldest: (a, b) => a.made_on.localeCompare(b.made_on),
    deadline: (a, b) => (a.deadline ?? far).localeCompare(b.deadline ?? far),
    overdue: (a, b) => b.days_overdue - a.days_overdue,
    cost: (a, b) => (b.cost_aud ?? 0) - (a.cost_aud ?? 0),
    reliability: (a, b) => (b.confidence ?? 0) - (a.confidence ?? 0),
    recently_moved: (a, b) => (b.last_change ?? none).localeCompare(a.last_change ?? none),
  };
  return [...items].sort(by[sort]);
}
