"use client";
import { useMemo, useState } from "react";
import type { DonationsSummary, DonationYear } from "@/lib/types";

const money = (n: number) =>
  n >= 1e6 ? `$${(n / 1e6).toFixed(n >= 1e7 ? 0 : 1)}m` : n >= 1e3 ? `$${Math.round(n / 1e3)}k` : `$${Math.round(n)}`;
const pct = (a: number, b: number) => (b > 0 ? Math.round((100 * a) / b) : 0);

// Composition of everything a party received, in a fixed order with fixed meanings
const SEGMENTS = [
  { key: "named", label: "Named donations", colour: "var(--accent)" },
  { key: "other", label: "Other named receipts", colour: "#5B7FA6" },
  { key: "public", label: "Public funding", colour: "#9AA4B2" },
  { key: "hidden", label: "Undisclosed (source not published)", colour: "repeating-linear-gradient(135deg, #3A4250 0 4px, #6B7280 4px 8px)" },
] as const;

function composition(y: DonationYear) {
  const t = Object.fromEntries(y.by_type.map((x) => [x.type, x.amount])) as Record<string, number>;
  const parts = {
    named: (t["Donation"] ?? 0) + (t["Subscription"] ?? 0),
    other: (t["Other receipt"] ?? 0) + (t["Loan"] ?? 0),
    public: t["Public funding"] ?? 0,
    hidden: y.undisclosed ?? 0,
  };
  const total = y.total_reported ?? parts.named + parts.other + parts.public;
  return { parts, total };
}

export default function DonationsTracker({ data, place }: { data: DonationsSummary; place: string }) {
  const [year, setYear] = useState(data.years[0] ?? "");
  const parties = useMemo(() => data.parties.filter((p) => p.years[year]), [data, year]);

  return (
    <section className="stack" aria-labelledby="donations-h" style={{ ["--gap" as string]: "16px" }}>
      <div className="row between">
        <div className="stack" style={{ ["--gap" as string]: "4px" }}>
          <h2 id="donations-h">Who funds the parties in {place}</h2>
          <span className="muted">Money each party reported receiving, and where it came from.</span>
        </div>
        {data.years.length > 0 && (
          <div className="row" role="group" aria-label="Financial year" style={{ ["--gap" as string]: "6px" }}>
            <span className="subtle" style={{ fontWeight: 700 }}>Year</span>
            {data.years.slice(0, 6).map((y) => (
              <button key={y} className="chip" aria-pressed={year === y} aria-current={year === y} onClick={() => setYear(y)}>{y}</button>
            ))}
          </div>
        )}
      </div>

      {data.fallback && (
        <div className="info">No state register is connected yet, so this shows {place}&apos;s party branches as reported to the Australian Electoral Commission (money for federal purposes). Donations disclosed only under state law aren&apos;t included.</div>
      )}

      {parties.length === 0 ? (
        <div className="card muted">Donation data hasn&apos;t been loaded for {place} yet. It&apos;s collected automatically from electoral commission registers once they&apos;re connected.</div>
      ) : (
        <div className="grid" style={{ ["--min" as string]: "360px" }}>
          {parties.map((p) => <PartyCard key={p.party} p={p} y={p.years[year]} />)}
        </div>
      )}

      <details className="card" style={{ padding: "14px 18px" }}>
        <summary style={{ cursor: "pointer", fontWeight: 800 }}>How to read this</summary>
        <ul className="stack muted" style={{ margin: "10px 0 0", paddingLeft: 20, ["--gap" as string]: "6px", fontSize: 14 }}>
          <li><b>Undisclosed</b> = total receipts the party reported minus the receipts it itemised. It includes every gift under the disclosure threshold, so it isn&apos;t necessarily wrongdoing, but the source isn&apos;t public.</li>
          <li><b>Other named receipts</b> can include fundraising events, investment income and payments from party-linked companies or foundations; the law doesn&apos;t require them to be called donations.</li>
          <li><b>Sectors</b> are classified automatically from each donor&apos;s name, so some will be wrong or &ldquo;Unclassified&rdquo;.</li>
          <li><b>Individuals</b> are counted and summed but never named here, even though the register lists them.</li>
          <li>Party branches are combined under one party. {data.threshold_note ? `Disclosure ${data.threshold_note}.` : ""}</li>
        </ul>
        <p className="subtle" style={{ margin: "10px 0 0" }}>
          Source: {data.source ?? "electoral commission registers"}{data.register_url && <> · <a href={data.register_url} target="_blank" rel="noopener noreferrer">open the register ↗</a></>}
        </p>
      </details>
    </section>
  );
}

