import Link from "next/link";
import type { Claim, Grade } from "@/lib/types";
import { date } from "@/lib/format";
import { PartyChip } from "./ui";

export const GRADE_STYLE: Record<Grade, string> = { A: "s-done", B: "s-prog", C: "s-stall", D: "s-bad" };
export const GRADE_HELP: Record<Grade, string> = {
  A: "Rests on an evaluation, audit or study that compared what happened with what would have happened otherwise.",
  B: "Official figures show the change, but nothing rules out other causes.",
  C: "Rests on timing, examples or someone's opinion, or comparable places saw the same change.",
  D: "No evidence was offered.",
};

export default function ClaimCard({ c, showPromise = false }: { c: Claim; showPromise?: boolean }) {
  const dir = c.direction === "credit" ? "Credits" : c.direction === "blame" ? "Blames" : "About";
  return (
    <article className="card stack" style={{ ["--gap" as string]: "10px", borderLeft: `5px solid var(--${GRADE_STYLE[c.grade]})` }}>
      <div className="row between">
        <span className="row" style={{ ["--gap" as string]: "6px" }}>
          <span className={`pill ${GRADE_STYLE[c.grade]}`} title={GRADE_HELP[c.grade]}>{c.grade} · {c.grade_label}</span>
          {c.party && <><span className="subtle">{dir}</span><PartyChip id={c.party} /></>}
        </span>
        <span className="subtle">{c.source.outlet ?? c.source.publisher} · {date(c.source.published_at)}</span>
      </div>
      <b style={{ fontSize: 16 }}>{c.text}</b>
      <span className="muted">“{c.quote}”</span>
      <div className="stack" style={{ ["--gap" as string]: "4px", fontSize: 14 }}>
        {c.evidence_ref && <span><b>Evidence the source gives:</b> {c.evidence_ref}</span>}
        {c.checker_note && <span><b>Second check:</b> {c.checker_note}</span>}
        {c.context_note && <span><b>Compared with other places:</b> {c.context_note}</span>}
      </div>
      <span className="row" style={{ ["--gap" as string]: "12px" }}>
        <a href={c.source.url} target="_blank" rel="noopener noreferrer" className="subtle">{c.source.title} ↗</a>
        {showPromise && c.promise_id && <Link href={`/promises/${c.promise_id}/`} className="subtle">The promise →</Link>}
      </span>
    </article>
  );
}
