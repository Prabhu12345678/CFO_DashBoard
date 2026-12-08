import { useEffect, useState } from 'react'
import { X, Database, Code2, ShieldCheck, Layers } from 'lucide-react'
import { api, DrillDownParams, DrillDownResponse } from '../lib/api'
import { DataTable } from './DataTable'
import { LoadingSpinner } from './LoadingSpinner'
import { ConfidenceBadge } from './ConfidenceBadge'

interface DrillDownModalProps {
  request: DrillDownParams | null
  onClose: () => void
}

const fmtCurrency = (v: number) =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(v)

export function DrillDownModal({ request, onClose }: DrillDownModalProps) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<DrillDownResponse | null>(null)
  const [showQuery, setShowQuery] = useState(false)

  useEffect(() => {
    if (!request) return
    let cancelled = false
    const run = async () => {
      try {
        setLoading(true)
        setError(null)
        const res = await api.drillDown({ limit: 100, ...request })
        if (!cancelled) {
          setResult(res)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load Cube.js drill-down data')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    run()
    return () => {
      cancelled = true
    }
  }, [request])

  if (!request) return null

  const rows = (result?.data || []).map((r) => ({
    policy: r['Policy.policyNumber'] ?? '—',
    customer: r['Customer.customerName'] ?? '—',
    business_line: r['BusinessLine.businessLineName'] ?? '—',
    country: r['Country.countryName'] ?? '—',
    period: `FY${r['Time.fiscalYear'] ?? ''} Q${r['Time.fiscalQuarter'] ?? ''}`,
    premium: Number(r['Variance.actualPremium'] ?? 0),
    claims: Number(r['Variance.actualClaims'] ?? 0),
    expenses: Number(r['Variance.actualExpenses'] ?? 0),
    net_income: Number(r['Variance.actualNetIncome'] ?? 0),
    budget_var: Number(r['Variance.budgetVarPremium'] ?? 0),
    status: r['Policy.policyStatus'] ?? 'Active',
  }))

  const totals = result?.reconciled_totals || {}

  return (
    <div className="drilldown-backdrop" role="dialog" aria-modal="true" aria-label="Cube Drill-Down">
      <div className="drilldown-modal">
        <div className="drilldown-header">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <Layers className="w-5 h-5 text-accent" />
              <h3 className="font-semibold text-base">
                {request.title || 'Cube.js Policy & Fact Drill-Down'}
              </h3>
              <ConfidenceBadge confidence={result?.confidence} />
              {result?.grounding_verified && (
                <span className="badge badge-success flex items-center gap-1">
                  <ShieldCheck className="w-3 h-3" /> Cube-Grounded
                </span>
              )}
            </div>
            <p className="text-xs text-muted mt-1">
              Exact policy-level records from Cube.js{' '}
              {request.business_line && request.business_line !== 'All' ? `• ${request.business_line}` : ''}
              {request.country && request.country !== 'All' ? ` • ${request.country}` : ''}
              {request.customer ? ` • ${request.customer}` : ''}
              {request.year_month ? ` • ${request.year_month}` : ''}
              {request.date_value ? ` • ${request.date_value}` : ''}
              {request.fiscal_year ? ` • FY${request.fiscal_year}` : ''}
              {request.fiscal_quarter ? ` Q${request.fiscal_quarter}` : ''}
              {request.fiscal_half_year ? ` H${request.fiscal_half_year}` : ''}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {result?.query && (
              <button className="btn btn-secondary btn-sm" onClick={() => setShowQuery(!showQuery)}>
                <Code2 className="w-4 h-4" />
                {showQuery ? 'Hide Cube Query' : 'Inspect Cube Query'}
              </button>
            )}
            <button className="btn btn-ghost p-2" onClick={onClose} aria-label="Close drill-down">
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="drilldown-body space-y-4">
          {loading ? (
            <div className="flex items-center justify-center py-12 gap-3">
              <LoadingSpinner size="md" />
              <span className="text-sm text-muted">Querying exact underlying Cube.js records...</span>
            </div>
          ) : error ? (
            <div className="text-sm text-danger p-4">{error}</div>
          ) : (
            <>
              <div className="drilldown-summary-strip">
                <div className="drilldown-stat">
                  <span className="text-xs text-muted">Reconciled Rows</span>
                  <strong>{result?.row_count ?? 0}</strong>
                </div>
                <div className="drilldown-stat">
                  <span className="text-xs text-muted">Actual Premium</span>
                  <strong>{fmtCurrency(totals['Variance.actualPremium'] ?? 0)}</strong>
                </div>
                <div className="drilldown-stat">
                  <span className="text-xs text-muted">Incurred Claims</span>
                  <strong>{fmtCurrency(totals['Variance.actualClaims'] ?? 0)}</strong>
                </div>
                <div className="drilldown-stat">
                  <span className="text-xs text-muted">Net Income</span>
                  <strong>{fmtCurrency(totals['Variance.actualNetIncome'] ?? 0)}</strong>
                </div>
                <div className="drilldown-stat">
                  <span className="text-xs text-muted">Budget Variance</span>
                  <strong>{fmtCurrency(totals['Variance.budgetVarPremium'] ?? 0)}</strong>
                </div>
                <div className="drilldown-stat">
                  <span className="text-xs text-muted">Query Latency</span>
                  <strong className="flex items-center gap-1">
                    <Database className="w-3.5 h-3.5 text-accent" />
                    {(result?.execution_time_ms ?? 0).toFixed(0)} ms
                  </strong>
                </div>
              </div>

              {showQuery && result?.query && (
                <pre className="query-preview">{JSON.stringify(result.query, null, 2)}</pre>
              )}

              <DataTable
                columns={[
                  { key: 'policy', header: 'Policy #' },
                  { key: 'customer', header: 'Customer' },
                  { key: 'business_line', header: 'Business Line' },
                  { key: 'country', header: 'Country' },
                  { key: 'period', header: 'Period' },
                  { key: 'premium', header: 'Premium', type: 'currency' },
                  { key: 'claims', header: 'Claims', type: 'currency' },
                  { key: 'expenses', header: 'Expenses', type: 'currency' },
                  { key: 'net_income', header: 'Net Income', type: 'currency' },
                  { key: 'budget_var', header: 'Budget Var', type: 'currency', variant: 'variance' },
                  { key: 'status', header: 'Status', type: 'badge' },
                ]}
                data={rows}
                emptyMessage="No underlying cube policy records match this filter."
              />
            </>
          )}
        </div>
      </div>
    </div>
  )
}
