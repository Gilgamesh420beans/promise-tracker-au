import type { Metadata } from "next";
import { api, snapshot } from "@/lib/api";
import { date, party } from "@/lib/format";
import { Breadcrumb } from "@/components/ui";
import GovViews from "@/components/GovViews";
import DonationsTracker from "@/components/DonationsTracker";
import IssueGroups from "@/components/IssueGroups";
import GovernmentHistory from "@/components/GovernmentHistory";
import UpcomingChanges from "@/components/UpcomingChanges";
import MajorChanges from "@/components/MajorChanges";

type Props = { params: Promise<{ code: string }> };
export const dynamicParams = false;

export function generateStaticParams() {
  return snapshot().jurisdictions.map((j) => ({ code: j.code }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const j = await api.jurisdiction((await params).code);
  return { title: `${j.government?.label ?? j.name} — board & timeline` };
}

export default async function Gov({ params }: Props) {
  const code = (await params).code;
  const [j, board, timelines, donations, issues, all] = await Promise.all([api.jurisdiction(code), api.board(code),
    api.timelines(code), api.donations(code), api.issues(), api.promises({ jurisdiction: code })]);
  const governments = await api.governments(code);
  const upcoming = await api.upcoming(code);
  const changes = await api.changes(code);
  const governing = all.filter((p) => p.in_government);
  const campaign = all.filter((p) => !p.in_government && !p.past_government && p.origin === "campaign coverage");
  const others = all.filter((p) => !p.in_government && !p.past_government && p.origin !== "campaign coverage");
  const gov = party(j.government?.party);

  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "22px" }}>
      <Breadcrumb items={[{ href: code === "FED" ? "/" : "/states/", label: code === "FED" ? "Home" : "States" }, { label: j.name }]} />

      <section className="card row between" style={{ ["--gap" as string]: "24px 40px" }}>
        <div className="row" style={{ ["--gap" as string]: "18px", flexWrap: "nowrap" }}>
          <span style={{ width: 64, height: 64, borderRadius: 16, background: gov.colour, color: gov.ink, display: "grid", placeItems: "center", fontWeight: 900, fontSize: 20, flex: "none" }}>{gov.short}</span>
          <div className="stack" style={{ ["--gap" as string]: "4px" }}>
            <span className="kicker">{j.name}</span>
            <h1 style={{ fontSize: "clamp(24px, 6vw, 34px)" }}>{j.government?.label}</h1>
            <span className="muted">Since {date(j.government?.since)} · Opposition: {party(j.opposition.party).name}{j.opposition.leader ? ` (${j.opposition.leader})` : ""}</span>
          </div>
        </div>
        <div className="stack" style={{ flex: "1 1 280px", maxWidth: 460, ["--gap" as string]: "10px" }}>
          <span className="kicker">Pace · delivered vs term elapsed</span>
          {([["Delivered", j.pace.delivered_pct, "var(--s-done)"], ["Term gone", j.pace.term_elapsed_pct, "var(--subtle)"]] as const).map(([label, pct, c]) => (
            <div key={label} style={{ display: "grid", gridTemplateColumns: "96px 1fr 48px", gap: 10, alignItems: "center", fontSize: 14 }}>
              <span>{label}</span>
              <div className="bar"><span style={{ width: `${pct ?? 0}%`, background: c }} /></div>
              <b className="mono">{pct == null ? "—" : `${pct}%`}</b>
            </div>
          ))}
          {j.total < 10 && <span className="subtle">Only {j.total} promise{j.total === 1 ? "" : "s"} tracked so far — the gauge firms up as more are imported.</span>}
        </div>
      </section>

      <GovViews board={board} timelines={timelines} label={j.government?.label ?? j.name} />

      <MajorChanges items={changes} place={j.name} />

      <section className="card stack">
        <div className="stack" style={{ ["--gap" as string]: "4px" }}>
          <h2>Promises by issue</h2>
          <span className="muted">The government&apos;s promises, grouped by the issue they&apos;re meant to address.</span>
        </div>
        {governing.length ? <IssueGroups promises={governing} issues={issues} /> :
          <span className="muted">No promises catalogued for this government yet.</span>}
        {campaign.length > 0 && (
          <details open>
            <summary style={{ cursor: "pointer", fontWeight: 800 }}>Election campaign commitments ({campaign.length}) · tracked from the day the next government is sworn in</summary>
            <div style={{ marginTop: 14 }}><IssueGroups promises={campaign} issues={issues} compact /></div>
          </details>
        )}
        {others.length > 0 && (
          <details>
            <summary style={{ cursor: "pointer", fontWeight: 800 }}>Other parties&apos; commitments ({others.length}) · listed, not judged</summary>
            <div style={{ marginTop: 14 }}><IssueGroups promises={others} issues={issues} compact /></div>
          </details>
        )}
      </section>

      <UpcomingChanges items={upcoming} place={j.name} />

      <GovernmentHistory governments={governments} generated={api.generated()} />

      <DonationsTracker data={donations} place={code === "FED" ? "federal politics" : j.name} />
    </div>
  );
}
