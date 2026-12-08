# CFO Dashboard — End-to-End Training & User Manual

Welcome to the **Insurance CFO Dashboard** user and training manual. This guide walks Finance, FP&A, Actuarial, and Executive Leadership teams through every screen, metric formula, confidence score, simulation lever, AI grounding safeguard, local LLM setup (**Llama 3.2**), and Cube.js drill-down workflow.

---

## Table of Contents
1. [Platform Overview & Daily Data Refresh](#1-platform-overview--daily-data-refresh)
2. [Understanding Grounded Values & Confidence Scores](#2-understanding-grounded-values--confidence-scores)
3. [Screen-by-Screen Guide](#3-screen-by-screen-guide)
   - [3.1 Executive Overview](#31-executive-overview)
   - [3.2 CFO Quantum Scenario Simulator & Action Playbook](#32-cfo-quantum-scenario-simulator--action-playbook)
   - [3.3 Profit & Loss (P&L) & Balance Sheet](#33-profit--loss-pl--balance-sheet)
   - [3.4 Variance Analysis](#34-variance-analysis)
   - [3.5 Trend Analysis (Day-by-Day to Yearly)](#35-trend-analysis-day-by-day-to-yearly)
   - [3.6 Geographic Analysis](#36-geographic-analysis)
   - [3.7 Customer Analysis](#37-customer-analysis)
   - [3.8 Policy Analysis & Drill-Through](#38-policy-analysis--drill-through)
   - [3.9 AI Financial Insights & Switchable LLM Engine](#39-ai-financial-insights--switchable-llm-engine)
   - [3.10 Universal Cube.js Drill-Down Modal](#310-universal-cubejs-drill-down-modal)
   - [3.11 Enterprise Explorer](#311-enterprise-explorer)
4. [Configuring Locally Deployed LLMs (Llama 3.2)](#4-configuring-locally-deployed-llms-llama-32)
5. [Hands-On Training Exercises](#5-hands-on-training-exercises)

---

## 1. Platform Overview & Daily Data Refresh

The CFO Dashboard analyzes an insurance portfolio spanning **Health**, **Motor & Fleet**, and **Travel** across **North America (USA)** and **Europe (UK, Germany, France, Italy, Spain, Netherlands, Switzerland)**.

Every day, automated scheduled jobs (APScheduler in UTC) refresh the PostgreSQL Data Warehouse and Cube.js semantic layer:

```
02:00 UTC  dim_updates         -> Refresh countries, products, customers, policies, calendar/fiscal dates
03:00 UTC  budget_load         -> Load daily business-day Budget P&L into Budget Cube
04:00 UTC  forecast_load       -> Load daily Forecast P&L linked to Budget into Forecast Cube
05:00 UTC  variance_load       -> Compute Actuals, Budget/Forecast deltas, 5-part bridge into Variance Cube
05:15 UTC  balance_sheet_load  -> Build daily Assets = Liabilities + Equity positions into BalanceSheet Cube
05:30 UTC  cube_refresh        -> Validate cube metadata & warm Cube.js query cache
06:00 UTC  ai_analysis         -> Generate grounded Executive Brief & variance alerts
```

Every metric displayed on every screen comes directly from one of the 4 Cube.js cubes (`Budget`, `Forecast`, `Variance`, `BalanceSheet`)—never from hardcoded frontend mock data.

---

## 2. Understanding Grounded Values & Confidence Scores

### 2.1 Zero-Assumption Grounding ("Never Assume a Value")
- **Full-Dataset Aggregation:** Backend summaries (`GroundedFactPack` in `agent/skills/grounding.py`) compute totals across **100% of rows returned by Cube.js** before generating any commentary.
- **Explicit Unavailability:** If a metric or slice is missing or returns zero rows for a filter, the platform explicitly displays `Unavailable` rather than estimating or filling a placeholder number.
- **Numeric Verification Gate:** When an LLM (Claude, Llama 3.2, or OpenAI-compatible) generates narrative prose, every dollar amount and percentage in the response is verified against the Cube.js Fact Pack. Any response containing an unverified number is automatically rejected and replaced by a deterministic cube-grounded summary.

### 2.2 How Confidence Scores Are Calculated
Every major view displays a color-coded **Confidence Badge**:
- **High ($\ge 80\%$)** — Green badge: complete cube measures, sufficient period/row coverage, live Cube.js response.
- **Medium ($55\%\text{–}79\%$)** — Amber badge: partial measures, cached snapshot, or high simulation stress distance.
- **Low ($< 55\%$)** — Red badge: missing Balance Sheet/P&L data, zero rows, or extreme out-of-sample stress.

**Formulas:**
1. **Data Grounding Confidence:**
   $$\text{Confidence}_{\text{data}} = 0.50 \times \text{Completeness} + 0.30 \times \text{SampleCoverage} + 0.20 \times \text{Freshness}$$
   - `Completeness`: fraction of expected cube measures present and non-null.
   - `SampleCoverage`: scales from `0.60` to `1.00` as returned cube rows reach `10+`.
   - `Freshness`: `1.00` for live Cube.js queries; `0.78` for daily cached files.
2. **Simulation Confidence:**
   $$\text{Confidence}_{\text{sim}} = 0.40 \times \text{Confidence}_{\text{data}} + 0.30 \times \text{ModelCertainty} + 0.20 \times \text{BalanceSheetFactor} + 0.10 \times \text{HorizonCoverage}$$
   - `ModelCertainty` decreases smoothly as total parameter shock magnitude (`stress_index`) increases.
   - `BalanceSheetFactor` is `1.00` when live `BalanceSheet` cube snapshots are present, or `0.55` if unavailable.

---

## 3. Screen-by-Screen Guide

### 3.1 Executive Overview

![Executive Overview Screen](docs/images/01-overview.png)

**Purpose:** High-level CFO command view comparing cumulative Budget, Forecast, and Actual performance across all Business Lines.

**KPI Strip Calculations (Top Row):**
- **Total Budget:** $\sum \text{Variance.budgetPremium}$ across all Business Lines.
- **Total Forecast:** $\sum \text{Variance.forecastPremium}$ across all Business Lines.
- **Actual Premium:** $\sum \text{Variance.actualPremium}$ across all Business Lines.
- **Budget Variance:** $\sum \text{Variance.budgetVarPremium}$ (`Actual - Budget`), with `%` badge $= \frac{\text{Budget Variance}}{|\text{Total Budget}|} \times 100$.
- **Forecast Variance:** $\sum \text{Variance.forecastVarPremium}$ (`Actual - Forecast`), with `%` badge $= \frac{\text{Forecast Variance}}{|\text{Total Forecast}|} \times 100$.
- **% Real vs Budget:** $\frac{\text{Actual Premium}}{\text{Total Budget}} \times 100$.

**Charts & Actions:**
1. **Budget vs Forecast vs Actual by Business Line:** Grouped bar chart comparing cumulative FY totals across `Health`, `Motor & Fleet`, and `Travel`.
2. **Variance Bridge Components by Business Line:** Stacked bar chart decomposing `Budget Variance` into **Price**, **Volume**, **Mix**, **FX**, and **Other** (enforced in PostgreSQL to sum exactly to `budget_var_premium`).
3. **Top Variance Drivers Across Dimensions** *(below the fold)*: Horizontal bar chart ranking the 10 largest absolute budget variance contributors across Business Line, Country, Customer, Product, Channel, and Reinsurance.
4. **Header Actions:** Click **Drill Down Cube Policies** to inspect exact policy records, or **Open Scenario Simulator** to jump to what-if modeling.

---

### 3.2 CFO Quantum Scenario Simulator & Action Playbook

![Scenario Simulator Controls & KPIs](docs/images/02-simulation-top.png)

![Scenario Simulator Action Playbook & Trajectory](docs/images/02b-simulation-playbook.png)

**Purpose:** Interactive stress-testing cockpit allowing Finance/CFO teams to adjust underwriting, claims, macro, reinsurance, and capital parameters and immediately inspect the impact on **Insurance Claims**, **Full P&L**, **Balance Sheet**, **Solvency Coverage**, and **Recommended Strategic Actions**.

**Top Controls & Presets:**
- **Presets:** One-click scenarios (`Base Case (0 Shock)`, `Catastrophe Claims Shock`, `Hard Market (+10% Rate)`, `Inflation & FX Stress`, `Reinsurance Shield`, `Capital & Solvency Boost`).
- **Time Granularity Switcher:** `Day-by-Day`, `Monthly`, `Quarterly`, `Half-Yearly`, `Yearly` — dynamically re-queries Cube.js at that exact grain.
- **Scope Filters:** Filter by **Business Line** (`All`, `Health`, `Motor & Fleet`, `Travel`) and **Geography** (`All Countries` or a specific USA/European country).
- **Provenance & Drill-Down:** Click **Drill Down Cube Baseline** to view underlying policy rows, or **Cube Provenance** to inspect the exact Cube.js JSON queries (`Variance` + `BalanceSheet`).

**12 Interactive Parameter Sliders (4 Panels):**
1. **Revenue & Retention:** `Premium Rate Shift (%)`, `Policy Volume Growth (%)`, `Portfolio Retention Shift (%)`.
2. **Claims & Operations:** `Claims Frequency Shock (%)`, `Claims Severity Inflation (%)`, `Expense Ratio Delta (bps)`.
3. **Reinsurance & Macro:** `Reinsurance Cession Delta (%)`, `EUR / GBP FX Shock (%)`, `Investment Yield Shift (bps)`.
4. **Reserves, Tax & Capital:** `IBNR Reserve Strengthening (%)`, `Effective Corporate Tax Rate (%)`, `Capital Action (+Inject / -Div $M)`.

**Output Sections:**
- **Grounded AI Scenario Summary:** Auto-generated summary citing exact Baseline vs. Simulated figures, Loss/Combined Ratio shifts, Equity, Solvency Ratio, and `Assets = Liabilities + Equity` verification status.
- **CFO / Finance Strategic Action Playbook:** 3-column decision matrix dynamically triggered from simulated outcomes:
  - **Immediate Actions (0–30 Days):** e.g., claims triage, reinsurance recovery verification, dividend suspension / ORSA capital watch if Solvency drops below `150%`.
  - **Short-Term Actions (1–6 Months):** e.g., targeted renewal rate increases, quota-share relief / Tier-2 capital, actuarial IBNR reserve review, or excess capital deployment.
  - **Long-Term Actions (6–24 Months):** e.g., treaty restructuring, asset-liability duration matching, channel/expense optimization.
- **6 KPI Impact Cards:** `Gross Premium`, `Insurance Claims`, `Net Income (P&L)`, `Combined Ratio`, `Shareholders' Equity`, `Solvency Ratio` (showing Simulated, Base, and Dollar/Point Delta).
- **3 Analytical Sub-Tabs:**
  - `Claims & Time Trajectory`: Baseline vs. Simulated trajectory chart at the selected granularity + **Business Line Claims & Profitability Impact** grid with per-line **Drill Down** buttons.
  - `Full Profit & Loss (P&L)`: Side-by-side Baseline vs. Simulated bar chart and 12-line P&L statement (`Impact ($)` and `Impact (%)`).
  - `Balance Sheet & Solvency`: Asset/Liability/Equity comparison chart and complete Balance Sheet table with **`Balanced: A = L + E`** badge.

---

### 3.3 Profit & Loss (P&L) & Balance Sheet

![P&L and Balance Sheet Screen](docs/images/03-financials.png)

**Purpose:** Executive accounting view uniting full P&L performance with point-in-time Balance Sheet & Solvency positions across selectable time granularities.

**How Each Grid Is Calculated:**
- **Balance Sheet & Reserves Trajectory Chart:** Queries `BalanceSheet` cube filtered by period-end flags (`isMonthEnd`, `isQuarterEnd`, `isHalfYearEnd`, `isYearEnd`, or all business days for `Day-by-Day`) so point-in-time stocks are **never double-counted** across days.
- **Insurance Profit & Loss Statement Table:** Aggregates `Variance` cube measures across Business Lines:
  - `Net Earned Premium` $=$ `Gross Earned Premium` $-$ `Ceded Reinsurance Premium`
  - `Net Incurred Claims` $=$ `Gross Incurred Claims` $-$ `Reinsurance Claims Recoveries`
  - `Underwriting Profit (Gross)` $=$ `Gross Earned Premium` $-$ `Gross Incurred Claims` $-$ `Underwriting & Admin Expenses`
  - `Net Income` $=$ `Net Earned Premium` $-$ `Net Incurred Claims` $-$ `Expenses` $+$ `Investment Income` $-$ `Corporate Tax Expense`
- **Insurance Balance Sheet Snapshot Table:** Queries `BalanceSheet` with `isLatestSnapshot = true`, verifying `Total Assets = Total Liabilities + Shareholders' Equity` and computing `Solvency = (Shareholders' Equity / Required Solvency Capital) × 100`.

---

### 3.4 Variance Analysis

![Variance Analysis Screen](docs/images/04-variance.png)

**Purpose:** Identifies which Business Lines, Countries, Customers, Products, Channels, and Reinsurers drive the largest favorable or unfavorable budget and forecast variances.

**Grid & Chart Calculations:**
- **Variance by Business Line & Variance by Country:** Displays `budgetVarPremium` (`Actual - Budget`) and `forecastVarPremium` (`Actual - Forecast`).
- **Variance Detail Across Dimensions Table:** Ranked by `|budget_variance|` descending via `/analysis/variance-drivers`.
  - `Budget Var` $=$ `Actual - Budget`
  - `Forecast Var` $=$ `Actual - Forecast`
  - `Contribution %` $=$ $\max\left(\frac{|\text{member budgetVar}|}{|\text{portfolio budgetVar}|}, \frac{|\text{member forecastVar}|}{|\text{portfolio forecastVar}|}\right) \times 100$.

---

### 3.5 Trend Analysis (Day-by-Day to Yearly)

![Trends Screen (Monthly)](docs/images/05-trends.png)

**Purpose:** Track portfolio and Business Line trajectories across **5 selectable granularities**: `Day-by-Day`, `Monthly`, `Quarterly`, `Half-Yearly`, and `Yearly`.

**How It Works:**
- Clicking any granularity pill calls `GET /analysis/timeseries?granularity=<mode>` backed by `Time.dateValue` (daily), `Time.yearMonth` (monthly), `Time.fiscalPeriod` (quarterly), `Time.fiscalYearHalf` (half-yearly), or `Time.fiscalYear` (yearly).
- **Portfolio Chart:** Plots `Total Budget`, `Forecast`, `Actual`, `Claims`, and `Net Income` across all lines.
- **Line Breakdown Charts:** Three side-by-side charts for `Health`, `Motor & Fleet`, and `Travel` (`Budget`, `Forecast`, `Actual`).

---

### 3.6 Geographic Analysis

![Geographic Analysis Screen](docs/images/06-geography.png)

**Purpose:** Compares underwriting realization and forecast accuracy across North America (`United States of America`) and Europe (`France`, `Germany`, `Italy`, `Netherlands`, `Spain`, `Switzerland`, `United Kingdom`).

**Grid Calculations (`Geographic Variance Detail`):**
- Aggregates `Variance` cube records per `(Country, Business Line)`:
  - `Budget Variance` $=$ `Actual - Budget`
  - `Forecast Accuracy` $=$ $\left(1 - \frac{|\text{Actual} - \text{Forecast}|}{\text{Actual}}\right) \times 100$.

---

### 3.7 Customer Analysis

![Customer Analysis Screen](docs/images/07-customers.png)

**Purpose:** Pinpoints specific corporate, SME, enterprise, and retail accounts contributing the largest variance from budget.

**Grid Calculations (`Top Customer Variance Detail`):**
- `Budget Var` $=$ `Actual - Budget`
- `% vs Budget` $=$ `Variance.budgetVarPremiumPct`
- `Contribution %` $=$ share of total portfolio absolute variance contributed by that customer.

---

### 3.8 Policy Analysis & Drill-Through

![Policy Analysis Screen](docs/images/08-policies.png)

**Purpose:** Direct policy-level search and filtering across `Health`, `Motor & Fleet`, and `Travel` books (`Active`, `Pending`, `Lapsed`).

**Controls & Grid:**
- Search by partial or full **Policy Number**, filter by **Business Line** and **Policy Status**, or click **Full P&L Drill-Down** to open the complete P&L & Variance Bridge drill-down modal for the current filters.

---

### 3.9 AI Financial Insights & Switchable LLM Engine

![AI Insights & LLM Switcher Screen](docs/images/09-ai-insights.png)

**Purpose:** Automated CFO Executive Brief, live variance alerts, live LLM provider switching, and Natural Language Q&A strictly grounded in Cube.js facts.

**Key Components:**
1. **Executive Brief Card:** Displays overall status badge (`On Track`, `At Risk`, `Off Track`), **Confidence Badge**, `Fact-Grounded` badge, P&L + Claims + Balance Sheet summary, **Key Variance Alerts** (lines below budget or with Loss Ratio $> 70\%$), and **Top Variance Drivers**. Click **Regenerate Insights** to force a fresh live Cube.js query (`?refresh=true`).
2. **Switch LLM Provider Panel:** Displays the active engine badge (e.g., `anthropic: claude-3-5-sonnet-20241022` or `ollama: llama3.2`). Click **Switch LLM Provider** to switch at runtime between:
   - **Local Ollama (Llama 3.2)**
   - **OpenAI-Compatible (vLLM / LM Studio / llama.cpp / OpenAI)**
   - **Anthropic Claude**
   - **Deterministic Only (No LLM)**
3. **Ask the CFO AI Analyst:** Type any natural-language financial question (or click a suggested prompt). The response includes a **Confidence Badge**, **Grounded** verification pill, row count + latency, expandable **View Cube.js Query**, and the exact data table returned by Cube.js.

---

### 3.10 Universal Cube.js Drill-Down Modal

![Cube.js Drill-Down Modal](docs/images/10-drilldown-modal.png)

**Purpose:** Auditability and reconciliation—accessible from every screen via **Drill Down** buttons.

**What It Shows:**
- **Reconciled Summary Strip:** Exact `Reconciled Rows`, `Actual Premium`, `Incurred Claims`, `Net Income`, `Budget Variance`, and `Query Latency (ms)` computed over the retrieved policy records.
- **Confidence & Grounding Badges:** `Confidence 100% (High)` and `Cube-Grounded`.
- **Inspect Cube Query:** Expandable raw JSON showing the exact `measures`, `dimensions`, `filters`, `order`, and `limit` sent to `/cubejs-api/v1/load`.
- **Policy-Level Ledger:** Full table of underlying policies (`Policy #`, `Customer`, `Business Line`, `Country`, `Period`, `Premium`, `Claims`, `Expenses`, `Net Income`, `Budget Var`, `Status`).

---

### 3.11 Enterprise Explorer

**Purpose:** Deep enterprise warehouse exploration across all 38 Cube.js schema files, uniting the 13 revenue components, Prior-Year YoY comparisons, Budget build-up bridge, organizational slicers, and close/ETL governance.

**Key Controls & Views:**
- **Organizational & Dimensional Slicers:** Slice portfolio results by `Company`, `Business Unit`, `Legal Entity`, `Account Manager`, `Office`, `Segment`, `Specialty`, `Revenue Type`, `Business Type`, `Adjustment Type`, `Settlement Status`, `Close Period`, or `Business Line`, optionally filtered by fiscal year.
- **13 Revenue Components & Prior-Year YoY:** Displays actual revenue, prior-year baseline, YoY dollar and `%` variance, and component-level breakdowns.
- **Governance Tabs (`Close`, `Budget`, `Forecast`, `ETL`):** Inspect close-period status, budget/forecast versions and references, and ETL batch log health.

---

## 4. Configuring Locally Deployed LLMs (Llama 3.2)

You can run the dashboard 100% locally with **Llama 3.2** (no cloud API keys required):

### Option A: Live Switch from the UI (Zero Restart)
1. Start Ollama on your machine and ensure Llama 3.2 is downloaded:
   ```powershell
   ollama pull llama3.2
   ollama serve
   ```
2. In the dashboard, go to **AI Insights → Switch LLM Provider**.
3. Select **Local Ollama (Llama 3.2)**, verify:
   - **Model Name:** `llama3.2`
   - **Base URL:** `http://host.docker.internal:11434` *(use `http://localhost:11434` if running FastAPI directly outside Docker)*
   - **API Key:** leave blank
4. Click **Apply LLM Provider**. The header badge updates immediately to `ollama: llama3.2`.

### Option B: Persistent Configuration via `.env`
Add these lines to `.env` in the project root:
```ini
LLM_PROVIDER=ollama
LLM_MODEL=llama3.2
LLM_BASE_URL=http://host.docker.internal:11434
LLM_TEMPERATURE=0.0
```
Then apply the environment to `agent-api`:
```powershell
docker compose up -d agent-api
```

### Option C: vLLM / LM Studio / llama.cpp Server
Select **OpenAI-Compatible (vLLM / LM Studio)** (or set `LLM_PROVIDER=openai_compatible`), point **Base URL** to your `/v1` endpoint (e.g., `http://host.docker.internal:1234/v1`), and enter the served model identifier.

---

## 5. Hands-On Training Exercises

1. **Exercise 1 — Stress-Testing a Catastrophe Shock:**
   - Open **Scenario Simulator** → click **Catastrophe Claims Shock** (`+25%` Claims Frequency, `+18%` Severity, `+12%` IBNR Reserves, `+5%` Reinsurance Cession).
   - Observe how `Combined Ratio` rises above `100%`, `Solvency Ratio` drops below the `150%` floor, `Assets = Liabilities + Equity` remains balanced, and the **CFO Strategic Action Playbook** populates Immediate, Short-Term, and Long-Term actions.
   - Now increase **Capital Action** to `+$150M` and observe Solvency Coverage recover above `165%`.
2. **Exercise 2 — Multi-Granularity Financial Review:**
   - Open **Trends** and click `Day-by-Day` → `Monthly` → `Quarterly` → `Half-Yearly` → `Yearly`.
   - Open **P&L & Balance Sheet** and verify the `Solvency` ratio and `Balanced: Assets = Liabilities + Equity` status.
3. **Exercise 3 — Auditing a Dashboard Figure to Policy Level:**
   - On **Overview** or **AI Insights**, click **Drill Down Cube Policies** / **Drill Down Cube Facts**.
   - Click **Inspect Cube Query** to view the Cube.js JSON payload and verify the reconciled totals across the returned policies.
4. **Exercise 4 — Air-Gapped / Local LLM Verification:**
   - On **AI Insights**, switch LLM Provider to **Deterministic Only (No LLM)** or **Local Ollama (`llama3.2`)** and run `"What are the top 10 customers by budget variance?"`. Confirm the `Grounded` badge and exact Cube.js table output.
