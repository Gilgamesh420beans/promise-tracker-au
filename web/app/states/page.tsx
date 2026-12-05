import Link from "next/link";
import type { Metadata } from "next";
import { api } from "@/lib/api";
import { party } from "@/lib/format";
import StateMap from "@/components/StateMap";
import { Empty } from "@/components/ui";
import IssueGroups from "@/components/IssueGroups";

export const metadata: Metadata = { title: "State governments" };
const ORDER = ["NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"];

export default async function States() {
  const [juris, promises, issues] = await Promise.all([api.jurisdictions(), api.promises(), api.issues()]);
  const states = ORDER.map((c) => juris.find((j) => j.code === c)).filter((j): j is NonNullable<typeof j> => !!j);
  const initial = states.find((s) => s.pace.term_elapsed_pct === 0)?.code ?? "NSW";

  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "28px" }}>
      <div className="stack" style={{ ["--gap" as string]: "6px" }}>
        <h1>Who governs each state</h1>
        <p className="muted" style={{ margin: 0 }}>Tap a state for its government, opposition and promise scorecard.</p>
      </div>

      <StateMap states={states} initial={initial} />

      <section className="stack">
        <div className="stack" style={{ ["--gap" as string]: "4px" }}>
          <h2>Promises by state</h2>
          <span className="muted">Grouped by issue. A promise that serves two issues (training builders also helps housing supply) appears under both.</span>
        </div>
        <div className="hscroll">
          <div className="state-cols">
            {states.map((s) => {
              const items = promises.filter((p) => p.jurisdiction === s.code && p.in_government);
              return (
                <div key={s.code} className="card stack" style={{ padding: 0, borderTop: `5px solid ${party(s.government?.party).colour}`, ["--gap" as string]: "0" }}>
                  <div className="row between" style={{ padding: "14px 16px", borderBottom: "1px solid var(--line-2)" }}>
                    <b style={{ fontSize: 18 }}>{s.code}</b>
                    <Link href={`/gov/${s.code}/`} style={{ fontSize: 13, fontWeight: 700 }}>Details →</Link>
                  </div>
                  {items.length ? (
                    <div style={{ padding: "14px 16px 16px" }}><IssueGroups promises={items} issues={issues} compact /></div>
                  ) : (
                    <div style={{ padding: 16 }}><Empty title="Not catalogued yet">Promises are imported automatically from official lists of election commitments where one exists.</Empty></div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </section>
    </div>
  );
}
