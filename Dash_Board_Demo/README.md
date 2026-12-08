# CFO Dashboard - Insurance Analytics & Scenario Simulation Platform

An agentic AI-powered CFO analytics and simulation platform for a USA & Europe-based insurance company (**Health**, **Motor & Fleet**, and **Travel** lines). Built on a PostgreSQL star-schema data warehouse, **Cube.js open-source semantic layer** (4 cubes: `Budget`, `Forecast`, `Variance`, `BalanceSheet`), APScheduler daily ETL jobs, a deterministic what-if simulation engine, strict zero-assumption fact grounding with confidence scoring, a switchable LLM layer (supporting local **Llama 3.2** via Ollama, OpenAI-compatible servers, Anthropic Claude, or deterministic-only mode), and a React + Vite + Recharts dashboard.

## Production deployment

Use the [production readiness assessment and deployment guide](docs/PRODUCTION_READINESS.md) for the standalone deployment against a reconciled warehouse. The default Compose stack is for local development with synthetic data.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React Dashboard + Scenario Simulator\n(Vite :3000)"] -->|"/api/*"| API["FastAPI Agent API\n(:8000)"]
    API -->|"Simulation, Grounding,\nConfidence & Drill-Down"| API
    API <-->|"Metadata Cache &\nRubric RAG"| REDIS["Redis Stack\n(RedisJSON + Search :6379)"]
    API <-->|"JSON Queries\n/cubejs-api/v1/load"| CUBE["Cube.js Semantic Layer\n(38 Schema Files :4000)"]
    API <-->|"Switchable LLM\n(Ollama Llama 3.2 / OpenAI / Claude)"| LLM["LLM Inference\n(Local or Cloud)"]
    CUBE -->|"SQL Queries"| PG[("PostgreSQL DW\nStar Schema :5432")]
    SCHED["APScheduler Daily ETL\n(7 Jobs UTC)"] -->|"Load Daily Facts & Snapshots"| PG
    SCHED -->|"Refresh & Warmup"| CUBE
    SCHED -->|"Daily Insights Cache"| API
```

For full architecture details, Cube enhancements vs. original specifications, dataflow diagrams, exact grid calculation formulas, grounding & confidence math, and complete API contracts, see **[ARCHITECTURE.md](ARCHITECTURE.md)**.
For a complete screen-by-screen training guide with live screenshots, see **[USER_MANUAL.md](USER_MANUAL.md)**.

---

## Services & Ports

| Service | Container | Port | Description |
| :--- | :--- | :--- | :--- |
| **Frontend** | `cfo_frontend` | `3000` | React + TypeScript + Vite + Recharts CFO Dashboard & Quantum Scenario Simulator |
| **Agent API** | `cfo_agent` | `8000` | FastAPI exposing Cube queries, simulation engine, grounded AI insights, drill-down & LLM switcher |
| **Cube.js** | `cfo_cubejs` | `4000` | Open-source semantic layer (`Budget`, `Forecast`, `Variance`, `BalanceSheet`, `Views`, `EtlBatchLog` + 32 dimension cubes) |
| **PostgreSQL** | `cfo_postgres` | `5432` | Star-schema data warehouse (daily grain facts + point-in-time balance sheet snapshots) |
| **Redis Stack** | `cfo_redis_stack` | `6379` | RedisJSON + RediSearch for compact Cube metadata cache & Rubric RAG question suggestions |
| **Scheduler** | `cfo_scheduler` | — | APScheduler orchestrating 7 daily ETL, refresh, and AI analysis jobs |

---

## Quick Start (Docker Compose)

### 1. Configure Environment
```powershell
cd c:\Users\205117\Desktop\CFO_DashBoard
Copy-Item .env.example .env
```
Edit `.env` to choose your LLM provider:
- **Local Llama 3.2 (Ollama on host):** set `LLM_PROVIDER=ollama`, `LLM_MODEL=llama3.2`, `LLM_BASE_URL=http://host.docker.internal:11434`
- **Anthropic Claude:** set `LLM_PROVIDER=anthropic` (or `auto`) and `ANTHROPIC_API_KEY=...`
- **OpenAI-Compatible (vLLM / LM Studio / llama.cpp):** set `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL=...`, `LLM_MODEL=...`
- **Deterministic Only (No LLM):** set `LLM_PROVIDER=none`

### 2. Start All Services
```powershell
# Use `down -v` only when resetting an older postgres_data volume to initialize new schemas
docker compose up -d --build
```
On first boot with an empty database, `cfo_scheduler` automatically runs `scheduler/jobs/data_generation.py` to populate conformed dimensions and generate daily data across 3 fiscal years (`FY2024`–`FY2026`) for `fact_budget`, `fact_forecast`, `fact_variance`, and `fact_balance_sheet`.

### 3. Monitor Startup & Trigger Cache Warmup / AI Brief
```powershell
docker compose ps
docker compose logs -f scheduler

# Once initial data generation completes:
docker compose exec scheduler python scheduler/main.py run-job cube_refresh
docker compose exec scheduler python scheduler/main.py run-job ai_analysis
```

### 4. Access the Platform
- **CFO Dashboard & Simulator UI:** http://localhost:3000
- **Agent API Interactive Swagger Docs:** http://localhost:8000/docs
- **Cube.js REST API:** http://localhost:4000

### Ask the CFO AI Analyst with local Ollama

With Ollama running on the host and `llama3.2` installed, configure the following values in the local `.env`. Docker Desktop reaches the host through `host.docker.internal`. When running the Python API directly on the host, use `http://localhost:11434`.

```dotenv
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2
LLM_BASE_URL=http://host.docker.internal:11434
LLM_TIMEOUT_SECONDS=45
```

Apply changes with `docker compose up -d --no-deps agent-api`. The analyst panel displays whether Ollama is reachable and whether the configured model is installed. The in-panel provider switch applies to the current API process.

Ask one question that names the metric, breakdown, and period where applicable. Examples include “What is net income by business line for FY2026?”, “Show actual vs. budget premium by country for FY2026,” and “What are the top 10 customers by budget variance?” Recognized forms use a direct Cube template. Other in-scope questions use one Ollama call to build a candidate query. The dashboard checks Cube members and explicit fiscal years and formats the returned figures directly. An ambiguous or unvalidated request prompts for clarification. A valid query can return no matching data.

#### Run the Ask AI regression suite

With the local demo seeded and Ollama ready, run `python scripts/ask_ai_regression.py` from the repository root. Use `--case claims_by_segment` to run one case. The suite needs the local development API because it runs independently authored reference queries on the same warehouse. It compares decimal values for each returned group and checks the metrics, grouping, filters, fiscal periods, and applicable ordering and limits. It also checks that ambiguous or off-topic prompts receive a useful response without a Cube query. Any failing case produces a nonzero exit code.

The [case catalog](tests/fixtures/ask_ai_regression.json) identifies prompts from existing project feedback, prior live checks, and added paraphrases or controls. It covers the current demo warehouse and does not establish production ledger accuracy. Add anonymized questions and reviewed reference queries as users submit them. A supported question should match its reference, and an ambiguous question should prompt for the missing decision.

#### Benchmark the five-pillar agent in stages

The [five-pillar fixture](tests/fixtures/five_pillar_questions.jsonl) pairs plain-English questions with independently defined Cube reference queries. The generator reads live Cube measures and dimensions, discovers declared joins from the Cube schemas, derives common grain for multi-fact queries, samples actual filter values, and admits cases after the Cube SQL compiler accepts them. It covers totals, breakdowns, filters including Boolean logic, rankings, time series, deep joins, multi-fact queries, and semantic views.

From the repository root, with the local stack running and the project's Python environment active:

~~~powershell
# Start with the same 50 tuning questions on every run.
python scripts/five_pillar_benchmark.py run

# Export eligible failures from the pilot as supervised question/query pairs.
python scripts/five_pillar_benchmark.py export-tuning --report logs/five_pillar_benchmark_tuning_50.json --output logs/five_pillar_tuning_50.jsonl

# After the pilot passes, expand to 100 tuning questions, including the original 50.
python scripts/five_pillar_benchmark.py run --sample 100

# Rebuild when the Cube schema changes. Validate both SQL compilation and reference loads.
python scripts/five_pillar_benchmark.py build --verify-data

# Run the full 1,000-question benchmark after the tuning stages.
python scripts/five_pillar_benchmark.py run --full
~~~

The benchmark sends the question through the dashboard's Ask AI route. It runs the reference separately through the Cube API on port 4000 using the local Cube secret from the environment or repository `.env`. You can override the dashboard URL with `--api` or the Cube connection with `--cube-host` and `--cube-port` before the subcommand. Build and score against a stable dataset to prevent concurrent warehouse refreshes from changing an answer between the two reads.

A case passes when its measures, grouping, filters and period, ordering and limits, execution trace, and every output row match the reference. The comparison preserves nulls and duplicate rows and compares numeric measures as exact decimals. A reference failure or request timeout counts as a failed case and has its own category. The scorecard separates accuracy from the latency target and reports P50/P95/P99 and coverage by case family. The pilot stage gate requires 50 of 50. The full release gate requires 1,000 of 1,000 on the tested warehouse snapshot.

The pilot report is `logs/five_pillar_benchmark_tuning_50.json`. Resume an interrupted run with the same checkpoint. After changing the engine or model, re-measure the same 50 with a fresh `--checkpoint` and `--report` so previous scores are preserved. Expand to 100, 250, and 500 tuning questions with `--sample` after each stage passes. Each larger tuning stage includes the earlier questions. Use `run --split holdout --full` to score all holdout questions separately. The runner exits 1 when a selected case fails.

“Show 13 revenue components and prior year YoY by company” uses one fiscal year and groups by company name and code. Append `for FY2025` to override the current fiscal year. The reported growth is actual revenue minus the Cube prior-year baseline, divided by that baseline. The portfolio rate is calculated from summed amounts. The local demo generates its prior-year baseline.

“Top 2 premium paying customer by region” ranks actual premium independently in each region. The `Variance` fact connects to `Country` for policy geography, `Customer` for account name and code, and `Time` for an optional fiscal year. Customer code breaks ties. The API discovers the regions in scope, compiles each ranking query with Cube, and returns the requested count per region. **View Cube.js Query** shows the executed queries. The same rank count and measure checks apply to model-generated rankings. A general result preview still has a default limit when the question does not specify a count.

---

## Daily Scheduled Data Pipeline

`scheduler/main.py` orchestrates 7 daily UTC jobs (plus a 15-minute service health check):

| Order | Job ID | Schedule (UTC) | Purpose |
| :--- | :--- | :--- | :--- |
| 1 | `dim_updates` | `02:00` | Updates conformed dimensions (`dim_country`, `dim_business_line`, `dim_product`, `dim_date`, `dim_customer`, `dim_policy`, etc.) |
| 2 | `budget_load` | `03:00` | Generates daily (business-day grain) Budget underwriting & full P&L rows into `fact_budget` |
| 3 | `forecast_load` | `04:00` | Generates daily Forecast P&L rows linked to `fact_budget` into `fact_forecast` |
| 4 | `variance_load` | `05:00` | Computes Actuals, Budget/Forecast deltas, 5-part Variance Bridge, and P&L into `fact_variance` |
| 5 | `balance_sheet_load` | `05:15` | Computes daily point-in-time Balance Sheet & Solvency snapshots (`Assets = Liabilities + Equity`) into `fact_balance_sheet` |
| 6 | `cube_refresh` | `05:30` | Verifies all 4 target cubes in Cube.js `/meta` and warms key queries |
| 7 | `ai_analysis` | `06:00` | Runs variance driver analysis and caches grounded executive insights (`ai_insights_latest.json`) |

Manual job execution:
```powershell
docker compose exec scheduler python scheduler/main.py run-job <job_name>
```

---

## Data Model & Cube.js Semantic Layer

### Cubes (`docker/cubejs/schema/`)
- **`Budget.js`** (`fact_budget`): Budgeted Gross/Ceded/Net Premium, Gross/Ceded/Net Claims, Expenses, Underwriting Profit, Investment Income, Tax, Net Income, and Budget Ratios.
- **`Forecast.js`** (`fact_forecast`): Forecasted counterparts for all underwriting and full P&L measures and ratios.
- **`Variance.js`** (`fact_variance`): Main analysis cube uniting Actual vs. Budget vs. Forecast across all P&L lines, Budget & Forecast dollar/`%` variances, 5-component Premium Variance Bridge (`priceVariance`, `volumeVariance`, `mixVariance`, `fxVariance`, `otherVariance`), gross/net insurance ratios, and forecast accuracy.
- **`BalanceSheet.js`** (`fact_balance_sheet`): Point-in-time Assets (`cashAndEquivalents`, `investmentPortfolio`, `premiumsReceivable`, `reinsuranceRecoverables`, `deferredAcquisitionCosts`, `totalAssets`), Liabilities (`claimsReserves`, `unearnedPremiumReserves`, `reinsurancePayables`, `otherLiabilities`, `totalLiabilities`), `shareholdersEquity`, `requiredSolvencyCapital`, `solvencyRatio`, Budget/Forecast baselines, and snapshot flags (`isMonthEnd`, `isQuarterEnd`, `isHalfYearEnd`, `isYearEnd`, `isLatestSnapshot`).
- **32 Dimension Cubes, `Views.js` & `EtlBatchLog.js` (38 `.js` schema files total):** Includes `BusinessLine.js`, `Country.js`, `Customer.js`, `Policy.js`, `Product.js`, `Channel.js`, `Reinsurance.js`, `Currency.js`, `Time.js` (supporting **Day-by-Day**, **Monthly**, **Quarterly**, **Half-Yearly**, and **Yearly** hierarchies), plus enterprise/governance dimensions (`AccountManager.js`, `ActiveClose.js`, `Adjustment.js`, `AllocationDate.js`, `BudgetReference.js`, `BudgetVersion.js`, `BusinessType.js`, `BusinessUnit.js`, `ClosePeriod.js`, `Company.js`, `Entity.js`, `ForecastReference.js`, `ForecastVersion.js`, `Frequency.js`, `LossReason.js`, `MarketSpecialty.js`, `Office.js`, `ProductSpecialty.js`, `RevenueType.js`, `Segment.js`, `Settled.js`, `Specialty.js`, `VarianceReference.js`).

---

## Agent API Endpoints (`http://localhost:8000`)

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/livez` / `/readyz` | `GET` | Liveness and Cube.js readiness probes |
| `/health` | `GET` | Service health, Cube.js connectivity, active `ai_provider` & `ai_model` |
| `/cubes` | `GET` | List all Cube.js cubes |
| `/cubes/schema/compact` | `GET` | Compact SQL-stripped Cube/View schema (with optional top-K prompt filtering) |
| `/cubes/{cube_name}/metadata` | `GET` | Retrieve cube measures and dimensions |
| `/metadata/sync` | `POST` | Synchronize Cube.js metadata into Redis Stack cache |
| `/query` | `POST` | Execute arbitrary Cube.js JSON query |
| `/query/template` | `POST` | Execute named query template (`executive_summary`, `trend_analysis`, etc.) |
| `/query/templates` | `GET` | List available templates |
| `/query/natural-language` | `POST` | Translate NL question to Cube.js query and return grounded, verified answer |
| `/agent/query` / `/agent/query/locked` | `POST` | Five-pillar Cube agent query endpoints (dev-gated `/locked` variant) |
| `/agent/contracts` | `GET` | Return LLM role, guardrails, and input/output schema contracts |
| `/rag/questions/suggest` / `/rag/search-words` | `GET` | Retrieve Rubric RAG question suggestions and indexed search-word combinations |
| `/simulate` | `POST` | Run deterministic Claims, P&L & Balance Sheet scenario simulation + CFO Action Playbook |
| `/analysis/enterprise/overview` | `GET` | Enterprise Explorer: 13 revenue components, Prior-Year YoY, Budget build-up bridge & governance |
| `/analysis/timeseries` | `GET` | Granular P&L, Claims & Balance Sheet series (`daily`, `monthly`, `quarterly`, `half_yearly`, `yearly`) |
| `/analysis/balance-sheet` | `GET` | Balance Sheet snapshot, trajectory & accounting identity verification |
| `/analysis/drilldown` | `GET`/`POST` | Universal policy-level Cube.js drill-down with reconciled totals & query provenance |
| `/analysis/insights` | `GET` | Grounded Executive Brief across P&L, Claims, Balance Sheet & variance alerts |
| `/analysis/variance-drivers` | `POST` | Multi-dimension variance driver ranking |
| `/analysis/variance-drivers/top` | `GET` | Top positive and negative drivers for a dimension |
| `/analysis/business-line` | `GET`/`POST` | Business line summary |
| `/analysis/geography` | `GET`/`POST` | Country × Business Line summary |
| `/analysis/refresh-cubes` | `POST` | Renew Cube.js query cache |
| `/llm/config` | `GET`/`POST` | Inspect or hot-switch LLM provider (`ollama`, `openai_compatible`, `anthropic`, `none`) |

---

## Dashboard Screens

1. **Overview** — Executive KPIs, Business Line comparison, Variance Bridge, Top Drivers, Confidence badge, and Cube Drill-Down.
2. **Enterprise Explorer** — 13 revenue components, Prior-Year YoY, Budget build-up bridge, organizational slicers (`Company`, `Business Unit`, `Legal Entity`, `Account Manager`, `Office`, `Segment`, `Specialty`, etc.), and Governance views (`Close`, `Budget`, `Forecast`, `ETL`).
3. **Scenario Simulator** — Futuristic glassmorphic cockpit with 6 presets, 5 time granularities, 12 parameter sliders, Claims/P&L/Balance Sheet impact, and **Immediate / Short-Term / Long-Term CFO Strategic Action Playbook**.
3. **P&L & Balance Sheet** — Full 11-line Insurance P&L statement, Balance Sheet & Solvency snapshot (`A = L + E` verified), and multi-granularity reserves trajectory.
4. **Variance Analysis** — Business Line & Country variance charts and multi-dimension driver detail table.
5. **Trends** — Portfolio and line-level trajectories switchable across `Day-by-Day`, `Monthly`, `Quarterly`, `Half-Yearly`, and `Yearly`.
6. **Geography** — Country × Business Line variance chart and Forecast Accuracy detail table.
7. **Customers** — Top customers ranked by absolute budget variance and contribution `%`.
8. **Policies** — Policy drill-through search by policy number, business line, and status, plus full P&L drill-down modal.
9. **AI Insights** — Grounded Executive Brief, live **Switch LLM Provider** panel (Llama 3.2 / OpenAI-compatible / Claude / Deterministic), and Natural Language Analyst with query inspection.

---

## Environment Variables

| Variable | Description | Default |
| :--- | :--- | :--- |
| `POSTGRES_HOST` / `PORT` / `DB` / `USER` / `PASSWORD` | PostgreSQL connection settings | `postgres` / `5432` / `cfo_dashboard` |
| `CUBEJS_HOST` / `PORT` / `API_SECRET` | Cube.js REST API connection | `cubejs` / `4000` |
| `LLM_PROVIDER` | Active LLM backend (`auto`, `ollama`, `openai_compatible`, `anthropic`, `none`) | `auto` |
| `LLM_MODEL` | Model name (e.g., `llama3.2`, `claude-3-5-sonnet-20241022`) | Provider default |
| `LLM_BASE_URL` | Endpoint URL (e.g., `http://host.docker.internal:11434` for Ollama) | Provider default |
| `LLM_API_KEY` | Optional API key for cloud or secured OpenAI-compatible servers | `""` |
| `LLM_TEMPERATURE` | Sampling temperature (keep `0.0` for factual grounding) | `0.0` |
| `LLM_TIMEOUT_SECONDS` | HTTP timeout for LLM calls | `45` |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_BASE_URL` | Anthropic Claude credentials (used when provider is `anthropic` or `auto`) | `""` |
| `DATABASE_URL` | SQLAlchemy jobstore URL for APScheduler | `postgresql://...` |
| `VITE_API_URL` / `VITE_CUBEJS_URL` | Frontend API URLs | `http://localhost:8000` / `:4000` |

---

## Testing & Verification

```powershell
# Run backend unit & integration tests (101 tests in tests/; integration tests require running local stack)
.\.venv\Scripts\python.exe -m pytest tests -v

# Verify Cube.js JavaScript schema syntax
node --check docker/cubejs/schema/Time.js
node --check docker/cubejs/schema/Budget.js
node --check docker/cubejs/schema/Forecast.js
node --check docker/cubejs/schema/Variance.js
node --check docker/cubejs/schema/BalanceSheet.js

# Verify frontend TypeScript & production build
cd frontend
npm run build
```
