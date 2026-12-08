# CFO Dashboard — System Architecture & Technical Reference

This document details the end-to-end architecture, data pipelines, Cube.js semantic layer enhancements over the original cube specifications, exact grid and simulation calculations, zero-assumption fact grounding, confidence scoring mathematics, API contracts, and local LLM deployment configuration.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Presentation Tier (Browser)"]
        UI["React 18 + TypeScript + Recharts\n10 Analytical Views + DrillDownModal\n(:3000)"]
    end

    subgraph App["Application & AI Tier (FastAPI :8000)"]
        API["agent/api.py\nREST Endpoints & Validation"]
        SVC["Five-Pillar Services\n(agent/services/: cube_agent_pipeline,\nast_guardrail, cube_query_grammar,\nlocked_schema_builder, rubric_rag_store,\nredis_metadata_store, semantic_ambiguity)"]
        SIM["SimulationEngine\n(agent/skills/simulation.py)"]
        VAR["VarianceDriversSkill\n(agent/skills/variance_drivers.py)"]
        GRD["Grounding & Confidence\n(agent/skills/grounding.py)"]
        CUBE_CLI["CubeJSClient & QueryTemplates\n(agent/tools/cubejs_client.py)"]
        LLM_CLI["Switchable LLMClient\n(agent/tools/llm_client.py)"]
    end

    subgraph Inference["Switchable LLM Backends"]
        OLLAMA["Local Ollama\n(Llama 3.2 :11434)"]
        OAI["OpenAI-Compatible\n(vLLM / LM Studio / llama.cpp)"]
        ANTH["Anthropic Claude\n(Messages API)"]
        DET["Deterministic Fallback\n(Zero-LLM Mode)"]
    end

    subgraph Semantic["OLAP Semantic Layer (Cube.js :4000)"]
        C_BUD["Budget Cube"]
        C_FCST["Forecast Cube"]
        C_VAR["Variance Cube"]
        C_BS["BalanceSheet Cube"]
        C_DIMS["32 Dimension Cubes + Views + EtlBatchLog\n(38 Schema Files Total)"]
    end

    subgraph Storage["Data Warehouse, Cache & Daily ETL"]
        PG[("PostgreSQL 16 DW\nfact_budget, fact_forecast,\nfact_variance, fact_balance_sheet,\ndim_* (:5432)")]
        REDIS[("Redis Stack (:6379)\nCompact Metadata & Rubric RAG")]
        SCHED["APScheduler (scheduler/main.py)\n7 Daily UTC Jobs"]
    end

    UI -->|"HTTP /api/*"| API
    API --> SVC
    API --> SIM
    API --> VAR
    API --> GRD
    SVC --> REDIS
    SVC --> CUBE_CLI
    SIM --> CUBE_CLI
    SIM --> GRD
    VAR --> CUBE_CLI
    API --> LLM_CLI
    LLM_CLI --> OLLAMA
    LLM_CLI --> OAI
    LLM_CLI --> ANTH
    LLM_CLI --> DET
    CUBE_CLI -->|"POST /cubejs-api/v1/load"| C_VAR
    CUBE_CLI --> C_BS
    CUBE_CLI --> C_BUD
    CUBE_CLI --> C_FCST
    C_BUD --- C_DIMS
    C_FCST --- C_DIMS
    C_VAR --- C_DIMS
    C_BS --- C_DIMS
    C_BUD --> PG
    C_FCST --> PG
    C_VAR --> PG
    C_BS --> PG
    SCHED -->|"Daily Loads"| PG
    SCHED -->|"Warmup /meta & /load"| Semantic
    SCHED -->|"Write ai_insights_latest.json"| API
