# Capacity Compass

A tool for Illinois DCFS staff working on foster home recruitment and retention.

It answers three questions a licensing supervisor or recruitment lead asks every week: **how much placement capacity do we have, which way is it moving, and which homes do I call first?**

Built from the three DCFS extracts covering 1 January 2022 to 1 July 2026 — 6,063 licensed foster homes, 16,139 children and 51,994 placements. Every figure describes the position on 1 July 2026, the last day of the extract.

---

## What the data says

I spent the first part of this task reading the data rather than building against it, and three findings shaped everything that followed.

**Capacity is shrinking, and recruitment is not the whole story.** Licensed homes peaked at 4,889 in March 2024 and stand at 3,395 — down 30.6%. Over the last twelve months, 159 homes were newly licensed and 1,281 licences ended: eight homes lost for every one recruited. A recruitment-only tool would be aiming at the smaller half of the problem.

**Homes disengage before they leave.** Comparing every home's final six months against its own occupancy a year earlier: homes whose licence ended fell from 50.8% occupied to 26.4%, a 24.4-point drop, and 18.5% took no placement at all in their last six months. Homes that stayed licensed moved the other way, 66.8% to 78.6%, with only 0.4% sitting fully empty. An exiting home was roughly forty times more likely to have gone completely quiet, and that gap is the basis for triaging on current engagement.

**Teenagers are roughly nine times harder to place than infants.** 1,740 open homes will accept a newborn; 950 will accept a seventeen-year-old — while teenagers are the largest group in care. Children per willing home runs from 0.06 at age 0 to 0.58 at age 17. In Cook County the shortage is acute: 1,933 children in care against 156 licensed homes, and only 16% of its foster home placements keep a child in the county.

## The product

Five views, each answering one of those questions.

| View | Question it answers |
| --- | --- |
| **Overview** | Is capacity growing or shrinking, what is due for renewal, and where do I start? |
| **Renewal worklist** | Which specific homes need a call this week, and why? |
| **Recruitment** | Which county, and which age band, is short of homes? |
| **Counties** | How does my county compare, and where do our children actually go? |
| **How this is measured** | What does each number count? |

The worklist is the operational heart of it. Every open licence lands in one of four queues, and each row carries plain-language reasons a worker can verify against the case file — *"Licence expires in 12 days"*, *"Empty for about 6 months"*, *"Occupancy down 94 points against the previous six months"*.

| Queue | Meaning | Homes |
| --- | --- | ---: |
| **Act now** | Expires within 90 days and has gone quiet | 362 |
| **Reach out** | Gone quiet, but there is runway to re-engage | 307 |
| **Confirm renewal** | Actively fostering, expires soon — paperwork only | 1,095 |
| **Routine** | Actively fostering, with time in hand | 1,631 |

Filters live in the URL, so "Cook County homes expiring inside 30 days" is a link somebody can paste into an email. Each operational table exports to CSV, because the actual next step is usually a spreadsheet handed to a team.

---

## Method, and the decisions behind it

These are the judgement calls. They are also documented in-product, under **How this is measured**, because the person who needs to know what "occupied" means is the person reading the number.

### Occupancy is a union of days, not a sum

`n_days_active` counts days on which a home had at least one child placed. Two children on the same day count once. The data dictionary does not say this, so I verified it: reconstructing the union of each home's placement intervals reproduces `n_days_active` **exactly for all 6,063 homes**. Summing `placement_length` instead disagrees for 3,551 of them (58.6%), because most homes host children concurrently.

This is asserted in `test_reconciliation.py`, along with a second test confirming that the naive sum would have been wrong — otherwise the first test would pass for the wrong reason.

### Utilization divides by *observable* licensed days

`n_days_licensed` is the full licence span, and for 4,622 homes (76%) that span starts before the extract opens or ends after it closes. Dividing occupied days by it charges a home for time nobody could observe. Utilization here uses the part of the licence inside the observation window; for 1,180 homes the difference exceeds ten percentage points.

### There is no risk score, deliberately

My first instinct was to predict which homes would close, and the early numbers looked spectacular — homes in the lowest utilization quintile closed at 76% against 20% for the highest. That result is an artifact. Two things are wrong with it:

1. **Leakage.** Lifetime utilization includes the wind-down period, so the outcome is baked into the predictor. Measuring utilization over a home's *first* year instead, the signal nearly vanishes: 36.9% closure against 31.1%.
2. **There is nothing to predict.** Each home appears once, with one licence period. For a home still licensed, the expiry date is already recorded. A model "forecasting" closure would be an expensive lookup — and testing it produces a perfect score, which is how I caught it.

What is genuinely unknown is whether a home will *renew*, and the extract contains no renewal decisions to learn from. So the tool sorts rather than scores, using two facts a worker can check: when the licence expires, and whether the home is still fostering. The wind-down comparison justifies the second one without pretending to be a forecast.

Thresholds (90 days to expiry, 25% occupancy, a 20-point decline) are named constants in `etl/config.py` with the reasoning attached. They are calibration, not truth, and a supervisor should be able to argue with them.

### Scope rules

Only `foster_home` placements are attributed to a licensed home. `kin` placements carry no provider ID — a relative caring for a child is not a licensed home — and `nonfamily` rows point at 330 provider IDs absent from the licensed-home extract, which is congregate care and outside the brief. Both exclusions are asserted rather than assumed.

Children are counted against the county they were removed from; homes against the county they are licensed in. A county can therefore hold more homes than children — it is hosting children from elsewhere.

### Data notes

