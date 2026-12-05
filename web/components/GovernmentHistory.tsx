import Link from "next/link";
import type { Government } from "@/lib/types";
import { StatusPill } from "./ui";
import { date, monthYear, party } from "@/lib/format";

const year = (iso: string) => {
  const d = new Date(iso);
  return d.getUTCFullYear() + (d.getUTCMonth() * 30.44 + d.getUTCDate()) / 365.25;
};

/** Who has governed, as one coloured bar per government, with year ticks. Server-rendered, no JS needed. */
export default function GovernmentHistory({ governments, generated }: { governments: Government[]; generated: string }) {
  if (!governments.length) return null;
  const from = Math.floor(year(governments[0].start));
  const to = year(generated) + 0.3;
  const pct = (y: number) => `${(100 * (y - from)) / (to - from)}%`;
  const ticks: number[] = [];
  const span = to - from;   // aim for about 6–8 labels so they never overlap, even on a phone
  const step = span > 40 ? 10 : span > 20 ? 5 : span > 10 ? 2 : 1;
  for (let y = Math.ceil(from / step) * step; y <= to; y += step) ticks.push(y);
  const parties = [...new Set(governments.map((g) => g.party))];

  return (
    <section className="card stack" aria-labelledby="gov-history">
      <div className="row between">
        <h2 id="gov-history">Who has governed since {from}</h2>
        <span className="row" style={{ ["--gap" as string]: "10px" }}>
          {parties.map((p) => <span key={p} className="row subtle" style={{ ["--gap" as string]: "4px" }}>
            <span style={{ width: 12, height: 12, borderRadius: 3, background: party(p).colour, display: "inline-block" }} />{party(p).short}</span>)}
        </span>
      </div>
      <div style={{ position: "relative", height: 74 }} role="img"
        aria-label={governments.map((g) => `${g.leader} (${party(g.party).short}) ${g.start.slice(0, 4)} to ${g.end ? g.end.slice(0, 4) : "now"}`).join("; ")}>
        {governments.map((g) => {
          const s = year(g.start), e = g.end ? year(g.end) : to;
          const wide = e - s > (to - from) / 14;
          const p = party(g.party);
          return (
            <div key={g.id} title={`${g.label}: ${date(g.start)} – ${g.end ? date(g.end) : "now"}`}
              style={{ position: "absolute", left: pct(s), width: `calc(${pct(e)} - ${pct(s)})`, top: 0, height: 46,
                       background: p.colour, color: p.ink, borderRight: "2px solid #fff", borderRadius: 4, overflow: "hidden",
                       display: "flex", alignItems: "center", padding: "0 6px", fontSize: 12, fontWeight: 800, whiteSpace: "nowrap" }}>
              {wide ? g.leader?.split(" ").slice(-1)[0] : ""}
            </div>
          );
        })}
        {ticks.map((t) => <span key={t} className="mono subtle" style={{ position: "absolute", left: pct(t), top: 54, fontSize: 11, transform: "translateX(-50%)" }}>{t}</span>)}
      </div>
      {governments.some((g) => g.promise_list?.length) && (
        <div className="stack" style={{ ["--gap" as string]: "12px" }}>
          <h3 style={{ fontSize: 16 }}>Past governments&apos; headline promises</h3>
          {[...governments].reverse().filter((g) => g.promise_list?.length).map((g) => (
            <div key={g.id} className="stack" style={{ ["--gap" as string]: "6px" }}>
              <span className="row" style={{ ["--gap" as string]: "8px" }}>
                <span className="pill" style={{ background: party(g.party).colour, color: party(g.party).ink }}>{party(g.party).short}</span>
                <b>{g.label}</b> <span className="subtle mono">{g.start.slice(0, 4)}–{g.end ? g.end.slice(0, 4) : "now"}</span>
              </span>
              <ul style={{ margin: 0, paddingLeft: 20 }} className="stack">
                {g.promise_list.map((p) => (
                  <li key={p.id} style={{ fontSize: 14 }}>
                    <span className="row" style={{ ["--gap" as string]: "8px" }}>
                      <Link href={`/promises/${p.id}/`} style={{ color: "var(--ink)", fontWeight: 700 }}>{p.title}</Link>
                      <StatusPill status={p.status} />
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <p className="subtle" style={{ margin: 0 }}>A first selection of well-documented promises, each with its source. More are being added.</p>
        </div>
      )}
      <details>
        <summary style={{ cursor: "pointer", fontWeight: 700 }}>All {governments.length} governments</summary>
        <table className="list" style={{ marginTop: 10 }}>
          <thead><tr><th>Government</th><th>Party</th><th>From</th><th>To</th><th>Promises</th></tr></thead>
          <tbody>
            {[...governments].reverse().map((g) => (
              <tr key={g.id}>
                <td style={{ fontWeight: 700 }}>{g.label}</td>
                <td><span className="pill" style={{ background: party(g.party).colour, color: party(g.party).ink }}>{party(g.party).short}</span></td>
                <td className="mono nowrap" title={date(g.start)}>{monthYear(g.start)}</td><td className="mono nowrap" title={g.end ? date(g.end) : ""}>{g.end ? monthYear(g.end) : "now"}</td>
                <td className="mono">{g.promises ? <>{g.promises}{g.delivered_pct != null && <><br /><span className="subtle">{g.delivered_pct}% delivered</span></>}</> : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="subtle" style={{ margin: "8px 0 0" }}>Promises are tracked from each government&apos;s term once its commitments are loaded; earlier governments show the dates only for now.</p>
      </details>
    </section>
  );
}