```

---

## 2. End-to-End Data Flow Diagrams

### 2.1 Daily Scheduled ETL & Insights Pipeline

```mermaid
sequenceDiagram
    autonumber
    participant S as APScheduler (UTC)
    participant PG as PostgreSQL DW
    participant C as Cube.js (:4000)
    participant A as Agent API (:8000)
    participant D as Shared Volume (/app/data/insights)

    S->>PG: 02:00 dim_updates (Countries, Products, Customers, Policies, Dates)
    S->>PG: 03:00 budget_load (Business-day grain P&L into fact_budget)
    S->>PG: 04:00 forecast_load (Budget-linked P&L into fact_forecast)
    S->>PG: 05:00 variance_load (Actuals, Deltas, 5-part Bridge into fact_variance)
    S->>PG: 05:15 balance_sheet_load (Assets = Liab + Equity snapshots into fact_balance_sheet)
    S->>C: 05:30 cube_refresh (/meta check + cache="must-revalidate" warmup)
    S->>A: 06:00 ai_analysis (Variance Drivers + BL + Geo + /analysis/insights?refresh=true)
    A->>C: Query Variance + BalanceSheet Cubes
    C-->>A: Exact aggregated rows
    A-->>S: Grounded Executive Brief + Confidence Score
    S->>D: Persist ai_insights_latest.json
```

### 2.2 Simulation & Strategic Action Playbook Flow

```mermaid
flowchart LR
    P["CFO Adjusts 12 Levers + Scope + Granularity\n(SimulationCockpit.tsx)"] -->|"POST /simulate"| E["SimulationEngine"]
    E -->|"1. Baseline P&L & Claims Query"| V["Cube.js: Variance\n(at daily/monthly/quarterly/half_yearly/yearly)"]
    E -->|"2. Point-in-Time Snapshot Query"| BS["Cube.js: BalanceSheet\n(isLatestSnapshot = true)"]
    V -->|"If 0 rows -> Stop (Never Invent Baseline)"| ERR["Return grounding_verified=True\nsuccess=False"]
    V -->|"Exact Totals over 100% of Rows"| MATH["Deterministic Actuarial & Accounting Math\n+ Multi-Year Flow Annualization"]
    BS --> MATH
    MATH -->|"Check A = L + E"| ACT["_generate_cfo_action_plan\nImmediate | Short-Term | Long-Term"]
    MATH --> CONF["compute_simulation_confidence\n(Baseline + Shock Distance + BS + Horizon)"]
    ACT --> RESP["JSON Response -> SimulationCockpit + DrillDown"]
    CONF --> RESP
```

### 2.3 Natural Language Query & Zero-Assumption Grounding Flow

```mermaid
flowchart LR
    Q["CFO Natural Language Question"] -->|"POST /query/natural-language"| LLM{"Active LLM Configured?\n(Ollama / OpenAI / Claude)"}
    LLM -->|"Yes"| TR["_llm_translate_query\n(json_mode=True)"]
    LLM -->|"No (none)"| DET_Q["_match_nl_query\n(Template Fallback)"]
    TR -->|"Cube.js JSON"| EXEC["CubeJSClient.execute_query"]
    TR -->|"Parse/Exec Failure"| DET_Q
    DET_Q --> EXEC
    EXEC --> FP["build_fact_pack\n(Exact Sums over 100% of Rows + Confidence)"]
    FP --> SYN{"Active LLM Configured?"}
    SYN -->|"Yes"| GEN["LLM Synthesizes Narrative\n(Strict Fact-Pack Prompt, Temp=0.0)"]
    SYN -->|"No"| DET_A["_build_deterministic_answer"]
    GEN --> VER{"verify_text_grounding\nAll numbers match Fact Pack?"}
    VER -->|"Pass"| OUT["Return Verified Answer + Confidence"]
    VER -->|"Fail (Hallucination / Assumption)"| DET_A
    DET_A --> OUT
