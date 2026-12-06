import Link from "next/link";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { ApiError, api, snapshot, type Evidence } from "@/lib/api";
import { RELATION_LABELS } from "@/lib/types";
import ClaimCard from "@/components/ClaimCard";
import { FACTOR_LABELS, KIND_LABEL, STANCE, date, number, party } from "@/lib/format";
import { Breadcrumb, Meter, PartyChip, Score, StatusPill } from "@/components/ui";

type Props = { params: Promise<{ id: string }> };
export const dynamicParams = false;
export function generateStaticParams() { return Object.keys(snapshot().promises).map((id) => ({ id })); }

async function load(id: string) {
  try { return await api.promise(id); } catch (e) { if (e instanceof ApiError && e.status === 404) notFound(); throw e; }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const p = await load((await params).id);
  return { title: p.title, description: `${p.status}. Evidence and reliability scores for this promise.` };
}

export default async function PromisePage({ params }: Props) {
  const p = await load((await params).id);
  const issues = await api.issues();
  const where = p.jurisdiction === "FED" ? "Federal" : p.jurisdiction;
  const issueNames = (p.issues ?? []).map((i) => issues.find((x) => x.id === i)?.name ?? i);
  const strong = p.claims.filter((c) => c.grade === "A" || c.grade === "B");
  const weak = p.claims.filter((c) => c.grade === "C" || c.grade === "D");
  const delivered = p.status_history.filter((h) => h.status !== "Not started");

  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "24px", maxWidth: 1240 }}>
      <Breadcrumb items={[{ href: `/gov/${p.jurisdiction}/`, label: `${where} government` }, { label: p.portfolio ?? "Promise" }]} />

      <section className="stack">
        <div className="row" style={{ ["--gap" as string]: "8px" }}>
          <PartyChip id={p.party} label={`${party(p.party).name} · ${where}`} />
          <StatusPill status={p.status} prefix="Delivery" />
          {p.outcome && <span className="pill s-stall">Did it work? {p.outcome}</span>}
          {issueNames.map((n) => <span key={n} className="tag">{n.toUpperCase()}</span>)}
        </div>
        <h1 style={{ maxWidth: 900 }}>{p.title}</h1>
        {p.origin === "campaign coverage" && <div className="info">Found automatically in election coverage: it was added because it is specific and was confirmed by the party&apos;s own announcement or by two separate outlets. The sources are listed below.</div>}
        {p.past_government && <div className="info">Made by the {p.past_government}, which has since left office. Its status is fixed from the sourced record and isn&apos;t updated automatically.</div>}
        {!p.in_government && !p.past_government && <div className="info">Commitment by a party not in government. It&apos;s listed for comparison but not judged, because it can&apos;t be delivered from opposition.</div>}
        {p.inactive_days >= 180 && <div className="note">No public activity found for {Math.floor(p.inactive_days / 30)} months (no bill, funding or matching official record since {date(p.last_activity)}). This is not a verdict that the promise was dropped.</div>}
        {p.quote && (
          <p className="muted" style={{ fontSize: 18, margin: 0, maxWidth: 860 }}>
            Promised as “<i>{p.quote}</i>”. {p.made_at_url && <a href={p.made_at_url} rel="noopener noreferrer" target="_blank">Source ↗</a>}
          </p>
        )}
      </section>

      <section className="grid" style={{ ["--min" as string]: "260px" }}>
        <div className="card stack" style={{ ["--gap" as string]: "6px" }}>
          <span className="kicker">Confidence in status</span>
          <span className="mono" style={{ fontSize: 40, fontWeight: 600 }}>{p.confidence ?? "—"}</span>
          <Meter score={p.confidence} />
          <span className="muted">{p.confidence_band ?? "Not scored"} · average of the sources behind the status</span>
        </div>
        {p.needs_primary_source && (
          <div className="note stack" style={{ ["--gap" as string]: "6px", gridColumn: "span 2" }}>
            <b style={{ fontSize: 16 }}>Awaiting a primary source</b>
            <span>“{p.status}” currently rests on sources scoring under 85, such as the government&apos;s own releases. Our rules need the Act, program guidelines or official data before the status is confirmed.</span>
          </div>
        )}
      </section>

      {(p.changes?.length ?? 0) > 0 && (
        <section className="card stack" style={{ ["--gap" as string]: "10px" }}>
          <h2 style={{ fontSize: 18 }}>What the government actually did</h2>
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {p.changes!.map((c) => (
              <li key={c.title} className="stack" style={{ ["--gap" as string]: "4px", padding: "10px 0", borderTop: "1px solid var(--line-2)" }}>
                <span className="row" style={{ ["--gap" as string]: "8px" }}>
                  <span className="mono subtle" style={{ fontSize: 13 }}>{date(c.date)}</span>
                  <span className={`pill ${c.relation === "keeps" ? "s-done" : c.relation === "partly" ? "s-part" : c.relation === "breaks" ? "s-bad" : "s-none"}`}>{c.relation_label}</span>
                </span>
                {c.url ? <a href={c.url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ink)", fontWeight: 700 }}>{c.title}</a> : <b>{c.title}</b>}
                {c.summary && <span style={{ fontSize: 14 }}>{c.summary}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card stack">
        <h2 style={{ fontSize: 18 }}>Status history</h2>
        <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gridTemplateColumns: `repeat(${p.status_history.length}, minmax(0, 1fr))` }}>
          {p.status_history.map((h, i) => (
            <li key={i} className="stack" style={{ ["--gap" as string]: "3px", borderTop: "4px solid var(--line)", padding: "10px 12px 0 0" }}>
              <b>{h.status}</b><span className="mono subtle">{date(h.date)}</span>
              <span className="subtle">{h.reason}</span><span className="subtle">{h.approved_by.startsWith("initial research") ? "Set from initial research, with the source linked below" : h.automatic ? `Assessed automatically (${h.approved_by})` : h.approved_by === "correction" ? "Public correction" : `Approved by ${h.approved_by}`}</span>
            </li>
          ))}
        </ol>
      </section>

      {p.metrics.map((m) => {
        const max = Math.max(...m.points.map((pt) => pt.value));
        return (
          <section key={m.id} className="card stack">
            <div className="row between"><h2 style={{ fontSize: 18 }}>{m.name}</h2>{m.government_reported && <span className="tag">GOVERNMENT&apos;S OWN FIGURES</span>}</div>
            {m.points.map((pt) => (
              <div key={pt.date + pt.label} style={{ display: "grid", gridTemplateColumns: "minmax(140px, 220px) 1fr 90px", gap: 14, alignItems: "center", fontSize: 14 }}>
                <span className="muted">{pt.label ?? date(pt.date)}</span>
                <div className="bar" style={{ height: 24 }}><span style={{ width: `${(100 * pt.value) / max}%`, background: "var(--accent)" }} /></div>
                <b className="mono" style={{ textAlign: "right" }}>{number(pt.value)}</b>
              </div>
            ))}
            <span className="subtle">Source: {m.publisher}. Counts include people who may have started anyway; see methodology for how cause and effect is tested.</span>
          </section>
        );
      })}

      <section className="card" style={{ padding: 0, overflow: "hidden" }}>
        <div className="row between" style={{ padding: "18px 22px" }}><h2 style={{ fontSize: 18 }}>Evidence · {p.evidence.length} source{p.evidence.length === 1 ? "" : "s"}</h2><span className="subtle">Open a source to see who&apos;s behind it</span></div>
        {p.evidence.map((e) => <EvidenceRow key={e.id} e={e} />)}
      </section>

      <section className="stack">
        <div className="stack" style={{ ["--gap" as string]: "4px" }}>
          <h2>Did it work? What the evidence says</h2>
          <span className="muted">Claims in the coverage that this promise worked or didn&apos;t, graded on the evidence behind them. Only claims backed by an evaluation or official data count.</span>
        </div>
        {p.claims.length === 0 ? (
          <div className="card muted">No claims about this promise&apos;s results have been found yet.</div>
        ) : (
          <>
            <div className="row" style={{ ["--gap" as string]: "8px" }}>
              <span className="pill s-done">{p.evidence_summary.worked} evidence-backed: worked</span>
              <span className="pill s-bad">{p.evidence_summary.did_not_work} evidence-backed: didn&apos;t work</span>
              <span className="pill s-none">{p.evidence_summary.unsupported} not backed by evidence</span>
            </div>
            {strong.length > 0 && <div className="grid" style={{ ["--min" as string]: "360px" }}>{strong.map((c) => <ClaimCard key={c.id} c={c} />)}</div>}
            {weak.length > 0 && (
              <details className="card">
                <summary style={{ cursor: "pointer", fontWeight: 800 }}>Claims not backed by evidence ({weak.length})</summary>
                <div className="grid" style={{ ["--min" as string]: "360px", marginTop: 14 }}>{weak.map((c) => <ClaimCard key={c.id} c={c} />)}</div>
              </details>
            )}
          </>
        )}
      </section>

      {p.comparisons.length > 0 && (
        <section className="stack">
          <div className="row between"><h2>Tried elsewhere</h2><span className="subtle">Results abroad don&apos;t guarantee results here</span></div>
          <div className="grid" style={{ ["--min" as string]: "320px" }}>
            {p.comparisons.map((c) => (
              <div key={c.country + c.policy} className="card stack" style={{ ["--gap" as string]: "10px" }}>
                <div className="row between"><h3>{c.country}{c.scope === "state" ? " (Australia)" : ""}</h3><span className={`pill ${c.similarity === "High" ? "s-done" : c.similarity === "Medium" ? "s-prog" : "s-none"}`}>{c.similarity} similarity</span></div>
                <b>{c.policy} <span className="subtle" style={{ fontWeight: 500 }}>· {c.years}</span></b>
                <span>{c.what_happened}</span>
                <span className="row" style={{ ["--gap" as string]: "8px" }}><span className="pill s-stall">Verdict: {c.verdict}</span></span>
                <span className="muted"><b>Key difference:</b> {c.key_difference}</span>
                {c.cited_text && <span className="subtle">The evaluation says: “{c.cited_text}”</span>}
                {c.origin === "automatic" && <span className="tag">FOUND AUTOMATICALLY · CHECKED AGAINST THE EVALUATION</span>}
                {c.checker_note && <span className="subtle">Check: {c.checker_note}</span>}
                {c.source && <a href={c.source.url} target="_blank" rel="noopener noreferrer" className="subtle">{c.source.title} ↗</a>}
              </div>
            ))}
          </div>
        </section>
      )}

      {p.similar_elsewhere.length > 0 && (
        <section className="card stack">
          <h2 style={{ fontSize: 18 }}>Similar promises in other parts of Australia</h2>
          <ul className="stack" style={{ margin: 0, paddingLeft: 20, ["--gap" as string]: "8px" }}>
            {p.similar_elsewhere.map((o) => (
              <li key={o.id}><Link href={`/promises/${o.id}/`}>{o.title}</Link> <span className="subtle">· {o.jurisdiction} · {party(o.party).short} · {o.status}</span></li>
            ))}
          </ul>
        </section>
      )}

      <div className="row">
        <a className="btn primary" href={`mailto:promisetrackerau@gmail.com?subject=${encodeURIComponent(`Correction: ${p.id}`)}`}>Suggest a correction</a>
        <Link className="btn" href="/support/">Support this project</Link>
        <Link className="btn" href={`/gov/${p.jurisdiction}/`}>Back to the board</Link>
      </div>
    </div>
  );
}

function EvidenceRow({ e }: { e: Evidence }) {
  const st = STANCE[e.stance] ?? STANCE.context;
  return (
    <details className="ev">
      <summary>
        <span className="stack" style={{ ["--gap" as string]: "5px" }}>
          <span className="row" style={{ ["--gap" as string]: "6px" }}>
            <span className="tag">{KIND_LABEL[e.kind] ?? e.kind}</span>
            <span className={`tag s-${st.key}`}>{st.label}</span>
            {e.relation && e.relation !== "not_about" && !(e.relation === "government_claim" && e.government_claim) && <span className="tag">{(RELATION_LABELS[e.relation] ?? e.relation).toUpperCase()}</span>}
            {e.government_claim && <span className="tag s-stall">GOVERNMENT CLAIM</span>}
            {e.flags.map((f) => <span key={f.label} className="tag s-stall">{f.label.toUpperCase()}</span>)}
          </span>
          <b style={{ fontSize: 15 }}>{e.title}</b>
          <span className="subtle">{e.outlet?.name ?? e.publisher} · {date(e.published_at)}</span>
        </span>
        <Score score={e.reliability} />
      </summary>
      <div className="ev-body">
        <div className="panel">
          <span className="kicker">Score breakdown</span>
          {e.breakdown && Object.entries(e.breakdown.factors).map(([k, v]) => (
            <div key={k} className="factor"><span>{FACTOR_LABELS[k]}</span><div className="bar" style={{ height: 6 }}><span style={{ width: `${v}%`, background: "var(--ink)" }} /></div><span className="mono">{v}</span></div>
          ))}
          <Link href="/methodology" className="subtle">How scores work</Link>
        </div>
        <div className="panel">
          <span className="kicker">Who&apos;s behind it</span>
          {e.outlet ? (
            <>
              {e.outlet.owner_chain.map((o, i) => <span key={i}>{i > 0 && "↳ "}<b>{o.entity}</b>{o.stake ? ` · ${o.stake}` : ""}</span>)}
              {e.outlet.commercial_interests.map((ci, i) => <span key={i} className="muted">{ci.description}</span>)}
              <span className="muted">Funding: {e.outlet.funding_model ?? "unknown"}</span>
            </>
          ) : <b>{e.publisher}</b>}
          {e.author && <span className="muted">Author: {e.author.name}{e.author.beat ? ` · ${e.author.beat}` : ""}{e.outlet?.track_record_reviewed ? ` · corrections on file (3 yrs): ${e.author.corrections_3y}` : " · track record not yet checked"}</span>}
        </div>
        <div className="panel">
          <span className="kicker">What it says &amp; flags</span>
          {e.summary && <span>{e.summary}</span>}
          {e.ai_summary && <span>{e.ai_summary}</span>}
          {e.ai_quote && <span className="muted">“{e.ai_quote}”</span>}
          {e.figures.length > 0 && <span className="mono" style={{ fontSize: 13 }}>{e.figures.map((f) => `${f.label}: ${number(f.value)} ${f.unit}`).join(" · ")}</span>}
          {e.flags.length ? e.flags.map((f) => <span key={f.label}><b>{f.label}:</b> {f.detail}</span>) : <span className="muted">No conflict flags for this promise.</span>}
          <a href={e.url} target="_blank" rel="noopener noreferrer">Read the original ↗</a>
        </div>
      </div>
    </details>
  );
}
