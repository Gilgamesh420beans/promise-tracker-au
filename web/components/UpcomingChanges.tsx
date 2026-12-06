import Link from "next/link";
import type { Upcoming } from "@/lib/types";
import { date } from "@/lib/format";

/** Bills still before parliament, and laws or changes that have been decided but haven't started yet. */
export default function UpcomingChanges({ items, place }: { items: Upcoming[]; place: string }) {
  const starting = items.filter((i) => i.passed || i.kind === "change");
  const bills = items.filter((i) => !i.passed && i.kind === "bill");
  const plans = items.filter((i) => i.kind === "plan");
  const Item = ({ i }: { i: Upcoming }) => (
    <li className="stack" style={{ ["--gap" as string]: "4px", padding: "12px 0", borderTop: "1px solid var(--line-2)" }}>
      <span className="row" style={{ ["--gap" as string]: "8px" }}>
        {i.url ? <a href={i.url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ink)", fontWeight: 700 }}>{i.title}</a>
               : <b>{i.title}</b>}
        {i.starts_on && <span className="pill s-prog">Starts {date(i.starts_on)}</span>}
      </span>
      {i.summary && <span style={{ fontSize: 14 }}>{i.summary}</span>}
      <span className="subtle" style={{ fontSize: 13 }}>
        {[i.stage, i.introduced_on && `introduced ${date(i.introduced_on)}`, i.checked_on && `checked ${date(i.checked_on)}`]
          .filter(Boolean).join(" · ")}
      </span>
      {i.promise && <span style={{ fontSize: 13 }}>Related promise: <Link href={`/promises/${i.promise.id}/`}>{i.promise.title}</Link></span>}
    </li>
  );
  return (
    <section className="card stack" aria-labelledby="upcoming">
      <div className="stack" style={{ ["--gap" as string]: "4px" }}>
        <h2 id="upcoming">Coming up: bills and changes</h2>
        <span className="muted">Decided changes that haven&apos;t started yet, bills before parliament in {place}, and announced plans with no bill yet.</span>
      </div>
      {!items.length ? (
        <p className="subtle" style={{ margin: 0 }}>Nothing listed yet. Bills are added as each parliament&apos;s bill list is connected.</p>
      ) : (
        <div className="grid" style={{ ["--min" as string]: "340px", alignItems: "start" }}>
          {starting.length > 0 && <div><h3 style={{ fontSize: 16, margin: 0 }}>Decided, starting soon · {starting.length}</h3>
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>{starting.map((i) => <Item key={i.title} i={i} />)}</ul></div>}
          {bills.length > 0 && <div><h3 style={{ fontSize: 16, margin: 0 }}>Proposed: bills before parliament · {bills.length}</h3>
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>{bills.map((i) => <Item key={i.title} i={i} />)}</ul></div>}
          {plans.length > 0 && <div><h3 style={{ fontSize: 16, margin: 0 }}>Announced: no bill yet · {plans.length}</h3>
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>{plans.map((i) => <Item key={i.title} i={i} />)}</ul></div>}
        </div>
      )}
      <p className="subtle" style={{ margin: 0, fontSize: 13 }}>A bill&apos;s stage can change quickly in sitting weeks; each entry shows when it was last checked. A bill isn&apos;t law until it passes and starts.</p>
    </section>
  );
}
