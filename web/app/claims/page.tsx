import type { Metadata } from "next";
import Link from "next/link";
import { api } from "@/lib/api";
import ClaimsClient from "@/components/ClaimsClient";
import { GRADE_HELP, GRADE_STYLE } from "@/components/ClaimCard";
import type { Grade } from "@/lib/types";

export const metadata: Metadata = {
  title: "Claims checked",
  description: "Claims that a government or policy caused something, graded on the evidence behind them.",
};

const NAMES: Record<Grade, string> = { A: "Backed by an evaluation", B: "Backed by official data", C: "Timing or opinion only", D: "No evidence given" };

export default async function Claims() {
  const [claims, ai] = await Promise.all([api.claims(), api.ai()]);
  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "24px" }}>
      <div className="stack" style={{ ["--gap" as string]: "8px", maxWidth: 900 }}>
        <span className="kicker" style={{ color: "var(--accent)" }}>Cause and effect</span>
        <h1>Claims checked</h1>
        <p className="muted" style={{ margin: 0, fontSize: 18 }}>
          News and commentary often credit or blame a government for what happens on its watch. Here every such claim we
          find is graded on the evidence behind it, by the same rules for every party. Something happening after a policy
          isn&apos;t evidence the policy caused it.
        </p>
      </div>

      <section className="grid" style={{ ["--min" as string]: "230px" }}>
        {(["A", "B", "C", "D"] as Grade[]).map((g) => (
          <div key={g} className="card stack" style={{ ["--gap" as string]: "6px", borderTop: `5px solid var(--${GRADE_STYLE[g]})` }}>
            <span className={`pill ${GRADE_STYLE[g]}`} style={{ alignSelf: "flex-start" }}>{g} · {NAMES[g]}</span>
            <span className="muted" style={{ fontSize: 14 }}>{GRADE_HELP[g]}</span>
          </div>
        ))}
      </section>

      {!ai.enabled && <div className="note">Claim checking runs when the site&apos;s AI reader is switched on. It isn&apos;t yet, so this page is empty.</div>}
      <ClaimsClient claims={claims} />
      <p className="subtle">How grading works, including the second check and the comparison with other places: <Link href="/methodology/#ai">How we judge</Link>.</p>
    </div>
  );
}
