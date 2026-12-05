import type { Metadata } from "next";
import { api } from "@/lib/api";
import { FACTOR_LABELS, KIND_LABEL } from "@/lib/format";
import { FRAMING_LABELS } from "@/lib/types";

export const metadata: Metadata = { title: "How we judge" };

const STATUSES: [string, string][] = [
  ["Not started", "No bill, funding or program yet."],
  ["In progress", "Bill introduced, funding allocated or program opened."],
  ["Delivered", "Law in force or program operating as promised. Needs a source scoring 85+."],
  ["Partly delivered", "Delivered, but smaller, later or narrower than promised — the gap is stated."],
  ["Stalled", "No measurable movement for 12 months, or the bill is blocked."],
  ["Broken", "Deadline passed without delivery. Needs a source scoring 85+."],
  ["Cancelled", "The party publicly said it will not proceed."],
  ["Quietly dropped", "Never set automatically. Instead we show “no public activity found for N months”."],
];

export default async function Methodology() {
  const [m, ai] = await Promise.all([api.methodology(), api.ai()]);
  return (
    <div className="wrap stack" style={{ ["--gap" as string]: "28px", maxWidth: 900 }}>
      <div className="stack" style={{ ["--gap" as string]: "8px" }}>
        <span className="kicker">Scoring v{m.version} · automatic rules v{m.rules_version}</span>
        <h1>How we judge</h1>
        <p className="muted" style={{ fontSize: 18, margin: 0 }}>The same rules apply to every party. This site runs automatically: every fortnight it collects public records, links them to promises and applies the written rules below. Every score can be opened to see why.</p>
      </div>
      <section className="card stack">
        <h2>Promise statuses</h2>
        <table className="list"><tbody>{STATUSES.map(([s, d]) => <tr key={s}><td style={{ fontWeight: 800, width: 180 }}>{s}</td><td>{d}</td></tr>)}</tbody></table>
      </section>
      <section className="card stack">
        <h2>What the automatic rules will and won&apos;t do</h2>
        <ul className="stack" style={{ margin: 0, paddingLeft: 20, ["--gap" as string]: "8px" }}>
          <li>A bill, Act or official dataset is linked to a promise only when it clearly names it; news must match even more strongly.</li>
          <li>&ldquo;Delivered&rdquo; and &ldquo;Broken&rdquo; need at least one source scoring 85 or more — usually the law itself or official data.</li>
          <li>News and industry claims are shown, but can never downgrade a status on their own.</li>
          <li>&ldquo;Cancelled&rdquo; needs the government&apos;s own statement, not a news report.</li>
          <li>Silence is never a verdict: we show &ldquo;no public activity found for N months&rdquo; instead of calling a promise dropped.</li>
          <li>Opposition and crossbench commitments are listed but not judged, because they can&apos;t be delivered from outside government.</li>
          <li>Every automatic decision is labelled as automatic and dated. Spot an error? Use &ldquo;Suggest a correction&rdquo;.</li>
        </ul>
      </section>
      <section className="card stack" id="ai">
        <h2>How the AI reader is used, and kept in check</h2>
        <p className="muted" style={{ margin: 0 }}>
          {ai.enabled
            ? `An AI model (${ai.model}, instructions v${ai.prompt_version}) has read ${ai.sources_read} sources so far.`
            : "The AI reader isn't switched on yet; until it is, articles are linked by keyword matching only."}
          {" "}It reads; written rules decide. It can&apos;t change a promise&apos;s status on its own.
        </p>
        <h3>What it does</h3>
        <ul className="stack" style={{ margin: 0, paddingLeft: 20, ["--gap" as string]: "8px" }}>
          <li><b>Sorts promises into issues</b> such as housing or health. A promise can sit under two issues: training construction workers is a skills promise that also serves housing supply.</li>
          <li><b>Reads each new article and release once</b> and records which promise it is about, whether it reports progress, a setback, a cancellation or just the government&apos;s own claim, and any figures.</li>
          <li><b>Finds cause-and-effect claims</b> (&ldquo;this policy caused that&rdquo;, &ldquo;this government caused inflation&rdquo;) and grades them on the evidence, below.</li>
          <li><b>Flags misleading framing</b>, applying the same test whichever party or policy is involved.</li>
          <li><b>During election campaigns</b>, spots new promises. One is added only if it is specific and confirmed by the party&apos;s own announcement or by two separate outlets.</li>
          <li><b>Looks for similar policies elsewhere</b> that have been formally evaluated, overseas or in other states.</li>
        </ul>
        <h3>The safeguards</h3>
        <ul className="stack" style={{ margin: 0, paddingLeft: 20, ["--gap" as string]: "8px" }}>
          <li><b>Names hidden.</b> Party and politician names are replaced with labels such as &ldquo;Party A&rdquo; before the AI reads, and the labels are shuffled for every article, so it can&apos;t lean on views about a party.</li>
          <li><b>Quotes checked by code.</b> Every finding must quote the source exactly. If the quote isn&apos;t in the text, the finding is thrown away.</li>
          <li><b>A second, independent check.</b> Every cause-and-effect claim is checked again separately. The lower of the two grades is used.</li>
          <li><b>Compared with other places.</b> If a claim is about something like inflation or unemployment, the official figures are compared with similar countries over the same period. If they moved the same way, timing alone can&apos;t show this government caused it.</li>
          <li><b>Comparisons must cite an evaluation.</b> A &ldquo;tried elsewhere&rdquo; example is kept only if a passage from a government evaluation, audit, international body or peer-reviewed study supports it, and a second check agrees the verdict isn&apos;t overstated. News and memory don&apos;t count.</li>
          <li><b>Never from memory.</b> The AI is told to use only the text in front of it.</li>
          <li><b>Spending capped</b> each run, and every answer is stored so the same item is never paid for twice.</li>
        </ul>
        <h3>How claims are graded</h3>
        <table className="list"><tbody>
          <tr><td style={{ fontWeight: 800, width: 230 }}>A · Backed by an evaluation</td><td>A study, audit, evaluation or modelling compared what happened with what would have happened otherwise.</td></tr>
          <tr><td style={{ fontWeight: 800 }}>B · Backed by official data</td><td>Official figures show the change, but nothing rules out other causes.</td></tr>
          <tr><td style={{ fontWeight: 800 }}>C · Timing or opinion only</td><td>Rests on timing, examples or a view, or comparable places saw the same change.</td></tr>
          <tr><td style={{ fontWeight: 800 }}>D · No evidence given</td><td>Nothing offered in support.</td></tr>
        </tbody></table>
        <p className="muted" style={{ margin: 0 }}>Only A and B claims count towards &ldquo;Did it work?&rdquo;. C and D claims are still shown, clearly labelled, so readers can see what&apos;s being said.</p>
        <h3>Framing we flag</h3>
        <table className="list"><tbody>{Object.values(FRAMING_LABELS).map((f) => <tr key={f.label}><td style={{ fontWeight: 800, width: 230 }}>{f.label}</td><td>{f.detail}</td></tr>)}</tbody></table>
        <p className="muted" style={{ margin: 0 }}>The checks are symmetrical: a rail project reported only by its cost and an asset sale reported only by its proceeds are both flagged, whichever side is in government.</p>
        <h3>Limits</h3>
        <p className="muted" style={{ margin: 0 }}>The AI will sometimes misread an article. Its findings are labelled, quoted and linked so you can check them, and corrections can be made. Paywalled articles are often read from their summary only, which is noted. Tone is a judgement about presentation, not truth.</p>
      </section>

      <section className="card stack">
        <h2>Source reliability score</h2>
        <p className="mono" style={{ margin: 0, fontSize: 15 }}>{m.formula}</p>
        <table className="list">
          <thead><tr><th>Factor</th><th>Weight</th></tr></thead>
          <tbody>{Object.entries(m.weights).map(([k, w]) => <tr key={k}><td>{FACTOR_LABELS[k] ?? k} ({k})</td><td className="mono">{Math.round(w * 100)}%</td></tr>)}</tbody>
        </table>
        <h3>Source type scores</h3>
        <table className="list"><tbody>{Object.entries(m.type_scores).sort((a, b) => b[1] - a[1]).map(([k, v]) => <tr key={k}><td>{KIND_LABEL[k] ?? k}</td><td className="mono">{v}</td></tr>)}</tbody></table>
        <p className="muted" style={{ margin: 0 }}>Bands: {m.bands.map((b) => `${b.label} ${b.min}+`).join(" · ")}. An outlet&apos;s politics never changes its score — only measurable behaviour (corrections, Press Council and ACMA findings, sourcing) and declared conflicts of interest. Until an outlet&apos;s record has been checked, its track-record factor is capped at 70: unknown is not the same as clean.</p>
      </section>
    </div>
  );
}
