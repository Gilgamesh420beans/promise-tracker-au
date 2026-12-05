import Link from "next/link";
import type { Issue, PromiseSummary } from "@/lib/types";
import { StatusPill } from "./ui";

/** Promises as dot points under issue headings. A promise tagged with two issues appears under both. */
export default function IssueGroups({ promises, issues, compact = false }:
  { promises: PromiseSummary[]; issues: Issue[]; compact?: boolean }) {
  const groups = issues
    .map((i) => ({ issue: i, items: promises.filter((p) => p.issues?.includes(i.id)) }))
    .filter((g) => g.items.length)
    .sort((a, b) => b.items.length - a.items.length);
  const untagged = promises.filter((p) => !p.issues?.length);
  if (untagged.length) groups.push({ issue: { id: "other", name: "Not yet sorted", description: null, origin: "", promises: 0 }, items: untagged });

  return (
    <div className="stack" style={{ ["--gap" as string]: compact ? "14px" : "20px" }}>
      {groups.map(({ issue, items }) => (
        <section key={issue.id} className="stack" style={{ ["--gap" as string]: "6px" }} aria-labelledby={`iss-${issue.id}-${items[0].jurisdiction}`}>
          <h3 id={`iss-${issue.id}-${items[0].jurisdiction}`} style={{ fontSize: compact ? 14 : 17 }}>
            {issue.name} <span className="subtle" style={{ fontWeight: 600 }}>· {items.length}</span>
            {issue.origin === "automatic" && <span className="tag" style={{ marginLeft: 6 }}>NEW ISSUE</span>}
          </h3>
          <ul className="stack" style={{ margin: 0, paddingLeft: 20, ["--gap" as string]: compact ? "8px" : "10px" }}>
            {items.map((p) => (
              <li key={p.id} style={{ fontSize: 14 }}>
                <Link href={`/promises/${p.id}/`} style={{ color: "var(--ink)", fontWeight: 700, textDecoration: "none" }}>{p.title}</Link>
                <div className="row" style={{ marginTop: 4, ["--gap" as string]: "6px" }}>
                  <StatusPill status={p.status} />
                  {p.origin === "campaign coverage" && <span className="tag">FOUND IN CAMPAIGN COVERAGE</span>}
                  {p.is_aspiration && <span className="tag">BROAD AIM</span>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
