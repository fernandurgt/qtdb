# qtdb

[![CI](https://github.com/fernandurgt/qtdb/actions/workflows/ci.yml/badge.svg)](https://github.com/fernandurgt/qtdb/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Data resilience, cryptographic inventory and post-quantum readiness — priced in euros.**

Test suite: 57 pytest tests (Python core, data layer, ML/stats, snapshot
contract) + 6 JUnit/MockMvc tests (Java API), run in CI together with the
frontend build and a Docker Compose smoke test.

qtdb answers three questions for a database estate, in one place:

1. **What is exposed?** Declarative hardening rules (TLS, encryption at rest, network
   exposure, password hashing, least privilege) evaluated against the inventory, each
   finding carrying a SHA-256 evidence hash and an indicative mapping to
   NIS2 / DORA / GDPR / ISO 27001 controls, plus a remediation script per engine.
2. **What will it cost if it goes wrong?** A FAIR model (Loss Event Frequency × Loss
   Magnitude) simulated with Monte Carlo over declared assumptions, producing an
   annualised loss expectancy distribution (P10 / P50 / P90), the reduction available
   from remediation, and an investment ranking (risk retired per remediation day).
3. **Are we already late for quantum?** A cryptographic inventory exported as a
   CycloneDX 1.6 CBOM, and Mosca's theorem (X + Y > Z) evaluated per asset across
   three quantum-horizon scenarios: secrecy lifetime X, migration time Y, horizon Z.

> **Honesty note.** This is a Phase 1 MVP running on **simulated data**. Estimates are
> decision models based on declared assumptions in
> [`datasets/assumptions.yaml`](datasets/assumptions.yaml) — not predictions, not
> measurements of a real estate, and not a formal compliance assessment. Coverage
> percentages count only the controls qtdb rules can verify. Regulatory mappings and
> remediation scripts are starting points: validate with compliance and test in staging.

## Screenshots

All screenshots show **simulated data** (labelled in the UI) from the corrected
v0.4 build. Most show the dashboard consuming the Java API (`source: Java API`
badge); the executive view shows the static-snapshot fallback
(`source: snapshot`) serving the same corrected data with no backend.

### Executive view — loss expectancy and remediation ranking
![Executive view: FAIR Monte Carlo loss expectancy P10/P50/P90, loss distribution and remediation ranking for the Financial Institution profile](docs/screenshots/executive-overview.png)

### Technical view — findings by severity
![Technical view: critical, high, medium and low findings for the Financial Institution profile](docs/screenshots/technical-findings.png)

### Compliance coverage per database
![Coverage per database across NIS2, DORA, GDPR and ISO 27001, with verifiable-control denominators](docs/screenshots/compliance-coverage.png)

Coverage counts only the controls qtdb rules can verify, shown with
denominators (e.g. `67% (2/3)`) — it is not formal compliance.

### Data engineering — measured pipeline
![Data-engineering pipeline stages measured end to end, with DuckDB results over the Parquet lake](docs/screenshots/data-engineering-pipeline.png)

### ML & stats — SciPy fit and sklearn review queue
![ML and stats view: SciPy lognormal fit with descriptive KS, parametric quantiles and sklearn review queue](docs/screenshots/ml-stats.png)

## Architecture

```text
datasets/                  Simulated enterprise profiles + auditable assumptions (YAML)
  mock_enterprise_dbs.py   3 deterministic profiles (finance, healthcare, logistics)
  assumptions.yaml         Every financial constant lives here — none in code
qtdb/core/
  rules_engine.py          5 declarative hardening rules, evidence-hashed findings
  pqc_analyzer.py          Crypto inventory + Mosca X+Y>Z, multi-scenario
  risk_model.py            FAIR / Monte Carlo (NumPy, fixed seed per database)
  compliance_map.py        NIS2 / DORA / GDPR / ISO 27001 control coverage
qtdb/data/                 Columnar data-engineering layer (v0.3, see below)
  generate.py              Deterministic synthetic events at scale (NumPy -> Polars)
  schema.py                Pandera schema contract at the boundary
  security.py              SHA-256 masking + tamper-evident integrity manifest
  lake.py                  Hive-partitioned Parquet (PyArrow, zstd) + DuckDB SQL
  pipeline.py              Measured end-to-end benchmark (no estimated numbers)
  config.py                Strict Pydantic v2 config (allowlists, bounds)
qtdb/exporters/
  cyclonedx_cbom.py        CycloneDX 1.6 CBOM (JSON) export
qtdb/ml/                    SciPy loss-distribution fit · sklearn anomaly detection
                            · Arrow<->pandas interop (exploration over mock data)
backend/                    Java 21 + Spring Boot read-only REST API (see below)
qtdb/connectors/            Phase 2 (roadmap — read-only production connectors)
qtdb/predictive_ai/         Phase 3 (roadmap — attack graphs)
scripts/
  generate_snapshot.py     Deterministic JSON snapshot of the full analysis
  benchmark_data.py        Reproducible scale benchmark -> benchmark.json
docs/threat-model.md       Short threat model + honest security limits
frontend/                  React + Vite executive/technical dashboard (snapshot-driven)
dashboard/app.py           Legacy Streamlit dashboard (same core)
tests/                     pytest suite for the core and the snapshot
```

The Python core is the single source of truth. The frontend never recomputes risk:
it renders `frontend/public/snapshot.json`, generated deterministically from the core
(fixed Monte Carlo seed, fixed timestamp — regenerating produces a byte-identical file).

### Polyglot architecture (v0.4)

```text
Python batch pipeline        Java serving layer            React
---------------------        ------------------            -----
rules / Mosca / FAIR   --->  Spring Boot REST API    --->  executive /
Polars+Arrow+DuckDB          read-only artefacts           technical /
SciPy fit + sklearn          validation, security          data / ML views
anomaly detection            headers, rate limit,
snapshot.json +              CORS allowlist,
benchmark.json               Actuator, OpenAPI
```

Each layer does what it is best at: Python owns data science and columnar
data engineering; Java/Spring Boot owns the enterprise serving tier large
organisations standardise on; React owns presentation. Data security is
layered the same way: masking + integrity manifest before persistence
(Python), allowlist validation + headers + rate limiting + no secrets in
code (Java), simulated-data labelling everywhere (React).

Run the full stack:

```bash
docker compose up --build   # API :8080, web :5173
# or locally:  cd backend && mvn spring-boot:run
# API docs:    http://localhost:8080/swagger-ui.html
# Endpoints:   /api/info /api/profiles/{slug}[/findings|/cbom]  (slug: finance|healthcare|logistics)
#              /api/benchmark /api/ml-stats /actuator/health
```

The dashboard consumes the Java API (`/api/profiles/{slug}`) when it is
reachable (local/Docker stack, badge shows `source: Java API`) and falls
back to the static snapshot otherwise, so the built frontend also works
standalone with no backend (`source: snapshot`).

SBOM scope: `sbom.cdx.json` covers the direct, pinned Python dependencies
in `requirements.txt` only — not transitive dependencies, not the
Java/Maven or npm trees, and not the legacy Streamlit stack
(`requirements-legacy.txt`).

ML/stats note: the SciPy lognormal fit describes the simulated FAIR output
(descriptive KS included, with an explicit verdict per profile — the fit
is rejected at 5% for two of three profiles, so empirical quantiles are
the headline and the parametric tail is indicative only), and
the scikit-learn IsolationForest ranks unusual simulated assets as a review
queue. Neither is trained on, or claims anything about, real incidents.
pandas is supported through an Arrow bridge (`qtdb/ml/interop.py`) for
ecosystem compatibility; Polars remains the scale path.

## Run it

### Python core + tests

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q              # 57 tests
```

> **Windows PowerShell 5.1 note:** `&&` is not a valid statement separator
> there — run one command per line (or use `;` between commands). The Java
> suite is separate: `cd backend`, then `mvn test` (6 JUnit/MockMvc tests).

### Regenerate the frontend snapshot

```bash
python scripts/generate_snapshot.py
# writes frontend/public/snapshot.json (deterministic)
```

### Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev        # development server
npm run build      # production build into frontend/dist/
```

The build uses a relative base path, so `frontend/dist/` can be served from
any static path as-is.

### Data-engineering benchmark (scale, measured)

```bash
python scripts/benchmark_data.py --rows 1000000
# generate -> validate (Pandera) -> mask (SHA-256) -> partitioned Parquet
# (zstd) -> manifest write -> DuckDB SQL analytics -> manifest verification,
# every stage timed (total = sum of timed stages).
# Writes benchmark.json + data/lake/ (git-ignored, regenerable).
python scripts/generate_snapshot.py   # embeds benchmark.json in the snapshot
```

Why this stack: **Polars + Arrow** for vectorised, zero-copy columnar work in
Python; **Parquet** (Hive-partitioned by profile/severity, zstd) as the
open, compressed, predicate-pushdown lake format; **DuckDB** for analytical
SQL directly over the lake with partition pruning — no server, no loading the
estate into Python; **Pandera** as an executable schema contract; **Pydantic**
for strict, allowlisted configuration. Identifiers are masked with SHA-256
pseudonyms *before* persistence, and every persisted file is chained into a
tamper-evident SHA-256 manifest. See
[`docs/threat-model.md`](docs/threat-model.md).

Measured on the development machine (simulated data, single-node — rerun the
benchmark for your hardware's numbers): 1,000,000 events end-to-end in
**8.91 s (112,195 rows/s)**, 23,501,758 bytes of Parquet (23.5 B/row,
9 partitions; severity partitions follow the rule mix — no low-severity
rule exists in the core engine). Full stage timings and DuckDB aggregates are in
[`benchmark.json`](benchmark.json) and rendered in the dashboard's
*Data engineering* view.

### Legacy Streamlit dashboard

```bash
pip install -r requirements-legacy.txt   # legacy only, outside SBOM scope
streamlit run dashboard/app.py
```

## What the simulated profiles show

| Profile | Databases | Findings | At risk (Mosca, base Z=15y) | ALE P50 today → remediated |
|---|---|---|---|---|
| Financial Institution | 4 | 8 (1 critical) | 1 of 4 | €9.8M → €1.6M |
| Hospital & Healthcare Group | 4 | 10 (1 critical) | 3 of 4 | €7.5M → €1.0M |
| Multinational & Logistics | 5 | 8 (1 critical) | 1 of 5 | €13.5M → €2.3M |

These numbers are outputs of the declared assumptions, not benchmarks. Change
`datasets/assumptions.yaml`, regenerate the snapshot, and every figure updates.

## Design decisions

- **No financial constants in code.** Threat frequency, loss distributions,
  vulnerability weights, Mosca horizons and regulatory caps are declared in YAML
  with sources and caveats, so a reviewer can audit or challenge every input.
- **Common random numbers.** The Monte Carlo seed is fixed per database, so the
  before/after remediation comparison measures the control change, not simulation noise.
- **Evidence, not assertions.** Every finding records the observed value, rule version,
  timestamp and a SHA-256 hash of that evidence.
- **Deterministic artefacts.** Mock data, snapshot and CBOM serial numbers are stable
  across runs, which makes diffs reviewable and tests meaningful.
- **Thin frontend.** React + hand-built SVG charts, no chart library; all computation
  stays in the tested Python core.

## Roadmap

- **Phase 1 (v0.2):** simulated profiles, rules engine, Mosca analysis,
  FAIR/Monte Carlo, CBOM export, React dashboard, tests and CI.
- **Phase 1.5 (this release, v0.3):** columnar data layer at scale —
  deterministic synthetic generation, Pandera contracts, privacy masking,
  partitioned Parquet + DuckDB analytics, SHA-256 integrity manifest,
  measured benchmark in the dashboard.
- **Phase 1.6 (this release, v0.4):** polyglot serving — Java 21/Spring Boot
  read-only API over Python artefacts, Docker Compose, SciPy distribution
  fitting, scikit-learn anomaly detection, pandas interop.
- **Phase 2:** read-only production connectors (PostgreSQL, Oracle, SQL Server,
  MongoDB, Snowflake, Redis) feeding the same inventory model; scheduled snapshots.
- **Phase 3:** predictive layer — attack-graph analysis over finding history;
  migration planning toward ML-KEM / ML-DSA hybrid deployments.

Connectors and predictive AI are roadmap only: nothing in this release connects to a
real database or claims to.

## Licence

MIT — see [LICENSE](LICENSE).