```

---

## 3. Cube Definitions & Enhancements Over Original Specifications

The original domain specifications were captured in [Budget_Cube.txt](Budget_Cube.txt), [Forecast_Cube.txt](Forecast_Cube.txt), [Variance_Cube.txt](Variance_Cube.txt), and [Cube_Relation_Ship.txt](Cube_Relation_Ship.txt). Below is the exact evolution from the original specification to the implemented PostgreSQL + Cube.js architecture.

### 3.1 Cube Relationship Evolution

- **Original Specification ([Cube_Relation_Ship.txt](Cube_Relation_Ship.txt)):**
  `Budget Cube -> Forecast Cube -> Variance Cube` (Planned Revenue → Updated Expectation → Actual vs. Budget vs. Forecast).
- **Implemented Architecture:**
  `Budget (fact_budget) -> Forecast (fact_forecast) -> Variance (fact_variance) -> BalanceSheet (fact_balance_sheet)`, all joined through **9 Conformed Dimension Cubes** (`BusinessLine`, `Country`, `Customer`, `Policy`, `Product`, `Channel`, `Reinsurance`, `Currency`, `Time`) in [docker/cubejs/schema/](docker/cubejs/schema/).

### 3.2 Cube-by-Cube Enhancement Matrix

| Cube | Original Specification | Implemented Cube.js & DW Enhancements |
| :--- | :--- | :--- |
| **Dimensions** | 20–21 conceptual dimension names per cube (including `Date`, `Country`, `Business Line`, `Customer`, `Policy`, `Close Period`, etc.) | Standardized into **9 conformed Cube.js dimension cubes** (`BusinessLine`, `Country`, `Customer`, `Policy`, `Product`, `Channel`, `Reinsurance`, `Currency`, `Time`). Added `half_year_number`, `year_half`, `fiscal_half_year`, and `fiscal_year_half` in `dim_date` and [Time.js](docker/cubejs/schema/Time.js) to support **daily, monthly, quarterly, half-yearly, and yearly** slicing. |
| **Budget Cube** ([Budget.js](docker/cubejs/schema/Budget.js)) | Revenue build-up measures (`Amount`, `Deferrals`, `Loss`, `New Business`, `Total Budget`) | Added underwriting cost & full P&L measures (`budgetPremium`, `budgetClaims`, `budgetExpenses`, `budgetProfit`, `budgetCededPremium`, `budgetNetPremium`, `budgetCededClaims`, `budgetNetClaims`, `budgetInvestmentIncome`, `budgetTaxExpense`, `budgetNetIncome`), computed insurance ratios (`budgetLossRatio`, `budgetExpenseRatio`, `budgetCombinedRatio`, `budgetProfitMargin`), PostgreSQL `CHECK` identities, and **business-day grain** loading (`~36,000+` rows/year). |
| **Forecast Cube** ([Forecast.js](docker/cubejs/schema/Forecast.js)) | `Amount`, `Last Record`, `Forecast`, `Total Budget`, `Budget Variance` | Added claims, expenses, underwriting profit, ceded/net premium & claims, investment income, tax, net income (`forecastNetIncome`), and calculated forecast ratios (`forecastLossRatio`, `forecastExpenseRatio`, `forecastCombinedRatio`, `forecastProfitMargin`) linked row-for-row to `fact_budget`. |
| **Variance Cube** ([Variance.js](docker/cubejs/schema/Variance.js)) | `Actual`, `Budget`, `Forecast`, revenue components, and variance percentages | Added complete Actual/Budget/Forecast P&L measures + Net Income variances (`budgetVarNetIncome`, `forecastVarNetIncome`), a strictly reconciled **5-component Premium Variance Bridge** (`priceVariance + volumeVariance + mixVariance + fxVariance + otherVariance = budgetVarPremium` enforced by `chk_var_bridge_sum`), gross & net underwriting ratios (`actualNetLossRatio`, `actualNetCombinedRatio`, `actualNetProfitMargin`), and forecast accuracy measures (`forecastAccuracyPremium`, `forecastAccuracyClaims`, `forecastAccuracyProfit`). |
| **BalanceSheet Cube** ([BalanceSheet.js](docker/cubejs/schema/BalanceSheet.js)) | *Not in original specs* | **Newly added cube** backed by `fact_balance_sheet` tracking Assets (`cashAndEquivalents`, `investmentPortfolio`, `premiumsReceivable`, `reinsuranceRecoverables`, `deferredAcquisitionCosts`, `totalAssets`), Liabilities (`claimsReserves`, `unearnedPremiumReserves`, `reinsurancePayables`, `otherLiabilities`, `totalLiabilities`), `shareholdersEquity`, `requiredSolvencyCapital`, `solvencyRatio`, Budget/Forecast BS baselines, `CHECK (total_assets = total_liabilities + shareholders_equity)`, and period-end snapshot flags (`isMonthEnd`, `isQuarterEnd`, `isHalfYearEnd`, `isYearEnd`, `isLatestSnapshot`). |

---

## 4. Exact Calculation Reference (ETL, Cubes, Grids & Simulator)

### 4.1 Daily ETL & Full P&L Formulas ([db_utils.py](scheduler/jobs/db_utils.py), [balance_sheet_load.py](scheduler/jobs/balance_sheet_load.py))

For each policy/channel/country/business-day row with gross premium $P$, gross claims $C$, and expenses $E$:
- **Underwriting Profit:** $\text{Profit} = P - C - E$
- **Reinsurance Cession ($r = 0.18$ when `reinsurance_key` is present, else $0$):**
  - $\text{Ceded Premium} = \text{round}(P \times r, 2)$, $\text{Net Premium} = P - \text{Ceded Premium}$
  - $\text{Ceded Claims (Recoveries)} = \text{round}(C \times r, 2)$, $\text{Net Claims} = C - \text{Ceded Claims}$
- **Investment Income (4.5% yield on $1.35\times$ float):** $\text{InvIncome} = \text{round}(\text{Net Premium} \times 1.35 \times 0.045, 2)$
- **Pre-Tax & Net Income ($21\%$ effective tax when positive):**
  - $\text{PreTax} = \text{Net Premium} - \text{Net Claims} - E + \text{InvIncome}$
  - $\text{Tax} = \text{round}(\max(0, \text{PreTax} \times 0.21), 2)$
  - $\text{Net Income} = \text{PreTax} - \text{Tax}$
- **Balance Sheet Snapshot Positions** (`build_balance_sheet_records`):
  - **Equity:** seeded at $125\times$ daily budget premium, accumulating $45\%$ of daily net income (modeling $55\%$ dividend payout).
  - **Claims Reserves:** seeded at $185\times$ daily claims, updated daily via $R_t = 0.992 R_{t-1} + 1.48 C_t$ (~75% of annualized claims run-rate).
  - **UPR / Payables / Other Liabilities:** $\text{UPR} = 100 P$, $\text{ReinsPayables} = 28 \times \text{CededPrem}$, $\text{OtherLiab} = 18 E$.
  - **Total Assets & Accounting Identity:** $\text{Total Assets} = \text{Total Liabilities} + \text{Shareholders' Equity}$, partitioned across `reinsurance_recoverables`, `premiums_receivable`, `deferred_acquisition_costs`, `cash_and_equivalents` ($18\%$ of investable), and `investment_portfolio` (remainder).
  - **Solvency Capital Requirement (SCR):** $\text{SCR} = 0.20 \times (\text{Daily Net Prem} \times 252) + 0.16 \times \text{Claims Reserves}$.
  - **Solvency Coverage Ratio:** $\text{Solvency \%} = \frac{\text{Shareholders' Equity}}{\text{SCR}} \times 100$.

### 4.2 Cube.js & Dashboard Grid Calculations

| Screen / Grid | Metric / Column | Exact Formula / Source |
| :--- | :--- | :--- |
| **Overview KPIs** ([App.tsx](frontend/src/App.tsx)) | `Budget Variance`, `Forecast Variance`, `% Real vs Budget` | $\sum \text{budgetVarPremium}$, $\sum \text{forecastVarPremium}$, $\frac{\sum \text{actualPremium}}{\sum \text{budgetPremium}} \times 100$ across all Business Lines |
| **Overview Bridge** | `Price`, `Volume`, `Mix`, `FX`, `Other` | Summed from `Variance.priceVariance`, `volumeVariance`, `mixVariance`, `fxVariance`, `otherVariance` (`sum = budgetVarPremium`) |
| **Variance Analysis** ([variance_drivers.py](agent/skills/variance_drivers.py)) | `Contribution %` | $\max\left(\frac{|\text{member budgetVar}|}{|\text{total budgetVar}|}, \frac{|\text{member forecastVar}|}{|\text{total forecastVar}|}\right) \times 100$ |
| **Geography Detail** | `Forecast Accuracy` | $\left(1 - \frac{|\text{Actual} - \text{Forecast}|}{\text{Actual}}\right) \times 100$ |
| **Trends** | `Budget`, `Forecast`, `Actual`, `Claims`, `Net Income` | Grouped by `Time.dateValue` (daily), `Time.yearMonth` (monthly), `Time.fiscalPeriod` (quarterly), `Time.fiscalYearHalf` (half-yearly), or `Time.fiscalYear` (yearly) |
| **P&L & Balance Sheet** | `Solvency Coverage Ratio` | $\frac{\text{Shareholders' Equity}}{\text{Required Solvency Capital}} \times 100$; Balance Sheet queries filter `isLatestSnapshot=true` (snapshot) or period-end flags (`isMonthEnd`, `isQuarterEnd`, `isHalfYearEnd`, `isYearEnd`) so stock values are never double-counted |
| **Drill-Down Modal** | `Reconciled Rows & Totals` | Exact sum across returned policy rows from `Variance` via `/analysis/drilldown` |

### 4.3 Simulation Engine Calculations ([simulation.py](agent/skills/simulation.py))

Given baseline totals aggregated from **100% of returned Cube.js rows** and 12 CFO adjustment levers:
- **FX & Volume Multipliers:** $m_{\text{fx}} = 1 + \frac{\text{fx\_shock\_pct}}{100} \cdot s_{\text{nonUSD}}$ ($s_{\text{nonUSD}} = 0.0$ for USA, $1.0$ for single European country, $0.55$ portfolio-wide), $m_{\text{rate}} = 1 + \frac{\text{rate\_pct}}{100}$, $m_{\text{vol}} = (1 + \frac{\text{vol\_pct}}{100})(1 + \frac{\text{retention\_pct}}{100})$.
- **Simulated Gross & Net Premium:** $P_{\text{sim}} = P_{\text{base}} \cdot m_{\text{rate}} \cdot m_{\text{vol}} \cdot m_{\text{fx}}$; cession ratio $r_{\text{sim}} = \text{clamp}(r_{\text{base}} + \frac{\Delta\text{cession}}{100}, 0, 0.85)$; $P_{\text{net,sim}} = P_{\text{sim}}(1 - r_{\text{sim}})$.
- **Simulated Claims & Recoveries:** $m_{\text{claims}} = (1 + \frac{\text{freq\_pct}}{100})(1 + \frac{\text{sev\_pct}}{100})$; $C_{\text{sim}} = C_{\text{base}} \cdot m_{\text{vol}} \cdot m_{\text{fx}} \cdot m_{\text{claims}}$; recoveries scale by $\text{clamp}(\text{rec\_ratio}_{\text{base}} + \frac{\Delta\text{cession}}{100}, 0, 0.85)$.
- **Simulated Expenses, Yield, Tax & Net Income:** $e_{\text{sim}} = \max(0.02, e_{\text{base}} + \frac{\Delta\text{exp\_bps}}{10000})$, $E_{\text{sim}} = P_{\text{sim}} \cdot e_{\text{sim}}$; investment income scales with yield shift ($\frac{0.045 + \Delta\text{yield\_bps}/10000}{0.045}$) and net premium float ratio; tax = $\max(0, \text{PreTax}_{\text{sim}} \cdot \text{tax\_rate})$.
- **Balance Sheet & Solvency Linkage:**
  - Multi-year P&L deltas are annualized by $Y = \max(1, |\text{distinct Time.fiscalYear}|)$ before updating point-in-time Equity:
    $$\Delta \text{Equity} = \frac{\text{NetInc}_{\text{sim}} - \text{NetInc}_{\text{base}}}{Y} - \text{ReserveStrengtheningHit} + \text{CapitalInjection}$$
  - $\text{Total Assets}_{\text{sim}} = \text{Total Liabilities}_{\text{sim}} + \text{Equity}_{\text{sim}}$ (exact accounting identity verified on every run).
  - $\text{SCR}_{\text{sim}} = \text{SCR}_{\text{base}} \cdot \left(0.45 \cdot \frac{\text{Reserves}_{\text{sim}}}{\text{Reserves}_{\text{base}}} + 0.55 \cdot \frac{P_{\text{net,sim}}}{P_{\text{net,base}}}\right)$.

---

## 5. Fact Grounding & Confidence Score Formulas ([grounding.py](agent/skills/grounding.py))

### 5.1 Zero-Assumption Grounding Rules
1. **Full-Dataset Aggregation:** `build_fact_pack` computes `exact_totals` and `derived_ratios` over **every returned Cube.js row** (ratios/percentages are averaged; currency amounts are summed).
2. **Explicit Unavailability:** Missing or null expected measures are recorded in `unavailable_metrics` and reported explicitly as unavailable—never guessed or defaulted in narrative summaries.
3. **Post-Generation Numeric Verification:** `verify_text_grounding` parses every financial figure (`$`, `%`, `K`/`M`/`B`, decimals, or numbers $\ge 100$) in LLM output and verifies it matches a value in `fact_pack.all_numeric_values` within $\max(1.0, 1.5\%)$ rounding tolerance. Any ungrounded LLM response is discarded and replaced with `_build_deterministic_answer`.

### 5.2 Confidence Score Equations

- **Data Grounding Confidence ($C_{\text{data}} \in [0, 1]$):**
  $$C_{\text{data}} = 0.50 \cdot \text{completeness} + 0.30 \cdot \text{sample\_coverage} + 0.20 \cdot \text{freshness}$$
  where $\text{completeness} = \frac{|\text{expected}| - |\text{unavailable}|}{|\text{expected}|}$, $\text{sample\_coverage} = \min(1.0, 0.60 + 0.40 \cdot \frac{\min(\text{rows}, 10)}{10})$, and $\text{freshness} = 1.0$ (live Cube.js) or $0.78$ (cached daily snapshot). When `row_count == 0`, $C_{\text{data}} = 0.0$.
- **Simulation Confidence ($C_{\text{sim}} \in [0, 1]$):**
  $$C_{\text{sim}} = 0.40 \cdot C_{\text{data}} + 0.30 \cdot \text{model\_certainty} + 0.20 \cdot \text{bs\_factor} + 0.10 \cdot \text{horizon\_factor}$$
  where $\text{stress\_index} = \sum |\text{normalized shocks}|$, $\text{model\_certainty} = \max(0.35, 1.0 - 0.28 \cdot \min(\text{stress\_index}, 2.2))$, $\text{bs\_factor} = 1.0$ if `BalanceSheet` snapshot present else $0.55$, and $\text{horizon\_factor} = \min(1.0, 0.70 + 0.30 \cdot \frac{\min(\text{periods}, 6)}{6})$.
- **Confidence Bands:** **High** ($\ge 0.80$), **Medium** ($0.55\text{–}0.79$), **Low** ($< 0.55$).

---

## 6. Complete API Reference (`agent/api.py`)

| Endpoint | Method | Purpose & Cube Backing |
| :--- | :--- | :--- |
| `/livez` & `/readyz` | `GET` | Liveness and Cube.js readiness probes |
| `/health` | `GET` | Health status, Cube.js `/readyz` check, active `ai_provider` & `ai_model` |
| `/cubes` & `/cubes/{name}/metadata` | `GET` | Cube discovery and measure/dimension schemas from Cube.js `/meta` |
| `/cubes/schema/compact` & `/metadata/sync` | `GET`/`POST` | Compact SQL-stripped Cube/View schema and Redis Stack metadata sync |
| `/query` | `POST` | Direct Cube.js JSON query proxy |
| `/query/template` & `/query/templates` | `POST`/`GET` | Executes 8 pre-built CFO templates (`executive_summary`, `variance_waterfall`, `top_customers_by_variance`, `geographic_variance`, `trend_analysis`, `policy_drill_through`, `variance_bridge_by_dimension`, `forecast_accuracy`) |
| `/query/natural-language`, `/agent/query`, `/agent/query/locked` | `POST` | Translates question via active LLM / five-pillar pipeline (or deterministic fallback), executes Cube.js query, verifies grounding, returns `answer`, `confidence`, `grounding_verified`, and `query` |
| `/agent/contracts` | `GET` | Explicit LLM role, guardrails, and input/output schema contracts |
| `/rag/questions/suggest` & `/rag/search-words` | `GET` | Rubric RAG question suggestions and search-word combinations from Redis Stack |
| `/simulate` | `POST` | Executes `SimulationEngine` against `Variance` + `BalanceSheet` cubes; returns `kpis`, `pnl_statement`, `balance_sheet_statement`, `timeseries`, `business_line_impact`, `recommended_actions` (`immediate`, `short_term`, `long_term`), `confidence`, `grounded_summary`, and `cube_queries` |
| `/analysis/enterprise/overview` | `GET` | Enterprise Explorer overview: 13 revenue components, Prior-Year YoY, Budget build-up bridge, org slicer, and governance |
| `/analysis/timeseries` | `GET` | Returns P&L (`Variance`) and Balance Sheet (`BalanceSheet`) trajectories at `daily`, `monthly`, `quarterly`, `half_yearly`, or `yearly` grain |
| `/analysis/balance-sheet` | `GET` | Returns latest `BalanceSheet` snapshot, historical series, `identity_balanced`, and `confidence` |
| `/analysis/drilldown` | `GET`/`POST` | Policy-level drill-down from `Variance` supporting filters (`business_line`, `country`, `customer`, `policy_number`, `status`, `fiscal_year`, `fiscal_quarter`, `fiscal_half_year`, `year_month`, `date_value`), returning rows, `reconciled_totals`, `confidence`, and `query` |
| `/analysis/insights` | `GET` | Returns cached (`ai_insights_latest.json`) or live (`?refresh=true`) Executive Brief covering Premium, Claims, Expenses, Net Income, Loss/Combined Ratio, Balance Sheet, Alerts, Top Drivers, and Confidence |
| `/analysis/variance-drivers` & `/top` | `POST`/`GET` | Ranks top positive & negative drivers across `BusinessLine`, `Country`, `Customer`, `Product`, `Channel`, `Reinsurance`, `Policy` |
| `/analysis/business-line` & `/geography` | `GET`/`POST` | Aggregated Business Line and Country × Business Line queries |
| `/analysis/refresh-cubes` | `POST` | Sends `cache="must-revalidate"` probe queries for `Budget`, `Forecast`, `Variance` |
| `/llm/config` | `GET`/`POST` | Inspects active LLM config (secrets masked) or hot-switches provider/model/base URL at runtime |

---

## 7. Configuring Locally Deployed LLMs (Llama 3.2 & OpenAI-Compatible)

[llm_client.py](agent/tools/llm_client.py) decouples AI inference from any single vendor.

### 7.1 Local Ollama (Llama 3.2)
1. Install Ollama on the host and pull the model:
   ```powershell
   ollama pull llama3.2
   ollama serve
   ```
2. Configure via `.env` (persistent) or live in the UI (**AI Insights → Switch LLM Provider**):
   ```ini
   LLM_PROVIDER=ollama
   LLM_MODEL=llama3.2
   LLM_BASE_URL=http://host.docker.internal:11434
   LLM_TEMPERATURE=0.0
   ```
   *(If running `uvicorn` directly on the host outside Docker, use `http://localhost:11434`.)*
   Apply Docker env changes with:
   ```powershell
   docker compose up -d agent-api
   ```

### 7.2 Other Local Servers (vLLM, LM Studio, llama.cpp)
Set `LLM_PROVIDER=openai_compatible` and point `LLM_BASE_URL` to your `/v1` endpoint:
```ini
LLM_PROVIDER=openai_compatible
LLM_MODEL=meta-llama/Llama-3.2-3B-Instruct
LLM_BASE_URL=http://host.docker.internal:1234/v1
LLM_API_KEY=optional-token
```

### 7.3 Deterministic-Only Mode (Air-Gapped / Zero LLM)
Set `LLM_PROVIDER=none` (or choose **Deterministic Only** in the UI). Natural language questions use `_match_nl_query`, and summaries use `_build_deterministic_answer` with full `GroundedFactPack` reconciliation.
