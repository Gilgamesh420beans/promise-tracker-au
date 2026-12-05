import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Support this project",
  description: "Promise Tracker AU is independent, automatic and reader-supported. No ads, no party money.",
};

const KOFI = process.env.NEXT_PUBLIC_KOFI_USERNAME ?? "";

export default function Support() {
  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "28px", maxWidth: 860 }}>
      <div className="stack" style={{ ["--gap" as string]: "10px" }}>
        <span className="kicker" style={{ color: "var(--accent)" }}>Reader-supported</span>
        <h1>Keep it independent</h1>
        <p className="muted" style={{ fontSize: 19, margin: 0 }}>
          Promise Tracker AU has no ads, no paywall and takes no money from political parties. It runs automatically from
          public records, so it costs very little — but not nothing. If it helped you, you can shout it a coffee.
        </p>
      </div>

      <section className="card stack" style={{ alignItems: "flex-start" }}>
        {KOFI ? (
          <a className="kofi" href={`https://ko-fi.com/${encodeURIComponent(KOFI)}`} target="_blank" rel="noopener noreferrer">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 8h14v6a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5z" /><path d="M17 10h1.5a2.5 2.5 0 0 1 0 5H17" /><path d="M7 3v2M11 3v2" /></svg>
            Support us on Ko-fi
          </a>
        ) : (
          <div className="note">Donations open soon. (Site owner: set <code>NEXT_PUBLIC_KOFI_USERNAME</code> to show the Ko-fi button.)</div>
        )}
        <span className="subtle">Opens Ko-fi in a new tab. Payments go through PayPal or Stripe; we never see your card details.</span>
      </section>

      <section className="card stack">
        <h2>Where the money goes</h2>
        <table className="list">
          <tbody>
            <tr><td style={{ fontWeight: 800, width: 220 }}>Domain name</td><td>The site&apos;s web address, renewed yearly.</td></tr>
            <tr><td style={{ fontWeight: 800 }}>Hosting &amp; updates</td><td>Currently on free tiers. If traffic or data grows past them, donations cover the upgrade.</td></tr>
            <tr><td style={{ fontWeight: 800 }}>Legal review</td><td>An occasional check of our methods and wording by a media lawyer.</td></tr>
            <tr><td style={{ fontWeight: 800 }}>Anything left over</td><td>Adding more data sources, such as state budget papers.</td></tr>
          </tbody>
        </table>
      </section>

      <section className="card stack">
        <h2>Our independence rules</h2>
        <ul className="stack" style={{ margin: 0, paddingLeft: 20, ["--gap" as string]: "8px" }}>
          <li>We don&apos;t accept money from political parties, candidates, MPs or their staff.</li>
          <li>Donations never buy anything: no features, no say over promises, statuses or scores.</li>
          <li>The rules that decide every status are published on <Link href="/methodology/">How we judge</Link>, and apply to every party equally.</li>
          <li>We publish a yearly summary of money in and money out.</li>
        </ul>
      </section>
    </div>
  );
}
