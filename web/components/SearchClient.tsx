"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { StatusPill } from "@/components/ui";

export interface SearchItem { id: string; title: string; jurisdiction: string; status: string; portfolio: string | null; topics: string[] }

export default function SearchClient({ items }: { items: SearchItem[] }) {
  const [q, setQ] = useState("");
  useEffect(() => { setQ(new URLSearchParams(window.location.search).get("q") ?? ""); }, []);
  const results = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return items.filter((p) => {
      const hay = [p.title, p.portfolio ?? "", p.jurisdiction, ...p.topics].join(" ").toLowerCase();
      return words.every((w) => hay.includes(w));
    });
  }, [q, items]);

  return (
    <>
      <form role="search" className="row" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="q" className="sr-only">Search promises</label>
        <input id="q" name="q" value={q} onChange={(e) => setQ(e.target.value)} type="search" placeholder="e.g. apprentices, bail, Free TAFE" autoFocus
          style={{ flex: "1 1 320px", height: 52, padding: "0 16px", font: "inherit", fontSize: 17, border: "1.5px solid #C4CCD6", borderRadius: 12 }} />
      </form>
      {q && <p className="muted" aria-live="polite">{results.length} result{results.length === 1 ? "" : "s"} for “{q}”</p>}
      <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {results.map((p) => (
          <li key={p.id} className="card row between">
            <Link href={`/promises/${p.id}/`} style={{ fontWeight: 800, color: "var(--ink)" }}>{p.title}</Link>
            <span className="row" style={{ ["--gap" as string]: "8px" }}><span className="subtle">{p.jurisdiction}</span><StatusPill status={p.status} /></span>
          </li>
        ))}
      </ul>
    </>
  );
}
