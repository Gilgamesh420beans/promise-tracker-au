"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ZOOMS, ZOOM_LABELS, type Board, type PromiseSummary, type Sort, type Timeline, type Zoom } from "@/lib/types";
import { STATUS_KEY, date, party } from "@/lib/format";
import { Empty, StatusPill } from "@/components/ui";

type View = "board" | "timeline" | "list";
const SORT_LABEL: Partial<Record<Sort, string>> = {
  overdue: "Most overdue", deadline: "Deadline soonest", newest: "Newest", oldest: "Oldest", cost: "Largest cost",
};

function sortItems(items: PromiseSummary[], sort: Sort) {
  const far = "9999-12-31";
  // Ties fall back to title, so the order is stable and the same on every device.
  const byTitle = (a: PromiseSummary, b: PromiseSummary) => a.title.localeCompare(b.title);
  const fn: Partial<Record<Sort, (a: PromiseSummary, b: PromiseSummary) => number>> = {
    newest: (a, b) => b.made_on.localeCompare(a.made_on) || byTitle(a, b),
    oldest: (a, b) => a.made_on.localeCompare(b.made_on) || byTitle(a, b),
    deadline: (a, b) => (a.deadline ?? far).localeCompare(b.deadline ?? far) || byTitle(a, b),
    overdue: (a, b) => b.days_overdue - a.days_overdue || b.inactive_days - a.inactive_days
      || (a.deadline ?? far).localeCompare(b.deadline ?? far) || byTitle(a, b),
    cost: (a, b) => (b.cost_aud ?? 0) - (a.cost_aud ?? 0) || byTitle(a, b),
  };
  return [...items].sort(fn[sort] ?? fn.overdue);
}

