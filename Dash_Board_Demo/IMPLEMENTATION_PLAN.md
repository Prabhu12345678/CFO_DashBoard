# Agentic AI CFO Dashboard - Implementation Plan

## Overview
Build a complete CFO Dashboard for a USA & Europe-based Insurance Company (Health, Motor & Fleet, Travel) with:
- 3 OLAP Cubes: Budget, Forecast, Variance
- Daily data simulation via scheduled jobs
- Fact/Dimension tables in a data warehouse
- **Cube.js open-source semantic layer (replaces icCube)**
- AI-powered analysis agent

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    AGENTIC AI CFO DASHBOARD                     │
├─────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │  SCHEDULER   │  │   CUBE.JS    │  │   AI AGENT   │          │
│  │  (Daily Jobs)│──▶│  SEMANTIC    │◀─▶│  (Analysis)  │          │
│  └──────────────┘  │   LAYER      │  └──────────────┘          │
│         │          └──────┬───────┘                  │                  │
│         ▼                 ▼                  ▼                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              DATA WAREHOUSE (PostgreSQL)                  │   │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐        │   │
│  │  │  DIM    │ │  DIM    │ │  FACT   │ │  FACT   │        │   │
│  │  │ Tables  │ │ Tables  │ │ Budget  │ │Forecast │        │   │
│  │  └─────────┘ └─────────┘ └─────────┘ └─────────┘        │   │
│  │                              │                  │         │   │
│  │                              ▼                  ▼         │   │
│  │                       ┌─────────┐            ┌─────────┐  │   │
│  │                       │  FACT   │            │Cube.js  │  │   │
│  │                       │Variance │            │Pre-Aggs │  │   │
│  │                       └─────────┘            └─────────┘  │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

## Phase 1: Data Model & Schema (Week 1)
- [x] Design star schema for all 3 cubes
- [x] Create dimension tables (28+ dimensions)
- [x] Create fact tables for Budget, Forecast, Variance
- [x] Define measures with calculations

## Phase 2: Semantic Layer Setup (Week 1-2) - **MIGRATED TO CUBE.JS**
- [x] Deploy Cube.js (open-source) via Docker
- [x] Create Cube.js schema files (JavaScript) from cube definitions
- [x] Configure pre-aggregations (rollups) for performance
- [x] Test Cube.js JSON queries

## Phase 3: Daily Data Simulation (Week 2)
- [x] Build Python scheduler (APScheduler)
- [x] Create realistic insurance data generators
- [x] Simulate daily ETL: staging → dimensions → facts
- [x] Handle cube relationships (Budget→Forecast→Variance)

## Phase 4: AI Analysis Agent (Week 2-3)
- [x] Build FastAPI agent with Cube.js client
- [x] Connect to Cube.js via REST API
- [x] Implement analysis skills: variance drivers, trend detection, anomalies
- [x] Natural language → Cube.js query translation

## Phase 5: Dashboard UI (Week 3)
- [x] React/TypeScript frontend
- [x] KPI tiles, trend charts, variance waterfall
- [x] Drill-through to policy/customer level
- [x] AI insights panel

## Phase 6: Integration & Testing (Week 3-4)
- [x] End-to-end pipeline test
- [x] Performance tuning
- [x] Documentation

---

## Cube Definitions Summary

### Budget Cube (28 dimensions, 30+ measures)
**Dimensions:** Country, Loss Reason, Office, Revenue Type, Business Type, Budget Version, Specialty, Business Unit, Frequency, Date, Allocation Date, Account Manager, Business Line, Customer, Company, Budget Reference, Policy, Segment, Product Specialty, Market Specialty, Entity

**Key Measures:**
- Base: Amount, Prior Year One-Off, Termination, Last Record
- Build-Up: Actual, Deferrals, Starting Budget, Prior Year One-Off, Termination
- Loss Adj: Loss, Unit Transfer, Net Loss
- Portfolio: Timing, Fluctuation, Other Adjustments, Portfolio One-Off
- New Business: New Business One-Off, Recurring New Business, New Business
- Final: Total Portfolio, Total Budget, Monthly Adjustment, Monthly Budget Total

### Forecast Cube (27 dimensions, 8 measures)
**Dimensions:** Revenue Type, Customer, Company, Account Manager, Specialty, Frequency, Country, Policy, Business Line, Office, Date, Allocation Date, Business Type, Business Unit, Forecast Version, Forecast Reference, Segment, Product Specialty, Market Specialty, Entity

**Measures:** Amount, Last Record, Forecast, Total Budget, Budget Variance

### Variance Cube (29 dimensions, 38 measures)
**Dimensions:** Country, Company, Customer, Account Manager, Revenue Type, Specialty, Frequency, Office, Policy, Business Line, Business Type, Business Unit, Date, Close Period, Adjustment, Reference, Settled, Product Specialty, Market Specialty, Entity, Active Close

**Measures:** Amount, Transactions, Last Receipt, Last Record, Actual, Prior Year, Budget, Total Budget, Forecast, Total Forecast, Revenue Components (12), Variance Measures (11)

---

## Insurance Domain Context
- **Lines of Business:** Health, Motor & Fleet, Travel
- **Geographies:** USA, Europe (UK, Germany, France, etc.)
- **Key Metrics:** Premium, Claims, Loss Ratio, Combined Ratio, Retention
- **Time Granularity:** Daily → Monthly → Quarterly → Annual

---

## Technical Stack
- **Database:** PostgreSQL (data warehouse)
- **Semantic Layer:** **Cube.js (Open Source, Apache 2.0)** - *replaces icCube*
- **Scheduler:** APScheduler (Python)
- **AI Agent:** FastAPI + Anthropic Claude
- **Frontend:** React + Vite + Recharts
- **API:** FastAPI
- **Orchestration:** Docker Compose

---

## Migration from icCube to Cube.js

### Key Changes:
1. **OLAP Engine**: icCube (proprietary, requires license) → Cube.js (open-source, Apache 2.0)
2. **Query Language**: MDX → Cube.js JSON query format
3. **Schema Definition**: XML → JavaScript (Cube.js schema files)
4. **Pre-aggregations**: icCube cache → Cube.js rollup tables in PostgreSQL
5. **API**: XMLA/REST → Cube.js REST API
6. **Licensing**: Commercial (requires license file) → Apache 2.0 (open-source)

### Benefits of Cube.js:
- ✅ Fully open-source (Apache 2.0)
- ✅ No license file required
- ✅ Modern JavaScript/TypeScript ecosystem
- ✅ Native React integration
- ✅ Flexible pre-aggregation system
- ✅ Works with any SQL database
- ✅ Active community and commercial support available

### Files Changed:
- `docker-compose.yml` - Replaced icCube service with Cube.js service
- `docker/Dockerfile.cubejs` - New Dockerfile for Cube.js
- `docker/cubejs/` - Cube.js configuration and schema files
- `agent/api.py` - Updated to use Cube.js client
- `agent/tools/cubejs_client.py` - New Cube.js REST client
- `agent/skills/query_cubes.py` - Updated for Cube.js JSON queries
- `agent/skills/variance_drivers.py` - Updated for Cube.js
- `scheduler/config.yaml` - Updated Cube.js configuration
- `scheduler/jobs/cube_refresh.py` - Updated for Cube.js pre-aggregation refresh
- `docker/entrypoint-agent.sh` - Updated to wait for Cube.js
- `docker/entrypoint-scheduler.sh` - Updated to wait for Cube.js
- `.env` / `.env.example` - Updated environment variables
- `README.md` - Updated documentation