"use client";
import Link from "next/link";
import { useState } from "react";
import type { JurisdictionSummary } from "@/lib/api";
import { date, party } from "@/lib/format";

// Tile cartogram: every jurisdiction is the same visual weight, so small ones (ACT, TAS) stay tappable.
const LAYOUT: Record<string, { col: string; row: string }> = {
  WA: { col: "1 / 3", row: "1 / 5" }, NT: { col: "3", row: "1 / 3" }, QLD: { col: "4 / 6", row: "1 / 3" },
  SA: { col: "3", row: "3 / 5" }, NSW: { col: "4 / 6", row: "3" }, VIC: { col: "4", row: "4" },
  ACT: { col: "5", row: "4" }, TAS: { col: "4", row: "5" },
};

const SEGMENTS: [string, string][] = [
  ["Delivered", "var(--s-done)"], ["Partly delivered", "var(--s-part)"], ["In progress", "var(--s-prog)"],
  ["Stalled", "var(--s-stall)"], ["Off track", "var(--s-bad)"], ["Not started", "var(--s-none)"],
];

export default function StateMap({ states, initial }: { states: JurisdictionSummary[]; initial: string }) {
  const [pick, setPick] = useState(initial);
  const sel = states.find((s) => s.code === pick) ?? states[0];
  const gov = party(sel.government?.party);

  return (
    <section className="row" style={{ alignItems: "stretch", ["--gap" as string]: "24px" }}>
      <div className="card stack" style={{ flex: "999 1 560px", minWidth: 0 }}>
        <div className="tilemap">
          {states.map((s) => {
            const g = party(s.government?.party), o = party(s.opposition.party), at = LAYOUT[s.code];
            if (!at) return null;
            const isNew = s.pace.term_elapsed_pct === 0;
            return (
              <button key={s.code} type="button" className="tile" aria-pressed={pick === s.code}
                aria-label={`${s.name}: ${g.name} government${s.government?.leader ? `, led by ${s.government.leader}` : ""}`}
                onClick={() => setPick(s.code)}
                style={{ gridColumn: at.col, gridRow: at.row, background: g.colour, color: g.ink, borderColor: o.colour }}>
                {isNew && <span className="badge">NEW</span>}
                {s.crossbench_note && !isNew && <span className="badge" style={{ background: "#F2B705" }}>ON</span>}
                <b>{s.code}</b>
                <small>{g.short} · {s.government?.leader?.split(" ").slice(-1)[0]}</small>
              </button>
            );
          })}
        </div>
        <p className="subtle" style={{ margin: 0 }}>Fill = governing party · ring = main opposition · NEW = government changed this term</p>
      </div>

      <aside className="card stack" aria-live="polite" style={{ flex: "1 1 320px" }}>
        <div className="row between">
          <h2>{sel.name}</h2>
          <span className="pill" style={{ background: gov.colour, color: gov.ink }}>{gov.short}</span>
        </div>
        <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "110px 1fr", gap: "8px 12px" }}>
          <dt className="subtle">Leader</dt><dd style={{ margin: 0, fontWeight: 700 }}>{sel.government?.leader ?? "—"}</dd>
          <dt className="subtle">Government</dt><dd style={{ margin: 0 }}>{sel.government?.label}</dd>
          <dt className="subtle">Since</dt><dd style={{ margin: 0 }} className="mono">{date(sel.government?.since)}</dd>
          <dt className="subtle">Opposition</dt><dd style={{ margin: 0 }}>{party(sel.opposition.party).name} · {sel.opposition.leader ?? "leader TBC"}</dd>
        </dl>
        <div className="stack" style={{ ["--gap" as string]: "6px" }}>
          <div className="row between"><b>Promises tracked</b><span className="mono">{sel.total}</span></div>
          <div className="bar" role="img" aria-label={SEGMENTS.map(([k]) => `${k}: ${sel.scorecard[k as keyof typeof sel.scorecard] ?? 0}`).join(", ")}>
            {sel.total > 0 && SEGMENTS.map(([k, c]) => {
              const n = sel.scorecard[k as keyof typeof sel.scorecard] ?? 0;
              return n ? <span key={k} style={{ width: `${(100 * n) / sel.total}%`, background: c }} /> : null;
            })}
          </div>
        </div>
        <Link href={`/gov/${sel.code}/`} className="btn primary" style={{ marginTop: "auto" }}>Open government page: board &amp; timeline →</Link>
      </aside>
    </section>
  );
}