export default function GovViews({ board, timelines, label }: { board: Board; timelines: Record<Zoom, Timeline>; label: string }) {
  const [view, setView] = useState<View>("board");
  const [zoom, setZoom] = useState<Zoom>("term");
  const [sort, setSort] = useState<Sort>("overdue");

  // Shareable state: read ?view=&zoom=&sort= on load, write it back on change (static site, so client-side).
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const v = q.get("view"), z = q.get("zoom"), s = q.get("sort");
    if (v === "board" || v === "timeline" || v === "list") setView(v);
    if (z && (ZOOMS as readonly string[]).includes(z)) setZoom(z as Zoom);
    if (s && s in SORT_LABEL) setSort(s as Sort);
  }, []);
  useEffect(() => {
    const q = new URLSearchParams({ view, zoom, sort });
    window.history.replaceState(null, "", `${window.location.pathname}?${q}`);
  }, [view, zoom, sort]);

  const all = useMemo(() => sortItems(board.columns.flatMap((c) => c.items), sort), [board, sort]);

  return (
    <>
      <div className="row between" role="group" aria-label="View and time controls">
        <div className="seg" role="tablist">
          {(["board", "timeline", "list"] as View[]).map((v) => (
            <button key={v} role="tab" aria-selected={view === v} aria-current={view === v} onClick={() => setView(v)} className="seg-btn">
              {v[0].toUpperCase() + v.slice(1)}
            </button>
          ))}
        </div>
        <div className="row" style={{ ["--gap" as string]: "6px" }}>
          <span className="subtle" style={{ fontWeight: 700 }}>Zoom</span>
          {ZOOMS.map((z) => (
            <button key={z} className="chip" aria-pressed={zoom === z} aria-current={zoom === z}
              onClick={() => { setZoom(z); if (view === "board") setView("timeline"); }}>{ZOOM_LABELS[z]}</button>
          ))}
        </div>
        <div className="row" style={{ ["--gap" as string]: "6px" }}>
          <span className="subtle" style={{ fontWeight: 700 }}>Sort</span>
          {(Object.keys(SORT_LABEL) as Sort[]).map((s) => (
            <button key={s} className="chip" aria-pressed={sort === s} aria-current={sort === s} onClick={() => setSort(s)}>{SORT_LABEL[s]}</button>
          ))}
        </div>
      </div>

      {board.what_moved.length > 0 && (
        <div className="info"><b>What moved in the last month:</b> {board.what_moved.map((p) => `${p.title} → ${p.status}`).join(" · ")}</div>
      )}

      {all.length === 0 && view !== "timeline" ? (
        <Empty title="No promises catalogued yet">Promises are imported automatically from official lists of election commitments.</Empty>
      ) : view === "board" ? (
        <section className="hscroll" aria-label="Project board">
          <div className="board">
            {board.columns.map((col) => (
              <div key={col.name} className="board-col">
                <header><span><span className="dot" style={{ background: `var(--s-${STATUS_KEY[col.name]})` }} />{col.name}</span><span className="mono">{col.items.length}</span></header>
                {sortItems(col.items, sort).map((p) => <Card key={p.id} p={p} col={col.name} />)}
              </div>
            ))}
          </div>
        </section>
      ) : view === "timeline" ? (
        <TimelineView tl={timelines[zoom]} zoom={zoom} order={all} />
      ) : (
        <section className="card hscroll" style={{ padding: 0 }}>
          <table className="list" style={{ minWidth: 820 }}>
            <caption className="sr-only">Promises of the {label}</caption>
            <thead><tr><th>Promise</th><th>Portfolio</th><th>Promised</th><th>Deadline</th><th>Status</th><th>Confidence</th></tr></thead>
            <tbody>
              {all.map((p) => (
                <tr key={p.id}>
                  <td><Link href={`/promises/${p.id}/`} style={{ fontWeight: 700, color: "var(--ink)" }}>{p.title}</Link></td>
                  <td>{p.portfolio}</td><td className="mono">{date(p.made_on)}</td><td className="mono">{date(p.deadline)}</td>
                  <td><StatusPill status={p.status} /></td><td className="mono">{p.confidence ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}

function Card({ p, col }: { p: PromiseSummary; col: string }) {
  const months = Math.floor(p.inactive_days / 30);
  return (
    <Link href={`/promises/${p.id}/`} className="pcard" style={{ ["--c" as string]: `var(--s-${STATUS_KEY[col]})` }}>
      <span className="subtle" style={{ fontWeight: 700 }}>{p.portfolio}</span>
      <b>{p.title}</b>
      <span className="row between subtle"><span>{p.deadline ? `Due ${date(p.deadline)}` : `Promised ${date(p.made_on)}`}</span><span className="mono">{p.confidence ?? "—"}</span></span>
      {p.needs_primary_source && <span className="tag s-stall">AWAITING PRIMARY SOURCE</span>}
      {months >= 6 && <span className="tag s-none">NO PUBLIC ACTIVITY FOUND · {months} MONTHS</span>}
      {p.tried_elsewhere.length > 0 && <span className="tag" style={{ background: "var(--accent-soft)", color: "var(--accent-ink)" }}>TRIED ELSEWHERE: {p.tried_elsewhere.join(", ")}</span>}
      {p.days_overdue > 0 && <span className="tag s-bad">{p.days_overdue} DAYS PAST DEADLINE</span>}
    </Link>
  );
}

function TimelineView({ tl, zoom, order }: { tl: Timeline; zoom: Zoom; order: PromiseSummary[] }) {
  if (!tl) return <Empty title="Nothing to show at this zoom yet" />;
  const xs = [...tl.rows.flatMap((r) => [r.start, r.end, r.deadline ?? r.end]), ...tl.ticks.map((t) => t.x), tl.today];
  const lo = Math.min(...xs), hi = Math.max(...xs) + (zoom === "decade" ? 1 : 0.15);
  const pos = (x: number) => `${(((x - lo) / (hi - lo)) * 100).toFixed(2)}%`;
  const width = (a: number, b: number) => `${Math.max(1.2, ((b - a) / (hi - lo)) * 100).toFixed(2)}%`;
  // At most ~12 labelled ticks, so month/quarter labels never squash together; the rest are plain lines.
  const every = Math.max(1, Math.ceil(tl.ticks.length / 12));
  // Rows follow the chosen sort (the server sends them in a fixed order); governments stay oldest-first.
  const rank = new Map(order.map((p, i) => [p.id, i]));
  const rows = zoom === "decade" ? tl.rows : [...tl.rows].sort((a, b) => (rank.get(a.id) ?? 1e9) - (rank.get(b.id) ?? 1e9));
  // Group rows under period headings (e.g. each year) when the zoom groups promises by when they were made.
  const groups = zoom !== "decade" && tl.groups && tl.groups.length > 1
    ? tl.groups.map((g) => ({ label: g.label, rows: rows.filter((r) => g.promise_ids.includes(r.id)) })).filter((g) => g.rows.length)
    : [{ label: "", rows }];
  return (
    <section className="card hscroll" aria-label={`Timeline, ${ZOOM_LABELS[zoom]} zoom`}>
      <div className="tl">
        <div className="tl-row">
          <span className="kicker">{zoom === "decade" ? "Government" : "Promise"}</span>
          <div className="tl-axis">{tl.ticks.map((t, i) => (
            <span key={t.key} className={i % every === 0 ? "tl-tick" : "tl-tick tl-tick-minor"} title={t.label} style={{ left: pos(t.x) }}>
              {i % every === 0 ? t.label : ""}
            </span>
          ))}</div>
        </div>
        {tl.rows.length === 0 && <Empty title="Nothing to show at this zoom yet" />}
        {groups.map((g) => (<div key={g.label || "all"} className="stack" style={{ ["--gap" as string]: "10px" }}>
        {g.label && <div className="tl-group"><b>{g.label}</b> <span className="subtle">· made {g.rows.length === 1 ? "1 promise" : `${g.rows.length} promises`}</span></div>}
        {g.rows.map((r) => {
          const key = STATUS_KEY[r.status] ?? "none";
          return (
            <div key={r.id} className="tl-row">
              <span style={{ fontSize: 14, lineHeight: 1.25 }}>
                {zoom === "decade" ? <b>{r.title}</b> : <Link href={`/promises/${r.id}/`} style={{ fontWeight: 700, color: "var(--ink)" }}>{r.title}</Link>}
                <br /><span className="subtle">{zoom === "decade" ? `${r.promises ?? 0} promises tracked` : `${r.lane ?? ""} · ${r.status}`}</span>
              </span>
              <div className="tl-track">
                {zoom === "decade" ? (
                  <div className="tl-bar" title={r.delivery_rate == null ? "No promises tracked for this government yet" : `${r.delivery_rate}% delivered`}
                    style={{ left: pos(r.start), width: width(r.start, r.end), background: party(r.party).colour, borderColor: party(r.party).colour, color: party(r.party).ink }}>
                    {r.delivery_rate == null ? "" : `${r.delivery_rate}% delivered`}
                  </div>
                ) : (
                  <div className="tl-bar" style={{ left: pos(r.start), width: width(r.start, r.end), background: `var(--s-${key}-bg)`, borderColor: `var(--s-${key})` }}>
                    {r.status}
                  </div>
                )}
                {(r.milestones ?? []).map((m, i) => <span key={i} className="tl-ms" style={{ left: pos(m.x) }} title={`${m.type}: ${m.label ?? ""}`} />)}
                <span className="tl-today" style={{ left: pos(tl.today) }} aria-hidden="true" />
                {r.deadline != null && <span className="tl-deadline" style={{ left: pos(r.deadline) }} title="Promised deadline" />}
              </div>
            </div>
          );
        })}
        </div>))}
        <p className="subtle" style={{ margin: "8px 0 0" }}>● milestone · <span style={{ color: "var(--s-bad)" }}>▮</span> promised deadline · <span style={{ color: "var(--accent)" }}>▮</span> today</p>
      </div>
    </section>
  );
}
