import Link from "next/link";
import { api, sortPromises } from "@/lib/api";
import { date } from "@/lib/format";
import { PartyChip, StatusPill } from "@/components/ui";

export default async function Home() {
  const [juris, all] = await Promise.all([api.jurisdictions(), api.promises()]);
  const recent = sortPromises(all.filter((p) => p.in_government), "recently_moved");
  const states = juris.filter((j) => j.kind !== "federal");
  const fed = juris.find((j) => j.code === "FED");
  const changed = states.filter((j) => j.government && j.total > 0 && j.pace.term_elapsed_pct === 0);

  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "44px", paddingTop: 24 }}>
      <section className="stack" style={{ maxWidth: 860 }}>
        <span className="kicker" style={{ color: "var(--accent)" }}>Non-partisan · every verdict shows its evidence</span>
        <h1 style={{ fontSize: "clamp(40px, 7vw, 64px)", letterSpacing: "-0.035em" }}>Did they do what they said?</h1>
        <p className="muted" style={{ fontSize: 19, margin: 0, maxWidth: 720 }}>
          We track promises by Australian governments and parties against the laws they passed, official data and the
          news — and show you how much to trust each source.
        </p>
      </section>

      <section className="hero-buttons" aria-label="Choose a level of government">
        <Link href="/states/" className="big-btn">
          <span className="stack" style={{ ["--gap" as string]: "10px" }}>
            <span className="kicker">{states.length} states &amp; territories</span>
            <b>STATE<br />GOVERNMENT</b>
          </span>
          <span className="muted">See who governs each state, then every promise they made — and where it&apos;s at.</span>
        </Link>
        <Link href="/gov/FED/" className="big-btn dark">
          <span className="stack" style={{ ["--gap" as string]: "10px" }}>
            <span className="kicker" style={{ color: "#A9B8CC" }}>Commonwealth</span>
            <b>FEDERAL<br />(AUSTRALIA)<br />GOVERNMENT</b>
          </span>
          <span style={{ color: "#C9D4E3" }}>{fed?.government?.label ?? "Federal government"} · parties, promises, history and leaders.</span>
        </Link>
      </section>

      <section className="stack">
        <div className="row between">
          <h2>Recently changed</h2>
          <span className="subtle mono">UPDATED {date(api.generated()).toUpperCase()}</span>
        </div>
        <div className="grid">
          {changed.map((j) => (
            <Link key={j.code} href={`/gov/${j.code}/`} className="card">
              <span className="row" style={{ ["--gap" as string]: "8px" }}>
                <PartyChip id={j.government?.party} label={`${j.code} · new government`} />
                <span className="subtle">{date(j.government?.since)}</span>
              </span>
              <h3>{j.government?.label}</h3>
              <span className="muted">{j.total} campaign promises tracked on a fresh board.</span>
            </Link>
          ))}
          {recent.filter((p) => p.status !== "Not started").slice(0, 3).map((p) => (
            <Link key={p.id} href={`/promises/${p.id}/`} className="card">
              <span className="row" style={{ ["--gap" as string]: "8px" }}>
                <PartyChip id={p.party} label={`${p.party.toUpperCase()} · ${p.jurisdiction === "FED" ? "Federal" : p.jurisdiction}`} />
                <span className="subtle">{p.portfolio}</span>
              </span>
              <h3>{p.title}</h3>
              <span className="row" style={{ ["--gap" as string]: "6px" }}>
                <StatusPill status={p.status} />
                {p.outcome && <span className="pill s-stall">Outcome: {p.outcome.toLowerCase()}</span>}
              </span>
            </Link>
          ))}
        </div>
      </section>

      <section className="card row between" style={{ background: "var(--accent-soft)", borderColor: "transparent" }}>
        <div className="stack" style={{ ["--gap" as string]: "4px", maxWidth: 680 }}>
          <h2 style={{ fontSize: 20 }}>Independent, automatic, reader-supported</h2>
          <span className="muted">No ads, no party money. Updated automatically every fortnight from public records. A coffee keeps the domain and data running.</span>
        </div>
        <Link href="/support/" className="btn primary">Support this project</Link>
      </section>

      <section className="card grid" style={{ ["--min" as string]: "240px", ["--gap" as string]: "28px" }} aria-label="How we judge">
        {[
          ["01 · LAW", "Did they actually do it?", "Bills, Acts, budgets and programs from parliament and government registers."],
          ["02 · DATA", "What changed in the real world?", "ABS, NCVER, auditors and department data — measured against a baseline."],
          ["03 · NEWS", "Who's saying what — and who owns them?", "Every article shows its owner, author record and donations, with a 0–100 reliability score."],
        ].map(([k, t, d]) => (
          <div key={k} className="stack" style={{ ["--gap" as string]: "6px" }}>
            <span className="mono" style={{ color: "var(--accent)", fontSize: 13, fontWeight: 600 }}>{k}</span>
            <h3>{t}</h3>
            <span className="muted">{d}</span>
          </div>
        ))}
      </section>
    </div>
  );
}
