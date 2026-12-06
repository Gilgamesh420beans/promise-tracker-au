"use client";
import Link from "next/link";
import { useState } from "react";
import type { ChangeRelation, MajorChange } from "@/lib/types";
import { date } from "@/lib/format";

const TONE: Record<ChangeRelation, string> = { keeps: "s-done", partly: "s-part", breaks: "s-bad", "not-promised": "s-none" };
const FILTERS: { id: "all" | ChangeRelation | "promise"; label: string }[] = [
  { id: "all", label: "All" }, { id: "promise", label: "Linked to a promise" },
  { id: "breaks", label: "Went against a promise" }, { id: "not-promised", label: "Not promised" },
];

/** Major decisions a government has made, each set against the governing party's own election promises. */
export default function MajorChanges({ items, place }: { items: MajorChange[]; place: string }) {
  const [f, setF] = useState<(typeof FILTERS)[number]["id"]>("all");
  const shown = items.filter((c) => f === "all" || (f === "promise" ? c.relation !== "not-promised" : c.relation === f));
  return (
    <section className="card stack" aria-labelledby="major-changes">
      <div className="stack" style={{ ["--gap" as string]: "4px" }}>
        <h2 id="major-changes">Major changes and decisions</h2>
        <span className="muted">Big decisions in {place}, promised or not, and how each compares with what the party promised at the election.</span>
      </div>
      {items.length > 0 && (
        <div className="row" role="group" aria-label="Filter changes" style={{ ["--gap" as string]: "8px" }}>
          {FILTERS.map((x) => (
            <button key={x.id} type="button" className="chip" aria-pressed={f === x.id} aria-current={f === x.id ? "true" : undefined} onClick={() => setF(x.id)}>
              {x.label} · {items.filter((c) => x.id === "all" || (x.id === "promise" ? c.relation !== "not-promised" : c.relation === x.id)).length}
            </button>
          ))}
        </div>
      )}
      {!items.length ? <p className="subtle" style={{ margin: 0 }}>None listed yet.</p> : (
        <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {shown.map((c) => (
            <li key={c.title + c.date} className="stack" style={{ ["--gap" as string]: "6px", padding: "14px 0", borderTop: "1px solid var(--line-2)" }}>
              <span className="row" style={{ ["--gap" as string]: "8px" }}>
                <span className="mono subtle" style={{ fontSize: 13 }}>{date(c.date)}</span>
                <span className={`pill ${TONE[c.relation]}`}>{c.relation_label}</span>
              </span>
              {c.url ? <a href={c.url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ink)", fontWeight: 700 }}>{c.title}</a> : <b>{c.title}</b>}
              {c.summary && <span style={{ fontSize: 14 }}>{c.summary}</span>}
              {c.promise && <span style={{ fontSize: 13 }}>Promise: <Link href={`/promises/${c.promise.id}/`}>{c.promise.title}</Link>{c.promise.status ? ` (${c.promise.status})` : ""}</span>}
              <span className="subtle" style={{ fontSize: 12 }}>{[c.government, c.checked_on && `checked ${date(c.checked_on)}`].filter(Boolean).join(" · ")}</span>
            </li>
          ))}
        </ol>
      )}
      <p className="subtle" style={{ margin: 0, fontSize: 13 }}>&ldquo;Not an election promise&rdquo; means we found no matching promise from the governing party. It isn&apos;t a judgement on whether the change is good or bad.</p>
    </section>
  );
}
