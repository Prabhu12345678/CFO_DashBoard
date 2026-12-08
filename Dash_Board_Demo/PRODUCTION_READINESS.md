# CFO Dashboard production readiness

The standalone deployment supports a private pilot where every authorized user is approved to see the same portfolio, customer, and policy data. Broad rollout requires individual authorization, reconciled warehouse data, operational monitoring, and release testing on representative workloads.

## Deployment architecture

```mermaid
flowchart LR
    U[Finance users] -->|HTTPS| T[Host TLS proxy]
    T -->|Loopback| N[Nginx and static React]
    N -->|Private network| A[FastAPI]
    A -->|Private network| C[Cube semantic layer]
    C -->|Verified TLS and read-only role| W[(Managed PostgreSQL)]
    E[Source ingestion and close pipeline] -->|Validated publication| W
```

The production Compose file runs the static frontend, API, and Cube. The warehouse is provisioned separately. Redis Stack, the demo scheduler, and external model inference are excluded. The dashboard's natural-language interface uses the existing deterministic query pipeline. The gateway requires per-person Basic Auth credentials and allows only dashboard API paths. The release uses one access tier and one deployment host.

## What the review found

| Priority | Finding | Recommended architecture and release evidence |
| --- | --- | --- |
| P0 | The development scheduler generates budget, forecast, and variance facts. Separate wall-clock jobs do not prove that dependencies completed successfully. | Create a warehouse publication pipeline with source snapshots, versioned migrations, idempotent staging keyed by source batch, and a transactionally published close version. Require reconciliation to the source ledger for P&L, policy counts, balance sheet identity and FX. Publish only after checks pass. |
| P0 | The API and Cube mostly use a shared service identity. Some query paths accept caller-provided Cube context, and the demo exposes administrative endpoints. | Put workforce SSO in front of the dashboard and derive role and scope on the server. Apply deny-by-default entitlements across templates, simulations, drill-down, assistant, exports and cache keys. Prove access isolation with identity and entity tests. The private deployment restricts its exposed endpoints and ignores caller-provided Cube identity. |
| P0 | The executive brief labeled multi-year data as a single fiscal year and could report zeroes when its primary query failed. Other endpoints still need systematic reconciliation and failure-state review. | The brief now scopes P&L, drivers, and the latest balance-sheet snapshot to the labeled year. Define a single published close watermark and reporting currency, and use that context across all dashboard sections. Prefer explicit unavailable or stale states. |
| P0 | The Git index already includes `.env` and generated dependencies. Ignore rules do not remove already indexed files. | Remove local credentials and generated files from the index before the initial commit. Establish whether any credentials were shared and rotate any exposed values. Inject deployment secrets through the platform's secret store and scan the release artifact. |
| P1 | The Cube npm audit reports zero high or critical findings after updating the affected transitive packages. Moderate and low findings remain. | Re-run `npm audit --omit=dev --audit-level=high --prefix docker/cubejs` when releasing, review the remaining findings, and scan the final container separately. |
| P1 | Synchronous Cube and LLM calls run inside async handlers, and most API behavior lives in one module. | Keep a modular FastAPI service. Split routers into financial reporting, simulation, and assistant modules. Inject the Cube client, use pooled async HTTP with bounded deadlines, and give long-running analysis a separate queue only if workload measurements justify it. Load-test concurrent refresh, drill-down, and simulation requests. |
| P1 | Cube uses an in-memory queue/cache, and scheduler health messages are the main operations signal. | Add request correlation, sanitized structured logs, query latency and error metrics, and alerts for data freshness, reconciliation and upstream availability. Keep one Cube instance for the pilot. Evaluate Cube Store or a supported shared deployment when capacity tests justify scaling. Exercise warehouse backup recovery and rollback. |
| P1 | Development and container dependencies differ, and the browser build reports a large initial JavaScript bundle. | CI should test the same locked Python environment shipped in the image, build both lockfile-based JavaScript projects, audit dependencies and scan images. Pin approved image digests. Split rarely used views by route and set a measured bundle budget. |
| P2 | Configurable AI providers and draft generated explanations require additional data handling controls. | Keep the deterministic baseline. Before enabling inference, approve model destinations, sanitize inputs and output, and evaluate factuality and entity isolation on a representative set of questions. |

## Private staging setup

