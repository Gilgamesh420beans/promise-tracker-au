import Link from "next/link";
import { STATUS_KEY, band, party } from "@/lib/format";

export function PartyChip({ id, label }: { id: string | null | undefined; label?: string }) {
  const p = party(id);
  return <span className="pill party" style={{ background: p.colour, color: p.ink }}>{label ?? p.short}</span>;
}

export function StatusPill({ status, prefix }: { status: string; prefix?: string }) {
  return <span className={`pill s-${STATUS_KEY[status] ?? "none"}`}>{prefix ? `${prefix}: ` : ""}{status}</span>;
}

export function Meter({ score }: { score: number | null }) {
  const on = score == null ? 0 : Math.round(score / 20);
  return (
    <span className="meter" role="img" aria-label={`Reliability ${score ?? "not scored"} of 100, ${band(score)}`}>
      {[0, 1, 2, 3, 4].map((i) => <span key={i} className={i < on ? "on" : ""} />)}
    </span>
  );
}

export function Score({ score }: { score: number | null }) {
  return (
    <span className="stack" style={{ ["--gap" as string]: "4px", alignItems: "flex-end" }}>
      <span className="mono" style={{ fontSize: 22, fontWeight: 600 }}>{score == null ? "—" : score.toFixed(1)}</span>
      <Meter score={score} />
      <span className="subtle">{band(score)}</span>
    </span>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div style={{ border: "1.5px dashed #C4CCD6", borderRadius: 12, padding: 16, fontSize: 14 }} className="stack muted">
      <b style={{ color: "var(--ink)" }}>{title}</b>
      {children}
    </div>
  );
}

export function Breadcrumb({ items }: { items: { href?: string; label: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="subtle" style={{ fontSize: 14 }}>
      {items.map((it, i) => (
        <span key={i}>{i > 0 && " › "}{it.href ? <Link href={it.href}>{it.label}</Link> : it.label}</span>
      ))}
    </nav>
  );
}