- The extract contains both **Vermilion** and **Vermillion** as separate counties (103 in total; Illinois has 102). I left them as supplied rather than merging on an assumption, and disclosed it in-product.
- Six children have no recorded age. They are excluded from age breakdowns only, not from headcounts.
- An in-progress placement is right-censored at 1 July 2026 rather than left null. All 8,071 children with no discharge date have a placement ending exactly on that day, which is how the tool identifies current occupancy.
- Every currently open licence expires on or before 23 February 2027. The whole licensed pool comes up for renewal within eight months, which is why the renewal calendar is on the front page.

---

## Architecture

```
etl/         Python. Reads the three CSVs, derives every metric, writes SQLite.
backend/     FastAPI. Read-only API over that database, plus the built frontend.
frontend/    React + TypeScript + Vite + Tailwind + Recharts.
```

**Why a precomputed read model.** The source data is immutable and the analysis is not trivial — interval unions, monthly snapshots across 103 counties, age grids. Computing it once at build time makes every request a lookup, keeps the analysis in one reviewable place instead of scattered across SQL strings, and means the API has no heavy dependencies: pandas and numpy build the database and are then left behind in the Docker build. The whole thing rebuilds from the CSVs in about four seconds.

**Why SQLite.** Two megabytes of read-only data. A database server would be infrastructure to run, secure and pay for, in exchange for nothing.

**Why one service.** The frontend build is served by the same process as the API. Reviewers get one URL, there is no CORS to configure, and there is one thing to deploy. The split dev setup (Vite on :5173 proxying to :8000) still gives hot reload.

### Security posture

This assessment is a public, read-only presentation of pseudonymized extracts: the supplied files contain integer IDs, not names or addresses. It has no account or write workflow, but the service still treats its inputs and failure details defensively:

- Connections open with SQLite's `mode=ro` URI, so writes are refused by the driver rather than by convention. There is a test that asserts `DELETE` raises.
- Every value is bound as a query parameter. The two things SQL cannot bind — sort column and direction — are checked against fixed allow-lists, and anything else returns 422. Tested with `name; DROP TABLE provider` and friends.
- CSV ingestion uses strict schemas, canonical integer IDs and cross-file reconciliation before publishing a database. A failed rebuild cannot replace the last valid read model.
- Static file paths are resolved and confirmed to be inside the build directory before being served; traversal attempts fall back to the app shell.
- Unhandled exceptions and missing-database errors are logged server-side and return generic messages, so no stack trace, SQL fragment or filesystem path reaches a browser.
- CORS is an explicit origin list, never `*`. Only `GET` is allowed.
- Page sizes are capped server-side regardless of what the client asks for.
- Browser responses set CSP, clickjacking, MIME-sniffing, referrer and permissions protections. Production builds contain no source maps or third-party font requests.
- CSV exports neutralize spreadsheet formula prefixes before download.
- The container runs as an unprivileged user.
- CI audits both dependency trees; the reviewed Python and npm lock states report no known vulnerabilities.

---

## Running it

Requires Python 3.10+ and Node 22+.

```bash
make install     # backend and frontend dependencies
make data        # build the read model from the CSVs (~4s)
make api         # API on :8000
make web         # frontend on :5173, in a second terminal
```

Or `docker compose up`.

To run it exactly as deployed — one service, one URL:

```bash
cd frontend && npm run build && cd ..
cd backend && uvicorn app.main:app --port 8000
# http://localhost:8000
```

API documentation is at `/docs`.

### Tests

```bash
make test    # 215 backend tests, 56 frontend tests
make lint    # Ruff + ESLint + TypeScript
make audit   # Python and npm vulnerability databases
```

The suite is weighted towards the things that would be embarrassing to get wrong: interval arithmetic edge cases, the reconciliation against the source CSVs, injection and traversal attempts, and page-level render tests that assert on text a DCFS user would actually read. `test_contract.py` parses the frontend's TypeScript interfaces and diffs them against the Pydantic models, so a renamed field breaks CI instead of surfacing as `undefined` in a browser.

### Deploying

`render.yaml` deploys the single-service Docker image on Render's free tier. Any platform that builds a Dockerfile works the same way — the read model is baked in at build time, so there is no database to provision and no migration to run. Automatic deployment is disabled so the reviewed submission remains frozen until an explicit deploy.

---

## What I would do next

- **A county map.** A choropleth would make the geography obvious in a way the table does not. I left it out rather than ship a version that needed a boundary file I had not verified against the county names in this extract, including the Vermilion/Vermillion duplication.
- **Recruitment funnel data.** The brief describes prospective foster parents moving through background checks before licensing. None of that is in these extracts, so the tool can show where homes are needed but not where the pipeline is leaking.
- **Distance rather than county boundaries.** "Out of county" is a crude proxy for school disruption — a placement fifteen miles away across a county line may be less disruptive than one sixty miles away within it. Geocoded locations would sharpen this considerably.
- **Outcome tracking.** The tool identifies homes to contact; it cannot yet tell you whether contacting them worked. Recording outreach against a home and comparing renewal rates would turn the triage rules from a reasonable heuristic into something measurable.
- **Screen-reader review.** The markup is semantic, focus is visible, tables are captioned and sorting is announced. Automated axe checks run across every route, but a hands-on review with the screen readers and browsers used by agency staff should still happen before production use.

---

## A note on the repository

This repo contains the DCFS extracts, because the read model is built from them and I wanted the build to be reproducible from a clean checkout. If that is not appropriate for a public repository, the data directory can be removed and supplied at build time — nothing else changes.