1. Provision a PostgreSQL warehouse with the schema expected by the Cube models and a populated, reconciled fiscal period. The Docker initialization SQL and scheduler contain demo assumptions. Create a dedicated login with database connectivity, schema usage and read access only to the relations Cube requires. Have the database administrator enforce a statement timeout appropriate for the workload.
2. Prepare `DASHBOARD_HTPASSWD_FILE` with unique named accounts and bcrypt password hashes. Use absolute host paths for that file and `WAREHOUSE_CA_FILE`. Ensure the mounted files are readable by the respective non-root container users. Supply a random Cube secret of at least 32 characters and give Cube a warehouse hostname that matches its TLS certificate.
3. Populate the variables in [.env.production.example](../.env.production.example) via deployment configuration. Start the stack under a distinct Compose project name.

   ```powershell
   $deploymentEnv = 'C:\secure\cfo-production.env'
   docker compose -p cfo-production --env-file $deploymentEnv -f docker-compose.production.yml config --quiet
   docker compose -p cfo-production --env-file $deploymentEnv -f docker-compose.production.yml up --build -d --wait
   ```

4. Terminate HTTPS at the host proxy and forward to the loopback port. Enforce HTTPS, set edge request limits and forward Basic Auth credentials only to the local gateway. Restrict access to the approved finance cohort. If users require different scopes, complete the SSO and authorization gate first.
5. Smoke-test from the deployed HTTPS hostname. An unauthenticated dashboard request should return 401, an authenticated dashboard query should succeed, and administrative routes such as `/api/llm/config` should return 404. Verify the browser renders the overview, drill-down, simulation and brief against the approved source totals. Check `/livez` for gateway liveness and the API healthcheck for Cube connectivity. A passing probe alone does not establish warehouse freshness.
6. Record the approved image digests and warehouse contract version. Roll back application changes by redeploying the previous approved images against a compatible warehouse. Keep financial releases and recovery procedures under the warehouse publication process.

## General production release gates

- Finance signs off on totals, period, FX, reconciliation tolerances, and source lineage.
- Security signs off on identity, scope enforcement, auditability, and credential handling.
- Operations verifies reliability targets, dashboards, paging and a warehouse restore.
- Engineering verifies real-data browser flows, dependency audits, image provenance, and rollbacks.

## Source ledger reconciliation

Export the approved close from the source ledger and the matching dashboard result independently. Use the same close version, period, entities, reporting currencies, FX basis, sign conventions and units. Use Finance's account-to-metric mapping to aggregate the ledger to one row per key. Include balance sheet amounts as of the close and P&L amounts for the agreed reporting interval. Keep the original extracts and mapping with the close evidence.

The reconciliation script accepts CSV snapshots with the following columns.

```csv
period,entity,currency,scenario,metric,amount
```

```powershell
python scripts/reconcile_ledger.py --ledger ledger-close.csv --dashboard dashboard-close.csv
```

The script compares full-precision decimal amounts and reports differences as dashboard minus ledger. It reports missing keys separately, rejects duplicate keys, and uses exact equality by default. Pass an approved absolute `--tolerance` in the input units if required. Exit codes are `0` for a match, `1` for unresolved differences or missing keys, and `2` for invalid inputs. A passing comparison establishes agreement for the supplied keys. Finance still needs to verify completeness against the expected close and approve the mapping.

## Verification performed

- 61 Python tests passed during the initial production-readiness gate, including readiness, production endpoint restrictions, and executive brief failure cases (the `tests/` suite has since expanded to 101 collected tests covering the five-pillar agent, grounding, catalog questions, simulation, and ETL).
- All three application images built. The frontend dependency audit reported zero findings after the Vite upgrade. The Cube dependency audit reports zero high or critical findings after applying scoped overrides for `basic-ftp`, `graphql-scalars`, and `tar`.
- Cube runs on Node 22 for the patched `tar` dependency. The startup compatibility code gives Cube's GraphQL 15 schema builder a DateTime scalar backed by the patched scalar package. Recheck Cube's REST and GraphQL APIs when removing or updating the overrides.
- The Compose smoke test initialized a fresh PostgreSQL 16 warehouse, verified a TLS connection for the read-only Cube account, and checked the fiscal-year template and executive brief with synthetic rows in two years. The gateway separately passed authentication and administrative route checks.
- Finance reconciliation, representative load testing, and integration with the organization's HTTPS and identity services remain release gates.