function PartyCard({ p, y }: { p: DonationsSummary["parties"][number]; y: DonationYear }) {
  const { parts, total } = composition(y);
  const ink = p.colour.toUpperCase() === "#F2B705" || p.colour.toUpperCase() === "#E3791C" ? "#0F1B2D" : "#FFFFFF";
  const sectors = y.by_sector.filter((s) => s.amount > 0).slice(0, 6);
  const maxSector = Math.max(1, ...sectors.map((s) => s.amount));
  return (
    <article className="card stack" style={{ ["--gap" as string]: "14px", borderTop: `5px solid ${p.colour}` }}>
      <div className="row between">
        <span className="row" style={{ ["--gap" as string]: "10px" }}>
          <span className="pill" style={{ background: p.colour, color: ink }}>{p.short}</span>
          <b>{p.name}</b>
        </span>
      </div>
      <div className="stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="mono" style={{ fontSize: 30, fontWeight: 600 }}>{money(total)}</span>
        <span className="subtle">{y.total_reported != null ? "total receipts reported" : "itemised receipts (total not in this register)"}</span>
      </div>

      <div className="stack" style={{ ["--gap" as string]: "8px" }}>
        <div className="bar" style={{ height: 14 }} role="img"
          aria-label={SEGMENTS.map((s) => `${s.label}: ${money(parts[s.key])}`).join(", ")}>
          {SEGMENTS.map((s) => parts[s.key] > 0 && (
            <span key={s.key} title={`${s.label}: ${money(parts[s.key])}`} style={{ width: `${pct(parts[s.key], total)}%`, background: s.colour }} />
          ))}
        </div>
        <ul className="stack" style={{ listStyle: "none", margin: 0, padding: 0, ["--gap" as string]: "4px", fontSize: 13 }}>
          {SEGMENTS.filter((s) => parts[s.key] > 0).map((s) => (
            <li key={s.key} className="row between">
              <span className="row" style={{ ["--gap" as string]: "8px" }}><span style={{ width: 12, height: 12, borderRadius: 3, background: s.colour }} />{s.label}</span>
              <span className="mono">{money(parts[s.key])} · {pct(parts[s.key], total)}%</span>
            </li>
          ))}
        </ul>
      </div>

      {sectors.length > 0 && (
        <div className="stack" style={{ ["--gap" as string]: "6px" }}>
          <span className="kicker">Named money by sector</span>
          {sectors.map((s) => (
            <div key={s.sector} style={{ display: "grid", gridTemplateColumns: "150px 1fr 60px", gap: 8, alignItems: "center", fontSize: 13 }}>
              <span>{s.sector}</span>
              <div className="bar" style={{ height: 8 }}><span style={{ width: `${(100 * s.amount) / maxSector}%`, background: "var(--ink)" }} /></div>
              <span className="mono" style={{ textAlign: "right" }}>{money(s.amount)}</span>
            </div>
          ))}
        </div>
      )}

      {y.top_donors.length > 0 && (
        <details>
          <summary style={{ cursor: "pointer", fontWeight: 800, fontSize: 14 }}>Largest named donors ({y.organisations} organisations)</summary>
          <ol className="stack" style={{ margin: "8px 0 0", paddingLeft: 20, ["--gap" as string]: "6px", fontSize: 13 }}>
            {y.top_donors.map((d) => (
              <li key={d.name}>
                <span className="row between" style={{ ["--gap" as string]: "8px" }}>
                  <span>{d.name} <span className="tag">{d.sector}</span></span>
                  <span className="mono">{money(d.amount)}</span>
                </span>
              </li>
            ))}
          </ol>
        </details>
      )}
      {y.individuals.count > 0 && (
        <span className="subtle">{y.individuals.count} individual donor{y.individuals.count === 1 ? "" : "s"} gave {money(y.individuals.amount)} (not named).</span>
      )}
    </article>
  );
}
