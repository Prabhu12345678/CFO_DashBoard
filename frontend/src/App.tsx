import React, { useState, useEffect, useCallback } from 'react'
import {
  Layout,
  Sidebar,
  Header,
  PageContent,
  KPIRow,
  ChartCard,
  DataTable,
  LoadingSpinner,
  Alert,
  AIInsightsPanel,
  ConfidenceBadge,
  DrillDownModal,
  SimulationCockpit,
} from './components'
import {
  api,
  BalanceSheetResponse,
  ConfidenceAssessment,
  DashboardData,
  DrillDownParams,
  InsightAlert,
  TimeGranularity,
  TimeSeriesResponse,
  VarianceDriversResponse,
} from './lib/api'
import {
  LayoutDashboard,
  BarChart3,
  TrendingUp,
  AlertTriangle,
  Users,
  Globe,
  FileText,
  Sparkles,
  RefreshCw,
  Search,
  Layers,
  Scale,
  Zap,
} from 'lucide-react'

export interface KPIMetric {
  title: string
  value: string
  change?: number
  changeLabel?: string
  sparkline?: number[]
  icon?: React.ReactNode
  variant?: 'primary' | 'success' | 'warning' | 'danger'
}

import { Building2 } from 'lucide-react'
import { EnterpriseExplorerTab } from './components/EnterpriseExplorerTab'

type TabId =
  | 'overview'
  | 'enterprise'
  | 'variance'
  | 'trends'
  | 'financials'
  | 'simulation'
  | 'geography'
  | 'customers'
  | 'policies'
  | 'insights'

const GRANULARITIES: Array<{ id: TimeGranularity; label: string }> = [
  { id: 'daily', label: 'Day-by-Day' },
  { id: 'monthly', label: 'Monthly' },
  { id: 'quarterly', label: 'Quarterly' },
  { id: 'half_yearly', label: 'Half-Yearly' },
  { id: 'yearly', label: 'Yearly' },
]

const num = (v: unknown): number => {
  if (typeof v === 'number') return isNaN(v) ? 0 : v
  if (typeof v === 'string') {
    const n = parseFloat(v)
    return isNaN(n) ? 0 : n
  }
  return 0
}

