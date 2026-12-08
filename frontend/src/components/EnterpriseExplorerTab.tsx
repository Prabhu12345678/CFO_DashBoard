import { useEffect, useState } from 'react'
import { Building2, RefreshCw, ShieldCheck, Layers, GitBranch, Database } from 'lucide-react'
import { api, EnterpriseOverviewResponse } from '../lib/api'
import { KPIRow } from './KPIRow'
import { ChartCard } from './ChartCard'
import { DataTable } from './DataTable'
import { LoadingSpinner } from './LoadingSpinner'
import { Alert } from './Alert'
import { ConfidenceBadge } from './ConfidenceBadge'

const DIMENSION_LABELS: Record<string, string> = {
  Company: 'Company',
  BusinessUnit: 'Business Unit',
  Entity: 'Legal Entity',
  AccountManager: 'Account Manager',
  Office: 'Office',
  Segment: 'Segment',
  Specialty: 'Specialty',
  RevenueType: 'Revenue Type',
  BusinessType: 'Business Type',
  Adjustment: 'Adjustment Type',
  Settled: 'Settlement Status',
  ClosePeriod: 'Close Period',
  BusinessLine: 'Business Line',
}

const formatCompact = (value: number) =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value)

export function EnterpriseExplorerTab() {
  const [dimension, setDimension] = useState<string>('Company')
  const [fiscalYear, setFiscalYear] = useState<string>('All')
  const [data, setData] = useState<EnterpriseOverviewResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [govTab, setGovTab] = useState<'close' | 'budget' | 'forecast' | 'etl'>('close')

  const loadData = async (dim = dimension, fy = fiscalYear) => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.getEnterpriseOverview({
        dimension: dim,
        fiscal_year: fy !== 'All' ? Number(fy) : undefined,
      })
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load enterprise warehouse overview')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData(dimension, fiscalYear)
  }, [dimension, fiscalYear])

  if (loading && !data) {
    return (
      <div className="py-12 text-center">
        <LoadingSpinner size="lg" className="mx-auto mb-3" />
        <p className="text-sm text-[var(--color-text-muted)]">
          Loading Enterprise Cubes (43 models &amp; 13 revenue components)...
        </p>
      </div>
    )
  }

  if (error && !data) {
    return (
      <Alert type="error" title="Enterprise Explorer Unavailable" message={error} />
    )
  }

  if (!data) return null

  const { yoy_summary, revenue_components, budget_buildup, loss_reasons, org_breakdown, governance } = data

  const kpiMetrics = [
    {
      title: 'Actual Performance',
      value: formatCompact(yoy_summary.actual),
      change: yoy_summary.budget_variance_pct,
      changeLabel: 'vs Budget',
      variant: (yoy_summary.budget_variance >= 0 ? 'success' : 'warning') as 'success' | 'warning',
    },
    {
      title: 'Prior Year (YoY Base)',
      value: formatCompact(yoy_summary.prior_year),
      change: yoy_summary.prior_year_variance_pct,
      changeLabel: 'YoY Growth',
      variant: (yoy_summary.prior_year_variance >= 0 ? 'primary' : 'danger') as 'primary' | 'danger',
    },
    {
      title: 'YoY Variance ($)',
      value: formatCompact(yoy_summary.prior_year_variance),
      change: yoy_summary.prior_year_variance_pct,
      changeLabel: 'vs Prior Year',
      variant: (yoy_summary.prior_year_variance >= 0 ? 'success' : 'danger') as 'success' | 'danger',
    },
    {
      title: 'Prior-Year Realization',
      value: `${yoy_summary.realization_pct.toFixed(1)}%`,
      variant: 'primary' as const,
    },
    {
      title: 'Budget Build-Up Total',
      value: formatCompact(
        budget_buildup.find((s) => s.member === 'Budget.totalBudget')?.amount ?? 0
      ),
      change: yoy_summary.forecast_variance_pct,
      changeLabel: 'vs Forecast',
      variant: 'primary' as const,
    },
    {
      title: 'Cube Fact Granularity',
      value: `${yoy_summary.record_count.toLocaleString()} rows`,
      variant: 'success' as const,
    },
  ]

  const revenueChartData = revenue_components.map((c) => ({
    component: c.label,
    Amount: c.amount,
  }))

  const buildupChartData = budget_buildup.map((b) => ({
    stage: b.stage,
    Amount: b.amount,
  }))

  const orgChartData = org_breakdown.slice(0, 12).map((row) => ({
    name: row.name,
    Actual: row.actual,
    'Prior Year': row.prior_year,
    'YoY Delta': row.prior_year_variance,
  }))

  const dims = data.available_dimensions?.length ? data.available_dimensions : Object.keys(DIMENSION_LABELS)

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-xl p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="p-2.5 rounded-lg bg-sky-500/10 text-sky-400">
              <Building2 className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="text-lg font-semibold text-[var(--color-text-primary)]">
                  Enterprise Cubes, Revenue Components & Budget Build-Up
                </h2>
                <ConfidenceBadge confidence={data.confidence} />
              </div>
              <p className="text-sm text-[var(--color-text-secondary)] mt-0.5">
                Full 43-Cube semantic coverage: 13 revenue recognition measures, Prior-Year YoY metrics, Budget attrition &amp; new business bridge, 12 org/governance slicers, and ETL/close audit logs.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div>
              <label className="block text-xs text-[var(--color-text-muted)] mb-1">Enterprise Slicer</label>
              <select
                value={dimension}
                onChange={(e) => setDimension(e.target.value)}
                className="px-3 py-1.5 rounded-lg text-sm bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-[var(--color-text-primary)]"
              >
                {dims.map((d) => (
                  <option key={d} value={d}>
                    {DIMENSION_LABELS[d] || d}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-[var(--color-text-muted)] mb-1">Fiscal Year</label>
              <select
                value={fiscalYear}
                onChange={(e) => setFiscalYear(e.target.value)}
                className="px-3 py-1.5 rounded-lg text-sm bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-[var(--color-text-primary)]"
              >
                <option value="All">All Years</option>
                <option value="2025">FY 2025</option>
                <option value="2026">FY 2026</option>
              </select>
            </div>

            <button
              onClick={() => loadData(dimension, fiscalYear)}
              disabled={loading}
              className="mt-4 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium bg-[var(--color-accent)] text-white hover:opacity-90 disabled:opacity-50"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>
      </div>

      {/* KPI Summary */}
      <KPIRow metrics={kpiMetrics} />

      {/* 13 Revenue Components + Budget Build-Up Charts */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <ChartCard
          title="13 Revenue Recognition Components"
          subtitle="Invoiced, Provisions, Deferrals, Accrued, Earned Fee, WIP & Adjustment revenue"
          data={revenueChartData}
          xKey="component"
          yKeys={['Amount']}
          type="horizontalBar"
          colors={['#0ea5e9']}
          height={360}
        />

        <ChartCard
          title="Budget Build-Up & Portfolio Bridge"
          subtitle="Actual → Starting Budget → Net Loss → Adjustments → New Business → Total Budget"
          data={buildupChartData}
          xKey="stage"
          yKeys={['Amount']}
          type="bar"
          colors={['#10b981']}
          height={360}
        />
      </div>

      {/* Organization Slicer Chart + Table */}
      <div className="grid grid-cols-1 gap-6">
        <ChartCard
          title={`Enterprise Breakdown by ${DIMENSION_LABELS[dimension] || dimension}`}
          subtitle="Actual vs Prior Year and YoY Variance across top entities"
          data={orgChartData}
          xKey="name"
          yKeys={['Actual', 'Prior Year']}
          type="bar"
          colors={['#0ea5e9', '#8b5cf6']}
          height={320}
        />

        <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-xl p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Layers className="w-5 h-5 text-sky-400" />
              <h3 className="text-base font-semibold text-[var(--color-text-primary)]">
                {DIMENSION_LABELS[dimension] || dimension} Scorecard (YoY, Budget &amp; Revenue Recognition)
              </h3>
            </div>
            <span className="text-xs text-[var(--color-text-muted)]">
              {org_breakdown.length} members returned from Cube.js
            </span>
          </div>
          <DataTable
            columns={[
              { key: 'code', header: 'Code' },
              { key: 'name', header: DIMENSION_LABELS[dimension] || dimension },
              { key: 'actual', header: 'Actual', type: 'currency' },
              { key: 'prior_year', header: 'Prior Year', type: 'currency' },
              { key: 'prior_year_variance', header: 'YoY Var ($)', type: 'currency', variant: 'variance' },
              { key: 'prior_year_variance_pct', header: 'YoY %', type: 'percent', variant: 'variance' },
              { key: 'budget_variance', header: 'Budget Var', type: 'currency', variant: 'variance' },
              { key: 'invoiced_revenue', header: 'Invoiced Rev', type: 'currency' },
              { key: 'earned_fee', header: 'Period Rev', type: 'currency' },
            ]}
            data={org_breakdown}
          />
        </div>
      </div>

      {/* Detailed 13-Component Schedule & Budget Attrition Loss Reasons */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-xl p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-4">
            <GitBranch className="w-5 h-5 text-emerald-400" />
            <h3 className="text-base font-semibold text-[var(--color-text-primary)]">
              13-Component Revenue Schedule
            </h3>
          </div>
          <DataTable
            columns={[
              { key: 'label', header: 'Revenue Component' },
              { key: 'category', header: 'Category' },
              { key: 'amount', header: 'Amount', type: 'currency' },
              { key: 'share_of_actual_pct', header: 'Share of Actual', type: 'percent' },
            ]}
            data={revenue_components}
          />
        </div>

        <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-xl p-5 shadow-sm">
          <div className="flex items-center gap-2 mb-4">
            <ShieldCheck className="w-5 h-5 text-amber-400" />
            <h3 className="text-base font-semibold text-[var(--color-text-primary)]">
              Budget Attrition by Loss Reason (LossReason Cube)
            </h3>
          </div>
          <DataTable
            columns={[
              { key: 'loss_reason', header: 'Loss Reason' },
              { key: 'category', header: 'Category' },
              { key: 'net_loss', header: 'Net Loss', type: 'currency', variant: 'variance' },
              { key: 'starting_budget', header: 'Starting Budget', type: 'currency' },
              { key: 'total_budget', header: 'Total Budget', type: 'currency' },
            ]}
            data={loss_reasons}
          />
        </div>
      </div>

      {/* Governance: Close Periods, Budget/Forecast Versions, ETL Audit Log */}
      <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-xl p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2">
            <Database className="w-5 h-5 text-violet-400" />
            <h3 className="text-base font-semibold text-[var(--color-text-primary)]">
              Close Period, Version Control &amp; ETL Audit Governance
            </h3>
          </div>

          <div className="flex flex-wrap gap-2">
            {(
              [
                ['close', `Close Periods (${governance.close_periods.length})`],
                ['budget', `Budget Versions (${governance.budget_versions.length})`],
                ['forecast', `Forecast Versions (${governance.forecast_versions.length})`],
                ['etl', `ETL Batches (${governance.etl_batches.length})`],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setGovTab(key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  govTab === key
                    ? 'bg-[var(--color-accent)] text-white'
                    : 'bg-[var(--color-bg-secondary)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {govTab === 'close' && (
          <DataTable
            columns={[
              { key: 'period_code', header: 'Period Code' },
              { key: 'period_name', header: 'Close Period' },
              { key: 'status', header: 'Status' },
              { key: 'actual', header: 'Actual', type: 'currency' },
              { key: 'budget_variance', header: 'Budget Variance', type: 'currency', variant: 'variance' },
              { key: 'record_count', header: 'Rows', type: 'number' },
            ]}
            data={governance.close_periods}
          />
        )}

        {govTab === 'budget' && (
          <DataTable
            columns={[
              { key: 'version_code', header: 'Version Code' },
              { key: 'version_name', header: 'Version Name' },
              { key: 'fiscal_year', header: 'Fiscal Year', type: 'text' },
              { key: 'version_type', header: 'Type' },
              { key: 'status', header: 'Status' },
              { key: 'record_count', header: 'Records', type: 'number' },
            ]}
            data={governance.budget_versions}
          />
        )}

        {govTab === 'forecast' && (
          <DataTable
            columns={[
              { key: 'version_code', header: 'Version Code' },
              { key: 'version_name', header: 'Version Name' },
              { key: 'fiscal_year', header: 'Fiscal Year', type: 'text' },
              { key: 'forecast_month', header: 'Month', type: 'number' },
              { key: 'version_type', header: 'Type' },
              { key: 'status', header: 'Status' },
              { key: 'record_count', header: 'Records', type: 'number' },
            ]}
            data={governance.forecast_versions}
          />
        )}

        {govTab === 'etl' && (
          <DataTable
            columns={[
              { key: 'batch_id', header: 'Run Timestamp' },
              { key: 'batch_type', header: 'Batch Type' },
              { key: 'status', header: 'Status' },
              { key: 'triggered_by', header: 'Triggered By' },
              { key: 'records_processed', header: 'Processed', type: 'number' },
              { key: 'records_updated', header: 'Updated', type: 'number' },
            ]}
            data={governance.etl_batches}
          />
        )}
      </div>
    </div>
  )
}
