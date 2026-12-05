export const PARTY: Record<string, { short: string; name: string; colour: string; ink: string }> = {
  alp: { short: "ALP", name: "Labor", colour: "#D4302A", ink: "#FFFFFF" },
  lib: { short: "LIB", name: "Liberal", colour: "#1E4FA3", ink: "#FFFFFF" },
  nat: { short: "NAT", name: "Nationals", colour: "#2F6B3A", ink: "#FFFFFF" },
  lnp: { short: "LNP", name: "Liberal National", colour: "#1E4FA3", ink: "#FFFFFF" },
  clp: { short: "CLP", name: "Country Liberal", colour: "#E3791C", ink: "#0F1B2D" },
  grn: { short: "GRN", name: "Greens", colour: "#3F9A44", ink: "#FFFFFF" },
  onp: { short: "ON", name: "One Nation", colour: "#F2B705", ink: "#0F1B2D" },
  ind: { short: "IND", name: "Independent", colour: "#3A9A9A", ink: "#FFFFFF" },
};

export const party = (id: string | null | undefined) =>
  (id && PARTY[id]) || { short: "—", name: "Unknown", colour: "#9AA4B2", ink: "#0F1B2D" };

// Board column → CSS custom property suffix (see globals.css)
export const STATUS_KEY: Record<string, string> = {
  "Not started": "none", "In progress": "prog", "Partly delivered": "part", "Delivered": "done",
  "Stalled": "stall", "Off track": "bad", "Broken": "bad", "Cancelled": "bad", "Quietly dropped": "bad",
  "Ended with government": "none",
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function date(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

/** "Oct 2024": short enough for table columns on a phone. */
export function monthYear(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m] = iso.slice(0, 7).split("-").map(Number);
  return `${MONTHS[m - 1]} ${y}`;
}

export function band(score: number | null | undefined): string {
  if (score == null) return "Not scored";
  if (score >= 85) return "Very high";
  if (score >= 70) return "High";
  if (score >= 50) return "Moderate";
  if (score >= 30) return "Low";
  return "Very low";
}

export const FACTOR_LABELS: Record<string, string> = {
  T: "Source type", I: "Independence", H: "Track record", C: "Corroboration", X: "Transparency", F: "Conflict of interest",
};

export const STANCE: Record<string, { label: string; key: string }> = {
  supports: { label: "Supports", key: "done" },
  contradicts: { label: "Challenges", key: "bad" },
  context: { label: "Context", key: "prog" },
  cancellation: { label: "Cancellation", key: "bad" },
};

export const KIND_LABEL: Record<string, string> = {
  legislation: "Legislation", official_data: "Official data", audit: "Audit", peer_reviewed: "Peer-reviewed",
  intl_evaluation: "Government evaluation", analysis: "Analysis", news: "News", industry: "Industry",
  opinion: "Opinion", ministerial_release: "Ministerial release", party: "Party material", social: "Social media",
};

export const number = (n: number) => n.toLocaleString("en-AU");
