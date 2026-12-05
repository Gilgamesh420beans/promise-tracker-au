import type { Metadata } from "next";
import Link from "next/link";
import { api } from "@/lib/api";
import { party } from "@/lib/format";
import { FRAMING_LABELS, type CoverageGroup, type Grade } from "@/lib/types";
import { GRADE_STYLE } from "@/components/ClaimCard";

export const metadata: Metadata = {
  title: "Media coverage tracker",
  description: "How each outlet covers each party, how often it uses misleading framing, and how often its claims are backed by evidence.",
};

export default async function Coverage() {
  const [cov, ai] = await Promise.all([api.coverage(), api.ai()]);
  const ready = cov.groups.filter((g) => g.enough);
  const waiting = cov.groups.filter((g) => !g.enough);
  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "24px" }}>
      <div className="stack" style={{ ["--gap" as string]: "8px", maxWidth: 920 }}>
        <span className="kicker" style={{ color: "var(--accent)" }}>Possible bias</span>
        <h1>Media coverage tracker</h1>
        <p className="muted" style={{ margin: 0, fontSize: 18 }}>
          For every article linked to a promise, we record how it presents each party, whether it uses misleading framing,
          and whether its cause-and-effect claims are backed by evidence. Party names are hidden from the AI while it reads,
          so it judges every party the same way.
        </p>
      </div>

      <div className="info stack" style={{ ["--gap" as string]: "6px" }}>
        <b>How to read this</b>
        <span>Tone is compared with the average of all outlets over the same period. If a government has a bad month, every outlet&apos;s tone drops; an outlet only stands out when it differs from the others. A difference is a pattern worth knowing about, not proof of bias: also look at its evidence rate and framing.</span>
      </div>

      {!ai.enabled && <div className="note">The coverage tracker fills in once the site&apos;s AI reader is switched on.</div>}

      {ready.length > 0 && <div className="grid" style={{ ["--min" as string]: "420px" }}>{ready.map((g) => <OutletCard key={g.key} g={g} />)}</div>}

      {waiting.length > 0 && (
        <section className="card stack">
          <h2 style={{ fontSize: 18 }}>Not enough articles yet</h2>
          <span className="muted">An outlet appears once we&apos;ve read {cov.min_articles} of its articles about tracked promises, so a handful of stories can&apos;t make it look biased.</span>
          <div className="row" style={{ ["--gap" as string]: "8px" }}>
            {waiting.map((g) => <span key={g.key} className="chip">{g.name} · {g.articles}/{cov.min_articles}</span>)}
          </div>
        </section>
      )}
      <p className="subtle">Ownership, commercial interests and donations for each outlet are shown on every source in a promise&apos;s evidence list. Method: <Link href="/methodology/#ai">How we judge</Link>.</p>
    </div>
  );
}

function OutletCard({ g }: { g: CoverageGroup }) {
  const totalClaims = Object.values(g.claims).reduce((a, b) => a + b, 0);
  return (
    <article className="card stack" style={{ ["--gap" as string]: "16px" }}>
      <div className="row between">
        <h2 style={{ fontSize: 20 }}>{g.name}</h2>
        <span className="subtle">{g.articles} article{g.articles === 1 ? "" : "s"} read{g.summary_only ? ` (${g.summary_only} from summaries only)` : ""}</span>
      </div>

      <div className="stack" style={{ ["--gap" as string]: "8px" }}>
        <span className="kicker">Tone toward each party</span>
        {g.parties.map((p) => {
          const pc = party(p.party);
          const w = (n: number) => `${(100 * n) / p.articles}%`;
          const diff = p.vs_average;
          return (
            <div key={p.party} style={{ display: "grid", gridTemplateColumns: "56px 1fr 150px", gap: 10, alignItems: "center", fontSize: 13 }}>
              <span className="pill party" style={{ background: pc.colour, color: pc.ink, textAlign: "center" }}>{pc.short}</span>
              <div className="bar" style={{ height: 14 }} role="img" aria-label={`${p.favourable} favourable, ${p.neutral} neutral, ${p.unfavourable} unfavourable`}>
                <span style={{ width: w(p.favourable), background: "var(--s-done)" }} />
                <span style={{ width: w(p.neutral), background: "#C4CCD6" }} />
                <span style={{ width: w(p.unfavourable), background: "var(--s-bad)" }} />
              </div>
              <span className="mono">{Math.abs(diff) < 0.1 ? "in line with others" : `${diff > 0 ? "warmer" : "cooler"} than average (${diff > 0 ? "+" : ""}${diff.toFixed(2)})`}</span>
            </div>
          );
        })}
        {g.parties.length === 0 ? <span className="muted">No parties discussed in the articles read.</span> :
          <span className="subtle">Green favourable · grey neutral · red unfavourable. Based on {g.parties.reduce((a, p) => a + p.articles, 0)} party mention{g.parties.reduce((a, p) => a + p.articles, 0) === 1 ? "" : "s"}.</span>}
      </div>

      <div className="stack" style={{ ["--gap" as string]: "6px" }}>
        <span className="kicker">Misleading framing · {g.framing_per_10} per 10 articles</span>
        {Object.keys(g.framing).length === 0 ? <span className="muted">None found.</span> :
          Object.entries(g.framing).map(([k, n]) => (
            <span key={k} title={FRAMING_LABELS[k]?.detail} style={{ fontSize: 14 }}><b>{FRAMING_LABELS[k]?.label ?? k}</b> <span className="mono">× {n}</span></span>
          ))}
      </div>

      <div className="stack" style={{ ["--gap" as string]: "6px" }}>
        <span className="kicker">Cause-and-effect claims · {g.evidence_backed_pct == null ? "none yet" : `${g.evidence_backed_pct}% backed by evidence`}</span>
        {totalClaims > 0 && (
          <div className="bar" style={{ height: 14 }}>
            {(["A", "B", "C", "D"] as Grade[]).map((k) => g.claims[k] > 0 &&
              <span key={k} title={`${k}: ${g.claims[k]}`} style={{ width: `${(100 * g.claims[k]) / totalClaims}%`, background: `var(--${GRADE_STYLE[k]})` }} />)}
          </div>
        )}
      </div>
    </article>
  );
}