function App() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [activeTab, setActiveTab] = useState<TabId>('overview')
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    const saved = localStorage.getItem('cfo_theme')
    return saved === 'dark' ? 'dark' : 'light'
  })

  const [dashboardData, setDashboardData] = useState<DashboardData | null>(null)
  const [varianceDrivers, setVarianceDrivers] = useState<VarianceDriversResponse | null>(null)
  const [alerts, setAlerts] = useState<InsightAlert[]>([])
  const [overviewConfidence, setOverviewConfidence] = useState<ConfidenceAssessment | null>(null)
  const [granularity, setGranularity] = useState<TimeGranularity>('quarterly')
  const [timeSeriesData, setTimeSeriesData] = useState<TimeSeriesResponse | null>(null)
  const [balanceSheetData, setBalanceSheetData] = useState<BalanceSheetResponse | null>(null)
  const [drillDownReq, setDrillDownReq] = useState<DrillDownParams | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null)

  // Policy drill-through state
  const [policySearch, setPolicySearch] = useState('')
  const [policyBlFilter, setPolicyBlFilter] = useState('All')
  const [policyStatusFilter, setPolicyStatusFilter] = useState('All')
  const [policies, setPolicies] = useState<Record<string, any>[]>([])
  const [policiesLoading, setPoliciesLoading] = useState(false)
  const [policiesLoadedOnce, setPoliciesLoadedOnce] = useState(false)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    document.documentElement.classList.toggle('dark', theme === 'dark')
    localStorage.setItem('cfo_theme', theme)
  }, [theme])

  const navItems = [
    { id: 'overview', label: 'Overview', icon: LayoutDashboard },
    { id: 'enterprise', label: 'Enterprise & Cubes', icon: Building2 },
    { id: 'simulation', label: 'Scenario Simulator', icon: Zap },
    { id: 'financials', label: 'P&L & Balance Sheet', icon: Scale },
    { id: 'variance', label: 'Variance Analysis', icon: BarChart3 },
    { id: 'trends', label: 'Trends', icon: TrendingUp },
    { id: 'geography', label: 'Geography', icon: Globe },
    { id: 'customers', label: 'Customers', icon: Users },
    { id: 'policies', label: 'Policies', icon: FileText },
    { id: 'insights', label: 'AI Insights', icon: Sparkles },
  ]

  const loadPolicies = useCallback(async (search = policySearch, bl = policyBlFilter, status = policyStatusFilter) => {
    try {
      setPoliciesLoading(true)
      const res = await api.queries.policyDrillThrough('Variance', search.trim() || undefined, bl, status, 50)
      const mapped = (res.data || []).map((row) => ({
        policy_number: row['Policy.policyNumber'] ?? '—',
        customer_name: row['Customer.customerName'] ?? '—',
        business_line: row['BusinessLine.businessLineName'] ?? '—',
        country: row['Country.countryName'] ?? '—',
        premium: num(row['Variance.actualPremium']),
        budget: num(row['Variance.budgetPremium']),
        status: row['Policy.policyStatus'] ?? 'Active',
        variance: num(row['Variance.budgetVarPremium']),
      }))
      setPolicies(mapped)
    } catch (err) {
      console.error('Policy drill-through error:', err)
    } finally {
      setPoliciesLoading(false)
    }
  }, [policySearch, policyBlFilter, policyStatusFilter])

  const loadDashboardData = useCallback(async () => {
    try {
      setLoading(true)
      setError(null)

      const [execRes, waterfallRes, varianceRes, trendsRes, geoRes, topCustRes, insightsRes, tsRes, bsRes] =
        await Promise.allSettled([
          api.queries.executiveSummary('Variance'),
          api.queries.varianceBridgeByDimension('Variance', 'BusinessLine'),
          api.analyzeVarianceDrivers({ top_n: 15 }),
          api.queries.trendAnalysis('Variance', 'All'),
          api.queries.geographicVariance('Variance'),
          api.queries.topCustomersByVariance('Variance', 20),
          api.getInsights(false),
          api.getTimeSeries({ granularity }),
          api.getBalanceSheet({ granularity }),
        ])

      const execVal = execRes.status === 'fulfilled' ? execRes.value : null
      const varVal = varianceRes.status === 'fulfilled' ? varianceRes.value : null

      setDashboardData({
        executiveSummary: execVal,
        waterfall: waterfallRes.status === 'fulfilled' ? waterfallRes.value : null,
        varianceDrivers: varVal,
        trends: trendsRes.status === 'fulfilled' ? trendsRes.value : null,
        geography: geoRes.status === 'fulfilled' ? geoRes.value : null,
        topCustomers: topCustRes.status === 'fulfilled' ? topCustRes.value : null,
      })

      setVarianceDrivers(varVal)
      if (insightsRes.status === 'fulfilled') {
        if (insightsRes.value.alerts) setAlerts(insightsRes.value.alerts)
        if (insightsRes.value.confidence) setOverviewConfidence(insightsRes.value.confidence)
      }
      if (tsRes.status === 'fulfilled') {
        setTimeSeriesData(tsRes.value)
      }
      if (bsRes.status === 'fulfilled') {
        setBalanceSheetData(bsRes.value)
      }

      if (execRes.status === 'rejected' && varianceRes.status === 'rejected') {
        setError('Unable to reach Agent API / Cube.js. Please verify backend services are running.')
      }

      setLastRefresh(new Date())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard data')
      console.error('Dashboard load error:', err)
    } finally {
      setLoading(false)
    }
  }, [granularity])

  useEffect(() => {
    loadDashboardData()
  }, [loadDashboardData])

  const handleGranularityChange = async (next: TimeGranularity) => {
    setGranularity(next)
    try {
      const [tsRes, bsRes] = await Promise.allSettled([
        api.getTimeSeries({ granularity: next }),
        api.getBalanceSheet({ granularity: next }),
      ])
      if (tsRes.status === 'fulfilled') setTimeSeriesData(tsRes.value)
      if (bsRes.status === 'fulfilled') setBalanceSheetData(bsRes.value)
    } catch (err) {
      console.error('Granularity refresh error:', err)
    }
  }

  useEffect(() => {
    if (activeTab === 'policies' && !policiesLoadedOnce) {
      setPoliciesLoadedOnce(true)
      loadPolicies('', 'All', 'All')
    }
  }, [activeTab, policiesLoadedOnce, loadPolicies])

  const formatCurrency = (value: number): string =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(value)

  const getKPIMetrics = (): KPIMetric[] => {
    const rows = dashboardData?.executiveSummary?.data || []
    if (rows.length === 0) {
      return [
        { title: 'Total Budget', value: '$0', icon: <BarChart3 className="w-5 h-5" /> },
        { title: 'Total Forecast', value: '$0', icon: <TrendingUp className="w-5 h-5" /> },
        { title: 'Actual Premium', value: '$0', icon: <LayoutDashboard className="w-5 h-5" /> },
        { title: 'Budget Variance', value: '$0', icon: <AlertTriangle className="w-5 h-5" /> },
        { title: 'Forecast Variance', value: '$0', icon: <AlertTriangle className="w-5 h-5" /> },
        { title: 'Realization vs Budget', value: '0%', icon: <TrendingUp className="w-5 h-5" /> },
      ]
    }

    const totals = rows.reduce(
      (acc, r) => ({
        budget: acc.budget + num(r['Variance.budgetPremium']),
        forecast: acc.forecast + num(r['Variance.forecastPremium']),
        actual: acc.actual + num(r['Variance.actualPremium']),
        budgetVar: acc.budgetVar + num(r['Variance.budgetVarPremium']),
        forecastVar: acc.forecastVar + num(r['Variance.forecastVarPremium']),
      }),
      { budget: 0, forecast: 0, actual: 0, budgetVar: 0, forecastVar: 0 }
    )

    const budgetPct = totals.budget ? (totals.budgetVar / totals.budget) * 100 : 0
    const forecastPct = totals.forecast ? (totals.forecastVar / totals.forecast) * 100 : 0
    const realizationPct = totals.budget ? (totals.actual / totals.budget) * 100 : 0

    return [
      {
        title: 'Total Budget',
        value: formatCurrency(totals.budget),
        icon: <BarChart3 className="w-5 h-5 text-accent" />,
        variant: 'primary',
      },
      {
        title: 'Total Forecast',
        value: formatCurrency(totals.forecast),
        icon: <TrendingUp className="w-5 h-5 text-success" />,
        variant: 'success',
      },
      {
        title: 'Actual Premium',
        value: formatCurrency(totals.actual),
        icon: <LayoutDashboard className="w-5 h-5 text-accent" />,
        variant: 'primary',
      },
      {
        title: 'Budget Variance',
        value: formatCurrency(totals.budgetVar),
        change: budgetPct,
        changeLabel: 'vs Budget',
        icon: <AlertTriangle className="w-5 h-5 text-warning" />,
        variant: totals.budgetVar >= 0 ? 'success' : 'danger',
      },
      {
        title: 'Forecast Variance',
        value: formatCurrency(totals.forecastVar),
        change: forecastPct,
        changeLabel: 'vs Forecast',
        icon: <AlertTriangle className="w-5 h-5 text-warning" />,
        variant: totals.forecastVar >= 0 ? 'success' : 'danger',
      },
      {
        title: '% Real vs Budget',
        value: `${realizationPct.toFixed(1)}%`,
        change: budgetPct,
        changeLabel: 'variance',
        icon: <TrendingUp className="w-5 h-5 text-accent" />,
        variant: realizationPct >= 100 ? 'success' : 'warning',
      },
    ]
  }

  const renderOverviewTab = () => {
    const execChartData = (dashboardData?.executiveSummary?.data || []).map((row) => ({
      name: row['BusinessLine.businessLineName'] || 'Unknown',
      'Total Budget': num(row['Variance.budgetPremium']),
      Forecast: num(row['Variance.forecastPremium']),
      Actual: num(row['Variance.actualPremium']),
    }))

    // Aggregate variance bridge by Business Line from waterfall query
    const bridgeByBl: Record<string, { name: string; Budget: number; Price: number; Volume: number; Mix: number; FX: number; Other: number; Actual: number }> = {}
    for (const row of dashboardData?.waterfall?.data || []) {
      const bl = row['BusinessLine.businessLineName'] || 'Unknown'
      if (!bridgeByBl[bl]) {
        bridgeByBl[bl] = { name: bl, Budget: 0, Price: 0, Volume: 0, Mix: 0, FX: 0, Other: 0, Actual: 0 }
      }
      bridgeByBl[bl].Budget += num(row['Variance.budgetPremium'])
      bridgeByBl[bl].Price += num(row['Variance.priceVariance'])
      bridgeByBl[bl].Volume += num(row['Variance.volumeVariance'])
      bridgeByBl[bl].Mix += num(row['Variance.mixVariance'])
      bridgeByBl[bl].FX += num(row['Variance.fxVariance'])
      bridgeByBl[bl].Other += num(row['Variance.otherVariance'])
      bridgeByBl[bl].Actual += num(row['Variance.actualPremium'])
    }
    const waterfallChartData = Object.values(bridgeByBl)

    const topDriverChartData = Object.entries(varianceDrivers?.drivers_by_dimension || {})
      .flatMap(([dim, drivers]) =>
        drivers.slice(0, 3).map((d) => ({
          label: `${dim}: ${d.member}`,
          'Budget Variance': d.budget_variance,
        }))
      )
      .sort((a, b) => Math.abs(b['Budget Variance']) - Math.abs(a['Budget Variance']))
      .slice(0, 10)

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 flex-wrap">
            <h2 className="text-xl font-semibold">Executive Overview</h2>
            <ConfidenceBadge confidence={overviewConfidence} />
          </div>
          <div className="flex items-center gap-2">
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => setDrillDownReq({ title: 'Executive Overview — Cube Policy Drill-Down' })}
            >
              <Layers className="w-4 h-4" /> Drill Down Cube Policies
            </button>
            <button
              className="btn btn-primary btn-sm"
              onClick={() => setActiveTab('simulation')}
            >
              <Zap className="w-4 h-4" /> Open Scenario Simulator
            </button>
          </div>
        </div>

        <KPIRow metrics={getKPIMetrics()} />

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <ChartCard
            title="Budget vs Forecast vs Actual by Business Line"
            subtitle="Cumulative FY Portfolio Comparison"
            data={execChartData}
            xKey="name"
            yKeys={['Total Budget', 'Forecast', 'Actual']}
            colors={['#0ea5e9', '#10b981', '#8b5cf6']}
            type="bar"
          />

          <ChartCard
            title="Variance Bridge Components by Business Line"
            subtitle="Price, Volume, Mix, FX & Other Drivers"
            data={waterfallChartData}
            xKey="name"
            yKeys={['Price', 'Volume', 'Mix', 'FX', 'Other']}
            colors={['#0ea5e9', '#10b981', '#f59e0b', '#8b5cf6', '#64748b']}
            type="bar"
            stacked
          />
        </div>

        <ChartCard
          title="Top Variance Drivers Across Dimensions"
          subtitle="Largest absolute budget variance contributors"
          data={topDriverChartData}
          xKey="label"
          yKeys={['Budget Variance']}
          colors={['#ef4444']}
          type="horizontalBar"
          height={420}
        />
      </div>
    )
  }

  const renderVarianceTab = () => {
    const blDrivers = (varianceDrivers?.drivers_by_dimension?.BusinessLine || []).map((d) => ({
      name: d.member,
      'Budget Variance': d.budget_variance,
      'Forecast Variance': d.forecast_variance,
    }))

    const countryDrivers = (varianceDrivers?.drivers_by_dimension?.Country || [])
      .slice(0, 8)
      .map((d) => ({
        name: d.member,
        'Budget Variance': d.budget_variance,
      }))

    const tableRows = varianceDrivers
      ? Object.entries(varianceDrivers.drivers_by_dimension || {})
          .flatMap(([dim, drivers]) =>
            drivers.map((d) => ({
              dimension: dim,
              member: d.member,
              actual: d.actual,
              budget: d.budget,
              forecast: d.forecast,
              budget_variance: d.budget_variance,
              forecast_variance: d.forecast_variance,
              contribution_pct: d.contribution_pct,
            }))
          )
          .slice(0, 50)
      : []

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="text-xl font-semibold">Variance Analysis</h2>
            <ConfidenceBadge confidence={overviewConfidence} compact />
          </div>
          <div className="flex items-center gap-2">
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => setDrillDownReq({ title: 'Variance Drivers — Underlying Cube Policies' })}
            >
              <Layers className="w-4 h-4" /> Drill Down Cube Policies
            </button>
            <button className="btn btn-secondary btn-sm" onClick={loadDashboardData} disabled={loading}>
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <ChartCard
            title="Variance by Business Line"
            data={blDrivers}
            xKey="name"
            yKeys={['Budget Variance', 'Forecast Variance']}
            colors={['#ef4444', '#f59e0b']}
            type="bar"
          />

          <ChartCard
            title="Variance by Country"
            data={countryDrivers}
            xKey="name"
            yKeys={['Budget Variance']}
            colors={['#0ea5e9']}
            type="horizontalBar"
          />
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="font-semibold">Variance Detail Across Dimensions</h3>
          </div>
          <div className="card-body">
            <DataTable
              columns={[
                { key: 'dimension', header: 'Dimension' },
                { key: 'member', header: 'Member' },
                { key: 'actual', header: 'Actual', type: 'currency' },
                { key: 'budget', header: 'Budget', type: 'currency' },
                { key: 'forecast', header: 'Forecast', type: 'currency' },
                { key: 'budget_variance', header: 'Budget Var', type: 'currency', variant: 'variance' },
                { key: 'forecast_variance', header: 'Forecast Var', type: 'currency', variant: 'variance' },
                { key: 'contribution_pct', header: 'Contribution %', type: 'percent' },
              ]}
              data={tableRows}
            />
          </div>
        </div>
      </div>
    )
  }

  const formatPeriodFromRow = (row: Record<string, any>, g: TimeGranularity): string => {
    if (g === 'daily') return String(row['Time.dateValue'] || '').slice(0, 10) || 'Unknown'
    if (g === 'monthly') return String(row['Time.yearMonth'] || `FY${row['Time.fiscalYear']} M${row['Time.fiscalMonth']}`)
    if (g === 'quarterly') return String(row['Time.fiscalPeriod'] || `FY${row['Time.fiscalYear']} Q${row['Time.fiscalQuarter']}`)
    if (g === 'half_yearly') return String(row['Time.fiscalYearHalf'] || `FY${row['Time.fiscalYear']} H${row['Time.fiscalHalfYear']}`)
    return `FY${row['Time.fiscalYear']}`
  }

  const renderGranularityBar = () => (
    <div className="granularity-pills" role="group" aria-label="Time granularity">
      {GRANULARITIES.map((g) => (
        <button
          key={g.id}
          type="button"
          className={`granularity-pill ${granularity === g.id ? 'active' : ''}`}
          onClick={() => handleGranularityChange(g.id)}
        >
          {g.label}
        </button>
      ))}
    </div>
  )

  const renderTrendsTab = () => {
    const rawTrends = timeSeriesData?.pnl_data || dashboardData?.trends?.data || []

    const periodTotals: Record<string, { Period: string; 'Total Budget': number; Forecast: number; Actual: number; Claims: number; 'Net Income': number }> = {}
    const byLine: Record<string, Record<string, { Period: string; Budget: number; Forecast: number; Actual: number }>> = {
      Health: {},
      'Motor & Fleet': {},
      Travel: {},
    }

    for (const row of rawTrends) {
      const bl = row['BusinessLine.businessLineName']
      const label = formatPeriodFromRow(row, timeSeriesData ? granularity : 'quarterly')

      if (!periodTotals[label]) {
        periodTotals[label] = { Period: label, 'Total Budget': 0, Forecast: 0, Actual: 0, Claims: 0, 'Net Income': 0 }
      }
      periodTotals[label]['Total Budget'] += num(row['Variance.budgetPremium'])
      periodTotals[label].Forecast += num(row['Variance.forecastPremium'])
      periodTotals[label].Actual += num(row['Variance.actualPremium'])
      periodTotals[label].Claims += num(row['Variance.actualClaims'])
      periodTotals[label]['Net Income'] += num(row['Variance.actualNetIncome'])

      if (bl && byLine[bl]) {
        if (!byLine[bl][label]) {
          byLine[bl][label] = { Period: label, Budget: 0, Forecast: 0, Actual: 0 }
        }
        byLine[bl][label].Budget += num(row['Variance.budgetPremium'])
        byLine[bl][label].Forecast += num(row['Variance.forecastPremium'])
        byLine[bl][label].Actual += num(row['Variance.actualPremium'])
      }
    }

    const totalTrendData = Object.values(periodTotals)

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 flex-wrap">
            <h2 className="text-xl font-semibold">Trend Analysis ({granularity.replace('_', '-')})</h2>
            <ConfidenceBadge confidence={timeSeriesData?.confidence || overviewConfidence} />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {renderGranularityBar()}
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => setDrillDownReq({ title: `Trend Analysis (${granularity}) — Cube Drill-Down` })}
            >
              <Layers className="w-4 h-4" /> Drill Down
            </button>
          </div>
        </div>

        <ChartCard
          title={`Portfolio ${granularity.replace('_', '-')} Trend - Budget, Forecast, Actual, Claims & Net Income`}
          subtitle="All Business Lines Combined"
          data={totalTrendData}
          xKey="Period"
          yKeys={['Total Budget', 'Forecast', 'Actual', 'Claims', 'Net Income']}
          colors={['#0ea5e9', '#10b981', '#8b5cf6', '#f59e0b', '#ec4899']}
          type="line"
        />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {(['Health', 'Motor & Fleet', 'Travel'] as const).map((line) => (
            <ChartCard
              key={line}
              title={`${line} (${granularity.replace('_', '-')})`}
              data={Object.values(byLine[line] || {})}
              xKey="Period"
              yKeys={['Budget', 'Forecast', 'Actual']}
              colors={['#0ea5e9', '#10b981', '#8b5cf6']}
              type="line"
              height={280}
            />
          ))}
        </div>
      </div>
    )
  }

  const renderFinancialsTab = () => {
    const execRows = dashboardData?.executiveSummary?.data || []
    const pnlTotals = execRows.reduce(
      (acc, r) => ({
        grossPremium: acc.grossPremium + num(r['Variance.actualPremium']),
        cededPremium: acc.cededPremium + num(r['Variance.actualCededPremium']),
        netPremium: acc.netPremium + num(r['Variance.actualNetPremium']),
        grossClaims: acc.grossClaims + num(r['Variance.actualClaims']),
        cededClaims: acc.cededClaims + num(r['Variance.actualCededClaims']),
        netClaims: acc.netClaims + num(r['Variance.actualNetClaims']),
        expenses: acc.expenses + num(r['Variance.actualExpenses']),
        uwProfit: acc.uwProfit + num(r['Variance.actualProfit']),
        invIncome: acc.invIncome + num(r['Variance.actualInvestmentIncome']),
        tax: acc.tax + num(r['Variance.actualTaxExpense']),
        netIncome: acc.netIncome + num(r['Variance.actualNetIncome']),
        budgetNetIncome: acc.budgetNetIncome + num(r['Variance.budgetNetIncome']),
        forecastNetIncome: acc.forecastNetIncome + num(r['Variance.forecastNetIncome']),
      }),
      {
        grossPremium: 0, cededPremium: 0, netPremium: 0,
        grossClaims: 0, cededClaims: 0, netClaims: 0,
        expenses: 0, uwProfit: 0, invIncome: 0, tax: 0, netIncome: 0,
        budgetNetIncome: 0, forecastNetIncome: 0,
      }
    )

    const pnlRows = [
      { line: 'Gross Earned Premium', amount: pnlTotals.grossPremium, note: 'Written/earned across Health, Motor & Travel' },
      { line: 'Less: Ceded Reinsurance Premium', amount: -pnlTotals.cededPremium, note: 'Treaty & facultative cessions' },
      { line: 'Net Earned Premium', amount: pnlTotals.netPremium, note: 'Retained underwriting revenue' },
      { line: 'Less: Gross Incurred Claims', amount: -pnlTotals.grossClaims, note: 'Gross policyholder claims' },
      { line: 'Plus: Reinsurance Claims Recoveries', amount: pnlTotals.cededClaims, note: 'Recoveries from reinsurers' },
      { line: 'Net Incurred Claims', amount: -pnlTotals.netClaims, note: 'Retained claims cost' },
      { line: 'Less: Underwriting & Admin Expenses', amount: -pnlTotals.expenses, note: 'Acquisition & operating expenses' },
      { line: 'Underwriting Profit (Gross)', amount: pnlTotals.uwProfit, note: 'Gross Premium - Gross Claims - Expenses' },
      { line: 'Plus: Investment Income', amount: pnlTotals.invIncome, note: 'Portfolio float return' },
      { line: 'Less: Corporate Tax Expense', amount: -pnlTotals.tax, note: 'Effective tax provision' },
      { line: 'Net Income (Bottom Line)', amount: pnlTotals.netIncome, note: `vs Budget ${formatCurrency(pnlTotals.budgetNetIncome)}` },
    ]

    const bsTotals = balanceSheetData?.totals || {}
    const bsRows = [
      { category: 'Asset', account: 'Cash & Equivalents', actual: bsTotals['BalanceSheet.cashAndEquivalents'] ?? 0 },
      { category: 'Asset', account: 'Investment Portfolio', actual: bsTotals['BalanceSheet.investmentPortfolio'] ?? 0 },
      { category: 'Asset', account: 'Premiums Receivable', actual: bsTotals['BalanceSheet.premiumsReceivable'] ?? 0 },
      { category: 'Asset', account: 'Reinsurance Recoverables', actual: bsTotals['BalanceSheet.reinsuranceRecoverables'] ?? 0 },
      { category: 'Asset', account: 'Deferred Acquisition Costs', actual: bsTotals['BalanceSheet.deferredAcquisitionCosts'] ?? 0 },
      { category: 'Asset Total', account: 'Total Assets', actual: bsTotals['BalanceSheet.totalAssets'] ?? 0 },
      { category: 'Liability', account: 'Claims Reserves (Case + IBNR)', actual: bsTotals['BalanceSheet.claimsReserves'] ?? 0 },
      { category: 'Liability', account: 'Unearned Premium Reserves', actual: bsTotals['BalanceSheet.unearnedPremiumReserves'] ?? 0 },
      { category: 'Liability', account: 'Reinsurance Payables', actual: bsTotals['BalanceSheet.reinsurancePayables'] ?? 0 },
      { category: 'Liability', account: 'Other Liabilities', actual: bsTotals['BalanceSheet.otherLiabilities'] ?? 0 },
      { category: 'Liability Total', account: 'Total Liabilities', actual: bsTotals['BalanceSheet.totalLiabilities'] ?? 0 },
      { category: 'Equity', account: "Shareholders' Equity", actual: bsTotals['BalanceSheet.shareholdersEquity'] ?? 0 },
      { category: 'Solvency', account: 'Required Solvency Capital (SCR)', actual: bsTotals['BalanceSheet.requiredSolvencyCapital'] ?? 0 },
    ]

    const bsSeries = (balanceSheetData?.timeseries || []).map((row) => ({
      Period: formatPeriodFromRow(row, granularity),
      'Total Assets': num(row['BalanceSheet.totalAssets']),
      'Claims Reserves': num(row['BalanceSheet.claimsReserves']),
      'Total Liabilities': num(row['BalanceSheet.totalLiabilities']),
      "Shareholders' Equity": num(row['BalanceSheet.shareholdersEquity']),
    }))

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 flex-wrap">
            <h2 className="text-xl font-semibold">Profit & Loss (P&L) & Balance Sheet</h2>
            <ConfidenceBadge confidence={balanceSheetData?.confidence || overviewConfidence} />
            {balanceSheetData?.identity_balanced && (
              <span className="badge badge-success">Balanced: Assets = Liabilities + Equity</span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {renderGranularityBar()}
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => setDrillDownReq({ title: 'Financial Statements — Cube Policy Drill-Down' })}
            >
              <Layers className="w-4 h-4" /> Drill Down Policies
            </button>
          </div>
        </div>

        <ChartCard
          title={`Balance Sheet & Reserves Trajectory (${granularity.replace('_', '-')})`}
          subtitle="Assets, Claims Reserves, Liabilities, and Shareholders' Equity"
          data={bsSeries}
          xKey="Period"
          yKeys={['Total Assets', 'Total Liabilities', 'Claims Reserves', "Shareholders' Equity"]}
          colors={['#0ea5e9', '#f59e0b', '#ef4444', '#10b981']}
          type="line"
        />

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="card">
            <div className="card-header">
              <h3 className="font-semibold">Insurance Profit & Loss Statement</h3>
            </div>
            <div className="card-body">
              <DataTable
                columns={[
                  { key: 'line', header: 'P&L Line Item' },
                  { key: 'amount', header: 'Actual ($)', type: 'currency', variant: 'variance' },
                  { key: 'note', header: 'Cube Basis' },
                ]}
                data={pnlRows}
              />
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="font-semibold">Insurance Balance Sheet Snapshot</h3>
              {balanceSheetData?.derived_ratios?.solvencyCoverageRatioPct !== undefined && (
                <span className="badge badge-info">
                  Solvency: {balanceSheetData.derived_ratios.solvencyCoverageRatioPct.toFixed(1)}%
                </span>
              )}
            </div>
            <div className="card-body">
              <DataTable
                columns={[
                  { key: 'category', header: 'Class' },
                  { key: 'account', header: 'Balance Sheet Account' },
                  { key: 'actual', header: 'Position ($)', type: 'currency' },
                ]}
                data={bsRows}
              />
            </div>
          </div>
        </div>
      </div>
    )
  }

  const renderGeographyTab = () => {
    const rawGeo = dashboardData?.geography?.data || []

    // Aggregate by Country x BusinessLine for stacked/grouped bar chart
    const countryMap: Record<string, { Country: string; Health: number; 'Motor & Fleet': number; Travel: number }> = {}
    // Aggregate by Country x BusinessLine across quarters for clean table
    const detailMap: Record<string, any> = {}

    for (const row of rawGeo) {
      const country = String(row['Country.countryName'] || 'Unknown')
      const region = String(row['Country.region'] || '—')
      const bl = String(row['BusinessLine.businessLineName'] || 'Unknown')
      const budgetVar = num(row['Variance.budgetVarPremium'])
      const actual = num(row['Variance.actualPremium'])
      const budget = num(row['Variance.budgetPremium'])
      const forecast = num(row['Variance.forecastPremium'])

      const displayCountry = country === 'United States of America' ? 'USA' : country
      if (!countryMap[country]) {
        countryMap[country] = { Country: displayCountry, Health: 0, 'Motor & Fleet': 0, Travel: 0 }
      }
      if (bl === 'Health' || bl === 'Motor & Fleet' || bl === 'Travel') {
        countryMap[country][bl] += budgetVar
      }

      const key = `${country}__${bl}`
      if (!detailMap[key]) {
        detailMap[key] = {
          Country: country,
          Region: region,
          'Business Line': bl,
          Actual: 0,
          Budget: 0,
          Forecast: 0,
          Variance: 0,
          ForecastAccuracy: 0,
        }
      }
      detailMap[key].Actual += actual
      detailMap[key].Budget += budget
      detailMap[key].Forecast += forecast
      detailMap[key].Variance += budgetVar
    }

    const detailRows = Object.values(detailMap).map((r: any) => ({
      ...r,
      ForecastAccuracy: r.Actual ? (1 - Math.abs(r.Actual - r.Forecast) / r.Actual) * 100 : 0,
    }))

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="text-xl font-semibold">Geographic Analysis</h2>
            <ConfidenceBadge confidence={overviewConfidence} compact />
          </div>
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => setDrillDownReq({ title: 'Geographic Portfolio — Cube Policy Drill-Down' })}
          >
            <Layers className="w-4 h-4" /> Drill Down Policies
          </button>
        </div>

        <ChartCard
          title="Budget Variance by Country & Business Line"
          data={Object.values(countryMap)}
          xKey="Country"
          yKeys={['Health', 'Motor & Fleet', 'Travel']}
          colors={['#0ea5e9', '#10b981', '#f59e0b']}
          type="bar"
          height={380}
        />

        <div className="card">
          <div className="card-header">
            <h3 className="font-semibold">Geographic Variance Detail</h3>
          </div>
          <div className="card-body">
            <DataTable
              columns={[
                { key: 'Region', header: 'Region' },
                { key: 'Country', header: 'Country' },
                { key: 'Business Line', header: 'Business Line' },
                { key: 'Actual', header: 'Actual', type: 'currency' },
                { key: 'Budget', header: 'Budget', type: 'currency' },
                { key: 'Forecast', header: 'Forecast', type: 'currency' },
                { key: 'Variance', header: 'Budget Variance', type: 'currency', variant: 'variance' },
                { key: 'ForecastAccuracy', header: 'Forecast Accuracy', type: 'percent' },
              ]}
              data={detailRows}
            />
          </div>
        </div>
      </div>
    )
  }

  const renderCustomersTab = () => {
    const driverCustomers = varianceDrivers?.drivers_by_dimension?.Customer || []
    const fallbackCustomers = (dashboardData?.topCustomers?.data || []).map((row, idx) => {
      const actual = num(row['Variance.actualPremium'])
      const budget = num(row['Variance.budgetPremium'])
      const forecast = num(row['Variance.forecastPremium'])
      const bVar = num(row['Variance.budgetVarPremium'])
      return {
        member: row['Customer.customerName'] || 'Unknown',
        actual,
        budget,
        forecast,
        budget_variance: bVar,
        budget_variance_pct: num(row['Variance.budgetVarPremiumPct']),
        contribution_pct: 0,
        rank: idx + 1,
      }
    })

    const customers = driverCustomers.length > 0 ? driverCustomers : fallbackCustomers

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="text-xl font-semibold">Customer Analysis</h2>
            <ConfidenceBadge confidence={overviewConfidence} compact />
          </div>
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => setDrillDownReq({ title: 'Top Customers — Underlying Cube Policies' })}
          >
            <Layers className="w-4 h-4" /> Drill Down Policies
          </button>
        </div>

        <ChartCard
          title="Top Customers by Budget Variance"
          data={customers.slice(0, 15).map((d) => ({
            name: d.member.length > 24 ? d.member.substring(0, 24) + '...' : d.member,
            'Budget Variance': d.budget_variance,
          }))}
          xKey="name"
          yKeys={['Budget Variance']}
          colors={['#ef4444']}
          type="horizontalBar"
          height={460}
        />

        <div className="card">
          <div className="card-header">
            <h3 className="font-semibold">Top Customer Variance Detail</h3>
          </div>
          <div className="card-body">
            <DataTable
              columns={[
                { key: 'member', header: 'Customer' },
                { key: 'actual', header: 'Actual', type: 'currency' },
                { key: 'budget', header: 'Budget', type: 'currency' },
                { key: 'forecast', header: 'Forecast', type: 'currency' },
                { key: 'budget_variance', header: 'Budget Var', type: 'currency', variant: 'variance' },
                { key: 'budget_variance_pct', header: '% vs Budget', type: 'percent' },
                { key: 'contribution_pct', header: 'Contribution %', type: 'percent' },
              ]}
              data={customers.slice(0, 20)}
            />
          </div>
        </div>
      </div>
    )
  }

  const renderPoliciesTab = () => (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h2 className="text-xl font-semibold">Policy Analysis</h2>
          <ConfidenceBadge confidence={overviewConfidence} compact />
        </div>
        <button
          className="btn btn-secondary btn-sm"
          onClick={() =>
            setDrillDownReq({
              title: 'Policy Full P&L & Variance Drill-Down',
              policy_number: policySearch.trim() || undefined,
              business_line: policyBlFilter,
              status: policyStatusFilter,
            })
          }
        >
          <Layers className="w-4 h-4" /> Full P&L Drill-Down
        </button>
      </div>

      <div className="card">
        <div className="card-header flex-wrap gap-3">
          <h3 className="font-semibold">Policy Drill-Through</h3>
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              loadPolicies(policySearch, policyBlFilter, policyStatusFilter)
            }}
          >
            <input
              type="text"
              placeholder="Search policy number..."
              className="input w-64"
              value={policySearch}
              onChange={(e) => setPolicySearch(e.target.value)}
            />
            <select
              className="input w-40"
              value={policyBlFilter}
              onChange={(e) => {
                const val = e.target.value
                setPolicyBlFilter(val)
                loadPolicies(policySearch, val, policyStatusFilter)
              }}
            >
              <option value="All">All Lines</option>
              <option value="Health">Health</option>
              <option value="Motor & Fleet">Motor & Fleet</option>
              <option value="Travel">Travel</option>
            </select>
            <select
              className="input w-40"
              value={policyStatusFilter}
              onChange={(e) => {
                const val = e.target.value
                setPolicyStatusFilter(val)
                loadPolicies(policySearch, policyBlFilter, val)
              }}
            >
              <option value="All">All Statuses</option>
              <option value="Active">Active</option>
              <option value="Pending">Pending</option>
              <option value="Lapsed">Lapsed</option>
            </select>
            <button type="submit" className="btn btn-primary btn-sm" disabled={policiesLoading}>
              <Search className="w-4 h-4" />
              {policiesLoading ? 'Searching...' : 'Search'}
            </button>
          </form>
        </div>
        <div className="card-body">
          {policiesLoading ? (
            <div className="flex items-center justify-center py-12 gap-3">
              <LoadingSpinner size="md" />
              <span className="text-sm text-muted">Loading policy records...</span>
            </div>
          ) : (
            <DataTable
              columns={[
                { key: 'policy_number', header: 'Policy Number' },
                { key: 'customer_name', header: 'Customer' },
                { key: 'business_line', header: 'Business Line' },
                { key: 'country', header: 'Country' },
                { key: 'budget', header: 'Budget', type: 'currency' },
                { key: 'premium', header: 'Actual Premium', type: 'currency' },
                { key: 'status', header: 'Status', type: 'badge' },
                { key: 'variance', header: 'Budget Variance', type: 'currency', variant: 'variance' },
              ]}
              data={policies}
              emptyMessage="No policies match your filter criteria."
            />
          )}
        </div>
      </div>
    </div>
  )

  const renderTabContent = () => {
    switch (activeTab) {
      case 'overview':
        return renderOverviewTab()
      case 'enterprise':
        return <EnterpriseExplorerTab />
      case 'simulation':
        return <SimulationCockpit onDrillDown={setDrillDownReq} />
      case 'financials':
        return renderFinancialsTab()
      case 'variance':
        return renderVarianceTab()
      case 'trends':
        return renderTrendsTab()
      case 'geography':
        return renderGeographyTab()
      case 'customers':
        return renderCustomersTab()
      case 'policies':
        return renderPoliciesTab()
      case 'insights':
        return <AIInsightsPanel onDrillDown={setDrillDownReq} />
      default:
        return renderOverviewTab()
    }
  }

  return (
    <Layout>
      <Sidebar
        open={sidebarOpen}
        collapsed={sidebarCollapsed}
        onClose={() => setSidebarOpen(false)}
        onToggleCollapse={() => setSidebarCollapsed(!sidebarCollapsed)}
        navItems={navItems}
        activeTab={activeTab}
        onTabChange={(tab: TabId) => {
          setActiveTab(tab)
          setSidebarOpen(false)
        }}
      />

      <div className="main-content">
        <Header
          onMenuClick={() => setSidebarOpen(true)}
          sidebarCollapsed={sidebarCollapsed}
          onToggleSidebar={() => setSidebarCollapsed(!sidebarCollapsed)}
          lastRefresh={lastRefresh}
          onRefresh={loadDashboardData}
          loading={loading}
          theme={theme}
          onToggleTheme={() => setTheme((prev) => (prev === 'light' ? 'dark' : 'light'))}
          alerts={alerts}
        />

        <PageContent>
          {error && (
            <div className="mb-4">
              <Alert type="error" message={error} onDismiss={() => setError(null)} />
            </div>
          )}
          {renderTabContent()}
        </PageContent>
      </div>

      <DrillDownModal request={drillDownReq} onClose={() => setDrillDownReq(null)} />
    </Layout>
  )
}

export default App
