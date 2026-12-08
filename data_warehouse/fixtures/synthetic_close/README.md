# October 2026 synthetic close

This package is a test reference for the October 31, 2026 close (FY2026, month 1 under the dashboard's October fiscal-year start). It covers actual P&L for fictional legal entity `SYNTH-HEALTH-US` in USD. All amounts are synthetic. The scope excludes budget, forecast, balance sheet totals, and FX conversion.

| File | Contents |
| --- | --- |
| [general_ledger.csv](general_ledger.csv) | Five double-entry journals with ten lines. Every journal balances, with total debits and credits of USD 200.45 each. |
| [account_mapping.csv](account_mapping.csv) | Every journal account, its dashboard metric where applicable, and the rule for converting debit and credit to the reported sign. |
| [ledger_totals.csv](ledger_totals.csv) | Actual P&L totals derived from the journal and mapping. |
| [dashboard_totals.csv](dashboard_totals.csv) | Actual P&L totals returned by Cube for the same entity, month and currency. |
| [dashboard_fixture.sql](dashboard_fixture.sql) and [dashboard_query.json](dashboard_query.json) | Inputs used to load an isolated test warehouse and extract the corresponding dashboard totals. |
| [reconciliation.json](reconciliation.json) | Exact-decimal comparison of the two totals exports. |

Underwriting profit is premium less incurred claims and underwriting expenses. Net income is underwriting profit plus investment income less income tax. The fixture has no reinsurance activity. The ledger contains offsetting receivables and payables, which are outside this P&L extract.

Run the comparison from the repository root.

```powershell
python scripts/reconcile_ledger.py --ledger data_warehouse/fixtures/synthetic_close/ledger_totals.csv --dashboard data_warehouse/fixtures/synthetic_close/dashboard_totals.csv
```
