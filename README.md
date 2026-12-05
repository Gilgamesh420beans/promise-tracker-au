# Promise Tracker AU

Tracks Australian political promises against legislation, official data and news, with a
reliability score on every source. **Runs automatically with no staff and no servers.**

## How it runs

```
GitHub Actions (fortnightly, free on a public repo)
  python -m ptracker.cli update      scrape public sources -> link to promises -> score ->
                                     apply the automatic rules -> export web/data/snapshot.json
  python -m ptracker.cli guard       refuse to publish test data
  web: npm run build                 pre-build every page as plain HTML (Next.js static export)
  deploy web/out -> Cloudflare Pages (free, unlimited bandwidth)
  commit state/ptracker.db + snapshot back to the repo (the git history is the audit trail)
```

If every source fails, the run stops before deploying and GitHub emails the repo owner.
Partial failures still publish what worked. Raw fetched pages are kept 90 days as a run artifact.

## One-time setup (about 30 minutes)

1. Create a **public** GitHub repo and push this folder (public = free Actions minutes and transparency).
2. Cloudflare: create an API token from the *Edit Cloudflare Workers* template. The first run creates the Worker
   (a static-assets Worker, which is what Cloudflare now offers in place of Pages; config in `web/wrangler.jsonc`).
3. In GitHub repo Settings: secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`;
   variables `CF_WORKER_NAME`, `KOFI_USERNAME`, `PT_USER_AGENT` (e.g. `PromiseTrackerAU/1.0 (+https://yoursite; you@email)`), and optionally `AUTHORISED_BY` for the footer.
4. Ko-fi: create a page and connect PayPal or Stripe; put the page name in `KOFI_USERNAME`.
5. Run the workflow once by hand (Actions -> Scheduled data update -> Run workflow), check the site.
6. Verify each data source marked VERIFY in `config/sources.toml` (`python -m ptracker.cli probe <name>`),
   then set `enabled = true`. Start with `commitments` (PBO Election Commitments Report) so promises load automatically.
7. Point your domain at the Worker (Worker -> Settings -> Domains & Routes -> Add custom domain).

Update days are set by `REGULAR_DAYS` in `.github/workflows/update.yml` (`"1,15"` fortnightly, `"1"` monthly); campaigns add daily runs.

## Run locally

```bash
pip install -r requirements.txt
python -m ptracker.cli update --offline --out /tmp/demo.json   # whole pipeline on sample data
python -m pytest -q                                            # 38 tests
cd web && npm ci && npm run dev                                # site from web/data/snapshot.json
```

## The automatic rules (stand-in for editors)

See `ptracker/auto_review.py` and the site's "How we judge" page. In short: primary sources link at a lower
match score than news; Delivered/Broken need an 85+ source; news can't downgrade a status; Cancelled needs the
government's own statement; silence is shown as "no public activity found for N months", never as a verdict;
opposition commitments are listed but not judged; every automatic decision is labelled and dated.

The optional FastAPI server (`uvicorn ptracker.api:app`) still works for exploring the data locally,
but production doesn't need it.

---

## AI-assisted reading (optional)

Add an `ANTHROPIC_API_KEY` secret to switch it on; without it the site runs on keyword matching alone.
Settings, model and the per-run spending cap are in `config/ai.toml`; `python -m ptracker.cli ai-cost` shows spend.

| Step | What the AI does | What code checks |
| --- | --- | --- |
| Tag promises | 1-3 issues (`config/issues.toml`) and search phrases per promise | issue ids must be on the list |
| Read sources | which promise, progress/setback/cancellation/claim, figures, tone per party, framing, claims | party names masked first; every finding's quote must be in the text |
| Grade claims | a second, separate check of each cause-and-effect claim | grade = weaker of the two; official figures compared with peers (`config/indicators.toml`) |
| Campaigns | new promises during campaigns in `config/elections.toml` (runs daily then) | published only if specific and from the party itself or 2+ outlets |
| Comparisons | web search limited to evaluation sites for similar policies elsewhere | passage must be one the search returned; checker must agree |
| New issues | names topics not on the list | added only after 15+ sources, 3+ outlets, 14+ days |

The AI never changes a status itself; the existing rules do. `ptracker/ai/` holds the client, prompts, checks and grading.

## Corrections

The one manual lever. Add a row to `config/corrections.csv` and commit; the next run applies it.

| action | value | effect |
| --- | --- | --- |
| `unlink` | a source URL | detaches that source from the promise for good |
| `status` | a status name, e.g. `In progress` | sets the status; the automatic rules leave that promise alone until the row is removed |

A note is required and is shown publicly in the promise's history as "Correction: ...".

## State promises

No state publishes a machine-readable promise list, so each election has a CSV in `config/promises/`
(e.g. `qld-2024.csv`): one row per promise with a link to the party's own announcement (`Source`). A row can
also carry a starting status from research, but only with the source that shows it (`Status`, `StatusDate`,
`StatusSource`, `StatusNote`); it is labelled "initial research" on the site. Each CSV has a
`[[commitments.tables]]` entry in `config/sources.toml`. Rows are imported once; after that the automatic
rules track them, and they never move a promise backwards without official data, an audit or research.

## How it fits together

```
config/sources.toml ─► adapters (ingest/adapters.py) ─► raw copy saved (sha256)
                                                    └─► Batch: promises, sources, instruments, metrics, donations
pipeline.apply_batch ─► upsert ─► match to promises (matching.py) ─► candidate EvidenceLink
                     └─► reliability score per source *for each promise* (scoring.py)
                     └─► milestones from bills/Acts ─► status proposal (status_rules.py)
ai/run.py (if key) ─► issues, readings, graded claims, campaign promises, comparisons
corrections.py ─► auto_review.py ─► confirms strong matches, applies safe proposals ─► StatusChange (public, labelled)
cli export ─► web/data/snapshot.json ─► Next.js static pages
```

| Adapter | Source | Notes |
| --- | --- | --- |
| `commitments` | PBO Election Commitments Report; state promise CSVs in `config/` | CC BY-NC-ND: titles + link only |
| `federal_legislation` | Federal Register of Legislation API | free, no key |
| `aph_bills` | APH Bills search results | HTML; selectors keyed on `bId=` links |
| `state_bills` | Any state/territory parliament bill list | CSS selectors per parliament in config |
| `abs_sdmx` | ABS Data API (SDMX-JSON) | define series first |
| `ckan_csv` | data.gov.au datasets | CSV resource → metric series |
| `manual_csv` | CSV exports kept in the repo (e.g. NCVER) | for data with no API |
| `donations` | AEC Transparency Register; state registers (e.g. QLD EDS) | individuals aggregated, never named |
| `rss` | News, ministerial releases, auditors | metadata + short internal excerpt only |

## Rules the code enforces

- **Every automatic decision is labelled** "assessed automatically" with the rules version and date.
- **Delivered / Broken need a source scoring 85+**; only official data, audits or peer-reviewed work can downgrade a promise; Cancelled needs the government's own statement.
- **Silence is never a verdict:** the site says "no public activity found for N months" instead of "quietly dropped".
- **Opposition commitments are listed, not judged.**
- **Government's own figures** (ministerial releases) score lower on independence and are labelled as claims.
- **Conflict flags are shown, not hidden**: outlet commercial interests (time-bounded, e.g. Nine/Domain to Aug 2025) and owner donations to the promise's party.
- **Unknown ≠ clean:** an outlet's track record is capped at 70 until reviewed (`track_record_reviewed`).
- **Copyright:** only titles, links, dates, authors and a short internal excerpt are stored.
- **Audit trail:** the database is committed after every run, so git history shows every change.

## Known gaps

- Live endpoints could not be reached from the build environment; each needs one `probe` run before enabling.
- State parliament selectors, ABS series keys and ministerial RSS feeds need filling in per site.
- Budget-paper parsing (PDF/XLSX) and Hansard search are not built yet.
- Matching is keyword/overlap based; `matching.set_embedder()` is the hook for embeddings.
