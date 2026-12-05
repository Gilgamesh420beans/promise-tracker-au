"use client";
import { useMemo, useState } from "react";
import type { Claim, Grade } from "@/lib/types";
import { party } from "@/lib/format";
import ClaimCard from "./ClaimCard";

const GRADES: Grade[] = ["A", "B", "C", "D"];

export default function ClaimsClient({ claims }: { claims: Claim[] }) {
  const parties = useMemo(() => [...new Set(claims.map((c) => c.party).filter((x): x is string => !!x))], [claims]);
  const [who, setWho] = useState<string>("all");
  const [grades, setGrades] = useState<Set<Grade>>(new Set(GRADES));
  const shown = claims.filter((c) => (who === "all" || c.party === who) && grades.has(c.grade));
  const toggle = (g: Grade) => setGrades((s) => { const n = new Set(s); if (n.has(g)) n.delete(g); else n.add(g); return n; });

  return (
    <div className="stack">
      <div className="row" style={{ ["--gap" as string]: "8px" }}>
        <span className="subtle" style={{ fontWeight: 700 }}>Party</span>
        <button className="chip" aria-current={who === "all"} onClick={() => setWho("all")}>All</button>
        {parties.map((p) => <button key={p} className="chip" aria-current={who === p} onClick={() => setWho(p)}>{party(p).short}</button>)}
        <span className="subtle" style={{ fontWeight: 700, marginLeft: 12 }}>Grade</span>
        {GRADES.map((g) => <button key={g} className="chip" aria-current={grades.has(g)} aria-pressed={grades.has(g)} onClick={() => toggle(g)}>{g}</button>)}
      </div>
      {shown.length === 0 ? <div className="card muted">No claims match these filters.</div> :
        <div className="grid" style={{ ["--min" as string]: "380px" }}>{shown.map((c) => <ClaimCard key={c.id} c={c} showPromise />)}</div>}
    </div>
  );
}
