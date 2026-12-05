"use client";
import Link from "next/link";
import { useState } from "react";
import type { JurisdictionSummary } from "@/lib/api";
import { date, party } from "@/lib/format";
import { MAP_H, SHAPES } from "@/lib/ausShapes";

// Real outlines (web/lib/ausShapes.ts). Labels sit inside the larger states; ACT and Tasmania get callouts
// in the ocean so they stay readable and clickable. Coordinates are in the map's own units (1000 wide).
const LABELS: Record<string, { x: number; y: number; out?: { x: number; y: number } }> = {
  WA: { x: 175, y: 405 }, NT: { x: 400, y: 215 }, SA: { x: 415, y: 470 }, QLD: { x: 655, y: 330 },
  NSW: { x: 720, y: 560 }, VIC: { x: 500, y: 815, out: { x: 760, y: 728 } },
  ACT: { x: 1000, y: 640, out: { x: 888, y: 684 } }, TAS: { x: 1000, y: 850, out: { x: 860, y: 862 } },
};
const ORDER = ["WA", "NT", "SA", "QLD", "NSW", "VIC", "TAS", "ACT"];   // ACT last: it sits inside NSW
const VIEW_W = 1205;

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
        <svg className="ausmap" viewBox={`0 0 ${VIEW_W} ${MAP_H + 10}`} role="group" aria-label="Map of Australia: governing party in each state and territory">
          {ORDER.map((code) => {
            const s = states.find((x) => x.code === code), shape = SHAPES[code];
            if (!s || !shape) return null;
            const g = party(s.government?.party);
            return (
              <path key={code} d={shape.d} fill={g.colour} className="st" tabIndex={0} role="button"
                aria-pressed={pick === code}
                aria-label={`${s.name}: ${g.name} government${s.government?.leader ? `, led by ${s.government.leader}` : ""}; opposition ${party(s.opposition.party).name}`}
                onClick={() => setPick(code)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPick(code); } }} />
            );
          })}
          {SHAPES[pick] && <path d={SHAPES[pick].d} className="st-sel" />}
          {ORDER.map((code) => {
            const s = states.find((x) => x.code === code), at = LABELS[code];
            if (!s || !at) return null;
            const g = party(s.government?.party), o = party(s.opposition.party);
            const leader = s.government?.leader?.split(" ").slice(-1)[0] ?? "";
            const isNew = s.pace.term_elapsed_pct === 0;
            const inside = !at.out;
            const fg = inside ? g.ink : "var(--ink)";
            const small = false;
            return (
              <g key={code} className="st-label" onClick={() => setPick(code)} aria-hidden="true">
                {at.out && <>
                  <line x1={at.out.x} y1={at.out.y} x2={at.out.x > at.x + 80 ? at.x + 192 : at.x - 4} y2={at.y - 12} stroke="var(--ink)" strokeWidth={1.5} />
                  <circle cx={at.out.x} cy={at.out.y} r={4} fill="var(--ink)" />
                  <rect x={at.x - 4} y={at.y - 36} width={196} height={94} rx={10} fill="#fff" stroke={g.colour} strokeWidth={3} />
                </>}
                <text x={at.x + (inside ? 0 : 8)} y={at.y} fill={fg} fontSize={small ? 24 : 30} fontWeight={900}>{code}</text>
                <text x={at.x + (inside ? 0 : 8)} y={at.y + (small ? 22 : 26)} fill={fg} fontSize={small ? 15 : 18} fontWeight={700}>
                  {g.short} · {leader}{isNew ? " · NEW" : ""}
                </text>
                <rect x={at.x + (inside ? 0 : 8)} y={at.y + (small ? 31 : 37)} width={12} height={12} rx={3} fill={o.colour} stroke={inside ? g.ink : "none"} strokeWidth={1} />
                <text x={at.x + (inside ? 17 : 25)} y={at.y + (small ? 42 : 48)} fill={fg} fontSize={small ? 13 : 15} fontWeight={600}>Opp: {o.short}</text>
              </g>
            );
          })}
        </svg>
        <div className="row" role="group" aria-label="Choose a state or territory" style={{ ["--gap" as string]: "6px" }}>
          {ORDER.map((code) => <button key={code} type="button" className="chip" aria-pressed={pick === code} aria-current={pick === code} onClick={() => setPick(code)}>{code}</button>)}
        </div>
        <p className="subtle" style={{ margin: 0 }}>Colour = governing party · Opp = main opposition · NEW = government changed this term. Tap a state or a button for details.</p>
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
