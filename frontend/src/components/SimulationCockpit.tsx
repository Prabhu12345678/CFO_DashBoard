import { useCallback, useEffect, useState } from 'react'
import {
  Sliders,
  Sparkles,
  RotateCcw,
  ShieldCheck,
  Layers,
  Code2,
  Activity,
  Scale,
  TrendingUp,
  Zap,
  Clock,
  CalendarClock,
  Compass,
} from 'lucide-react'
import {
  api,
  DrillDownParams,
  SimulationParams,
  SimulationResponse,
  TimeGranularity,
} from '../lib/api'
import { ChartCard } from './ChartCard'
import { DataTable } from './DataTable'
import { LoadingSpinner } from './LoadingSpinner'
import { ConfidenceBadge } from './ConfidenceBadge'

interface SimulationCockpitProps {
  onDrillDown: (req: DrillDownParams) => void
}

const DEFAULT_PARAMS: SimulationParams = {
  business_line: 'All',
  country: 'All',
  granularity: 'quarterly',
  fiscal_year: null,
  premium_rate_change_pct: 0,
  policy_volume_change_pct: 0,
  retention_shift_pct: 0,
  claims_frequency_change_pct: 0,
  claims_severity_change_pct: 0,
  expense_ratio_delta_bps: 0,
  reinsurance_cession_delta_pct: 0,
  fx_shock_pct: 0,
  investment_yield_delta_bps: 0,
  tax_rate_pct: null,
  reserve_strengthening_pct: 0,
  capital_injection_millions: 0,
}

const PRESETS: Array<{ id: string; label: string; patch: Partial<SimulationParams> }> = [
  { id: 'base', label: 'Zero Shocks · Cube Effective Tax Rate', patch: { ...DEFAULT_PARAMS } },
  {
    id: 'cat',
    label: 'Catastrophe Claims Shock',
    patch: {
      ...DEFAULT_PARAMS,
      claims_frequency_change_pct: 25,
      claims_severity_change_pct: 18,
      reserve_strengthening_pct: 12,
      reinsurance_cession_delta_pct: 5,
    },
  },
  {
    id: 'hard',
    label: 'Hard Market (+10% Rate)',
    patch: {
      ...DEFAULT_PARAMS,
      premium_rate_change_pct: 10,
      policy_volume_change_pct: 4,
      retention_shift_pct: -2,
      expense_ratio_delta_bps: -75,
    },
  },
  {
    id: 'macro',
    label: 'Inflation & FX Stress',
    patch: {
      ...DEFAULT_PARAMS,
      claims_severity_change_pct: 14,
      fx_shock_pct: -8,
      investment_yield_delta_bps: 125,
      expense_ratio_delta_bps: 110,
    },
  },
  {
    id: 'reins',
    label: 'Reinsurance Shield',
    patch: {
      ...DEFAULT_PARAMS,
      reinsurance_cession_delta_pct: 12,
      claims_frequency_change_pct: 15,
      reserve_strengthening_pct: 4,
    },
  },
  {
    id: 'capital',
    label: 'Capital & Solvency Boost',
    patch: {
      ...DEFAULT_PARAMS,
      premium_rate_change_pct: 4,
      investment_yield_delta_bps: 80,
      capital_injection_millions: 75,
    },
  },
]

const GRANULARITY_OPTIONS: Array<{ id: TimeGranularity; label: string }> = [
  { id: 'daily', label: 'Day-by-Day' },
  { id: 'monthly', label: 'Monthly' },
  { id: 'quarterly', label: 'Quarterly' },
  { id: 'half_yearly', label: 'Half-Yearly' },
  { id: 'yearly', label: 'Yearly' },
]

const fmtCurrency = (v: number | null | undefined) => {
  if (v === null || v === undefined || Number.isNaN(v)) return 'Unavailable'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(v)
}

interface SliderControlProps {
  label: string
  value: number
  min: number
  max: number
  step: number
  unit: string
  onChange: (val: number) => void
}

function SliderControl({ label, value, min, max, step, unit, onChange }: SliderControlProps) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-muted">{label}</span>
        <span className="font-mono font-semibold text-accent">
          {value > 0 ? `+${value}` : value}
          {unit}
        </span>
      </div>
      <input
        type="range"
        className="sim-slider"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
      />
    </div>
  )
}

export function SimulationCockpit({ onDrillDown }: SimulationCockpitProps) {
  const [params, setParams] = useState<SimulationParams>(DEFAULT_PARAMS)
  const [activePreset, setActivePreset] = useState<string>('base')
  const [result, setResult] = useState<SimulationResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)
  const [viewMode, setViewMode] = useState<'claims' | 'pnl' | 'balance_sheet'>('claims')
  const [showQueries, setShowQueries] = useState<boolean>(false)

  const executeSimulation = useCallback(async (nextParams: SimulationParams) => {
    try {
      setLoading(true)
      setError(null)
      const res = await api.simulate(nextParams)
      setResult(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Simulation failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = setTimeout(() => {
      executeSimulation(params)
    }, 220)
    return () => clearTimeout(timer)
  }, [params, executeSimulation])

  const updateParam = <K extends keyof SimulationParams>(key: K, val: SimulationParams[K]) => {
    setActivePreset('custom')
    setParams((prev) => ({ ...prev, [key]: val }))
  }

  const applyPreset = (preset: (typeof PRESETS)[number]) => {
    setActivePreset(preset.id)
    setParams((prev) => ({
      ...prev,
      ...preset.patch,
      business_line: prev.business_line,
      country: prev.country,
      granularity: prev.granularity,
    }))
  }

  const kpis = result?.kpis
  const pnlChartData = (result?.pnl_statement || [])
    .filter((i) =>
      ['gross_premium', 'net_earned_premium', 'gross_claims', 'net_claims', 'underwriting_expenses', 'net_income'].includes(
        i.key
      )
    )
    .map((i) => ({
      Item: i.label.replace(' Underwriting & Admin', ''),
      Baseline: i.baseline,
      Simulated: i.simulated,
    }))

  const bsChartData = (result?.balance_sheet_statement || [])
    .filter((i) =>
      ['total_assets', 'claims_reserves', 'unearned_premium_reserves', 'total_liabilities', 'shareholders_equity'].includes(
        i.key
      )
    )
    .map((i) => ({
      Account: i.label.replace(' (Case + IBNR)', ''),
      Baseline: i.baseline,
      Simulated: i.simulated,
    }))

  const tsChartData = (result?.timeseries || []).map((t) => ({
    Period: t.period,
    'Baseline Premium': t.baseline_premium,
    'Simulated Premium': t.simulated_premium,
    'Baseline Claims': t.baseline_claims,
    'Simulated Claims': t.simulated_claims,
    'Simulated Net Income': t.simulated_net_income,
  }))

  return (
    <div className="sim-cockpit space-y-6">
      {/* Header Telemetry Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <Zap className="w-5 h-5 text-accent" />
            <h2 className="text-xl font-bold tracking-tight">CFO Quantum Scenario Simulator</h2>
            <ConfidenceBadge confidence={result?.confidence} />
            {result?.grounding_verified && (
              <span className="badge badge-success flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5" /> Cube Actual Baseline · Scenario Model
              </span>
            )}
            {result?.balance_sheet_identity_verified && (
              <span className="badge badge-info">Assets = Liabilities + Equity Verified</span>
            )}
          </div>
          <p className="text-xs text-muted mt-1">
            Cube measures supply the baseline. Simulated results apply the selected scenario assumptions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() =>
              onDrillDown({
                title: 'Simulation Baseline Policy Records',
                business_line: params.business_line,
                country: params.country,
                limit: 100,
              })
            }
          >
            <Layers className="w-4 h-4" />
            Drill Down Cube Baseline
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setShowQueries(!showQueries)}
            aria-expanded={showQueries}
            aria-controls="simulation-cube-provenance"
          >
            <Code2 className="w-4 h-4" />
            {showQueries ? 'Hide Cube Provenance' : 'Cube Provenance'}
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => {
              setActivePreset('base')
              setParams(DEFAULT_PARAMS)
            }}
          >
            <RotateCcw className="w-4 h-4" />
            Reset
          </button>
        </div>
      </div>

      {/* Presets + Scope & Granularity */}
      <div className="sim-panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-muted uppercase tracking-wider mr-1">
              Presets:
            </span>
            {PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`sim-preset-btn ${activePreset === p.id ? 'active' : ''}`}
                onClick={() => applyPreset(p)}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className="granularity-pills" role="group" aria-label="Simulation time granularity">
            {GRANULARITY_OPTIONS.map((g) => (
              <button
                key={g.id}
                type="button"
                className={`granularity-pill ${params.granularity === g.id ? 'active' : ''}`}
                onClick={() => updateParam('granularity', g.id)}
              >
                {g.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <label className="text-xs text-muted flex items-center gap-2">
            <span>Business Line:</span>
            <select
              className="input w-40"
              value={params.business_line}
              onChange={(e) => updateParam('business_line', e.target.value)}
            >
              <option value="All">All Business Lines</option>
              <option value="Health">Health</option>
              <option value="Motor & Fleet">Motor & Fleet</option>
              <option value="Travel">Travel</option>
            </select>
          </label>

          <label className="text-xs text-muted flex items-center gap-2">
            <span>Geography:</span>
            <select
              className="input w-48"
              value={params.country}
              onChange={(e) => updateParam('country', e.target.value)}
            >
              <option value="All">All Countries (USA & EU)</option>
              <option value="United States of America">United States of America</option>
              <option value="United Kingdom">United Kingdom</option>
              <option value="Germany">Germany</option>
              <option value="France">France</option>
              <option value="Netherlands">Netherlands</option>
              <option value="Spain">Spain</option>
              <option value="Italy">Italy</option>
              <option value="Switzerland">Switzerland</option>
            </select>
          </label>

          {loading && (
            <span className="text-xs text-accent flex items-center gap-2 ml-auto">
              <LoadingSpinner size="sm" /> Recalculating Cube Scenario...
            </span>
          )}
        </div>
      </div>

      {/* Parameter Control Matrix */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="sim-panel sim-panel-glow space-y-3">
          <h3 className="text-sm font-semibold flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-accent" /> Revenue & Retention
          </h3>
          <SliderControl
            label="Premium Rate Shift"
            value={params.premium_rate_change_pct}
            min={-30}
            max={40}
            step={0.5}
            unit="%"
            onChange={(v) => updateParam('premium_rate_change_pct', v)}
          />
          <SliderControl
            label="Policy Volume Growth"
            value={params.policy_volume_change_pct}
            min={-30}
            max={50}
            step={0.5}
            unit="%"
            onChange={(v) => updateParam('policy_volume_change_pct', v)}
          />
          <SliderControl
            label="Portfolio Retention Shift"
            value={params.retention_shift_pct}
            min={-20}
            max={15}
            step={0.5}
            unit="%"
            onChange={(v) => updateParam('retention_shift_pct', v)}
          />
        </div>

        <div className="sim-panel sim-panel-glow space-y-3">
          <h3 className="text-sm font-semibold flex items-center gap-2">
            <Activity className="w-4 h-4 text-warning" /> Claims & Operations
          </h3>
          <SliderControl
            label="Claims Frequency Shock"
            value={params.claims_frequency_change_pct}
            min={-30}
            max={80}
            step={1}
            unit="%"
            onChange={(v) => updateParam('claims_frequency_change_pct', v)}
          />
          <SliderControl
            label="Claims Severity Inflation"
            value={params.claims_severity_change_pct}
            min={-30}
            max={80}
            step={1}
            unit="%"
            onChange={(v) => updateParam('claims_severity_change_pct', v)}
          />
          <SliderControl
            label="Expense Ratio Delta"
            value={params.expense_ratio_delta_bps}
            min={-500}
            max={500}
            step={25}
            unit=" bps"
            onChange={(v) => updateParam('expense_ratio_delta_bps', v)}
          />
        </div>

        <div className="sim-panel sim-panel-glow space-y-3">
          <h3 className="text-sm font-semibold flex items-center gap-2">
            <Sliders className="w-4 h-4 text-success" /> Reinsurance & Macro
          </h3>
          <SliderControl
            label="Reinsurance Cession Delta"
            value={params.reinsurance_cession_delta_pct}
            min={-20}
            max={30}
            step={1}
            unit="%"
            onChange={(v) => updateParam('reinsurance_cession_delta_pct', v)}
          />
          <SliderControl
            label="EUR / GBP FX Shock"
            value={params.fx_shock_pct}
            min={-20}
            max={20}
            step={0.5}
            unit="%"
            onChange={(v) => updateParam('fx_shock_pct', v)}
          />
          <SliderControl
            label="Investment Yield Shift"
            value={params.investment_yield_delta_bps}
            min={-300}
            max={400}
            step={25}
            unit=" bps"
            onChange={(v) => updateParam('investment_yield_delta_bps', v)}
          />
        </div>

        <div className="sim-panel sim-panel-glow space-y-3">
          <h3 className="text-sm font-semibold flex items-center gap-2">
            <Scale className="w-4 h-4 text-accent" /> Reserves, Tax & Capital
          </h3>
          <SliderControl
            label="IBNR Reserve Strengthening"
            value={params.reserve_strengthening_pct}
            min={-10}
            max={35}
            step={0.5}
            unit="%"
            onChange={(v) => updateParam('reserve_strengthening_pct', v)}
          />
          <SliderControl
            label="Scenario Effective Corporate Tax Rate"
            value={params.tax_rate_pct ?? result?.scenario_tax_rate_pct ?? 21}
            min={0}
            max={35}
            step={0.5}
            unit="%"
            onChange={(v) => updateParam('tax_rate_pct', v)}
          />
          <SliderControl
            label="Capital Action (+Inject / -Div)"
            value={params.capital_injection_millions}
            min={-50}
            max={200}
            step={5}
            unit="M"
            onChange={(v) => updateParam('capital_injection_millions', v)}
          />
        </div>
      </div>

      {error && (
        <div className="sim-panel border-red-500 text-sm text-danger">
          {error}
        </div>
      )}

      {showQueries && (
        <section id="simulation-cube-provenance" className="sim-panel space-y-2" aria-label="Cube query provenance">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <h3 className="text-sm font-semibold">Cube query provenance</h3>
            <span className="text-xs text-muted">
              {result?.cube_queries?.length ?? 0} Cube quer{result?.cube_queries?.length === 1 ? 'y' : 'ies'} used for this simulation
            </span>
          </div>
          {result?.cube_queries?.length ? (
            <pre className="query-preview">{JSON.stringify(result.cube_queries, null, 2)}</pre>
          ) : (
            <p className="text-sm text-muted">Cube query provenance will appear when simulation results are available.</p>
          )}
        </section>
      )}

      {/* Grounded Executive Simulation Brief */}
      {result && (
        <div className="sim-panel space-y-2">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <span className="text-sm font-semibold flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-accent" />
              Grounded AI Scenario Summary (Baseline: {result.baseline_row_count} Cube result groups)
            </span>
            <ConfidenceBadge confidence={result.confidence} />
          </div>
          <p className="text-sm leading-relaxed text-slate-200">{result.grounded_summary}</p>
        </div>
      )}

      {/* CFO Strategic Action Playbook: Immediate, Short-Term & Long-Term */}
      {result?.recommended_actions && (
        <div className="sim-panel sim-panel-glow space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-sm font-semibold flex items-center gap-2">
                <Compass className="w-4 h-4 text-accent" />
                CFO / Finance Strategic Action Playbook
              </h3>
              <p className="text-xs text-muted">
                Decision recommendations triggered dynamically from simulated Claims, P&L, and Solvency metrics
              </p>
            </div>
            <ConfidenceBadge confidence={result.confidence} compact />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {[
              {
                key: 'immediate' as const,
                heading: 'Immediate Actions (0–30 Days)',
                icon: Clock,
                accentClass: 'text-danger',
                items: result.recommended_actions.immediate || [],
              },
              {
                key: 'short_term' as const,
                heading: 'Short-Term Actions (1–6 Months)',
                icon: CalendarClock,
                accentClass: 'text-warning',
                items: result.recommended_actions.short_term || [],
              },
              {
                key: 'long_term' as const,
                heading: 'Long-Term Actions (6–24 Months)',
                icon: Compass,
                accentClass: 'text-accent',
                items: result.recommended_actions.long_term || [],
              },
            ].map((col) => {
              const Icon = col.icon
              return (
                <div key={col.key} className="sim-kpi-card space-y-3">
                  <div className="flex items-center gap-2 font-semibold text-sm">
                    <Icon className={`w-4 h-4 ${col.accentClass}`} />
                    <span>{col.heading}</span>
                  </div>
                  {col.items.length === 0 ? (
                    <p className="text-xs text-muted">No special action triggered for this horizon.</p>
                  ) : (
                    <div className="space-y-3">
                      {col.items.map((item, idx) => {
                        const badgeCls =
                          item.priority === 'Critical'
                            ? 'badge-danger'
                            : item.priority === 'High'
                            ? 'badge-warning'
                            : item.priority === 'Opportunity'
                            ? 'badge-success'
                            : 'badge-info'
                        return (
                          <div key={idx} className="border-t border-slate-700/60 pt-2 space-y-1">
                            <div className="flex items-center justify-between gap-2 flex-wrap">
                              <span className="text-xs font-semibold text-slate-100">{item.title}</span>
                              <span className={`badge ${badgeCls}`}>{item.priority}</span>
                            </div>
                            <div className="text-[11px] font-mono text-accent">{item.trigger}</div>
                            <p className="text-xs text-slate-300 leading-relaxed">{item.action}</p>
                          </div>
                        )
                      })}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* KPI Impact Strip */}
      {kpis && (
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
          {[
            {
              title: 'Gross Premium',
              sim: fmtCurrency(kpis.simulated_premium),
              base: fmtCurrency(kpis.baseline_premium),
              delta: kpis.simulated_premium - kpis.baseline_premium,
            },
            {
              title: 'Insurance Claims',
              sim: fmtCurrency(kpis.simulated_claims),
              base: fmtCurrency(kpis.baseline_claims),
              delta: kpis.simulated_claims - kpis.baseline_claims,
              invert: true,
            },
            {
              title: 'Net Income (P&L)',
              sim: fmtCurrency(kpis.simulated_net_income),
              base: fmtCurrency(kpis.baseline_net_income),
              delta: kpis.simulated_net_income - kpis.baseline_net_income,
            },
            {
              title: 'Combined Ratio',
              sim: `${kpis.simulated_combined_ratio_pct.toFixed(1)}%`,
              base: `${kpis.baseline_combined_ratio_pct.toFixed(1)}%`,
              delta: kpis.simulated_combined_ratio_pct - kpis.baseline_combined_ratio_pct,
              isPct: true,
              invert: true,
            },
            {
              title: "Shareholders' Equity",
              sim: fmtCurrency(kpis.simulated_equity),
              base: fmtCurrency(kpis.baseline_equity),
              delta:
                kpis.simulated_equity !== null && kpis.baseline_equity !== null
                  ? kpis.simulated_equity - kpis.baseline_equity
                  : 0,
            },
            {
              title: 'Solvency Ratio',
              sim:
                kpis.simulated_solvency_ratio_pct !== null
                  ? `${kpis.simulated_solvency_ratio_pct.toFixed(1)}%`
                  : 'Unavailable',
              base:
                kpis.baseline_solvency_ratio_pct !== null
                  ? `${kpis.baseline_solvency_ratio_pct.toFixed(1)}%`
                  : 'Unavailable',
              delta:
                kpis.simulated_solvency_ratio_pct !== null && kpis.baseline_solvency_ratio_pct !== null
                  ? kpis.simulated_solvency_ratio_pct - kpis.baseline_solvency_ratio_pct
                  : 0,
              isPct: true,
            },
          ].map((card) => {
            const positiveIsGood = card.invert ? card.delta <= 0 : card.delta >= 0
            return (
              <div key={card.title} className="sim-kpi-card">
                <div className="text-xs text-muted">{card.title}</div>
                <div className="text-lg font-bold mt-1">{card.sim}</div>
                <div className="text-xs text-muted mt-0.5">Base: {card.base}</div>
                <div className={`text-xs font-semibold mt-1 ${positiveIsGood ? 'text-success' : 'text-danger'}`}>
                  {card.isPct
                    ? `${card.delta >= 0 ? '+' : ''}${card.delta.toFixed(1)} pts`
                    : `${card.delta >= 0 ? '+' : ''}${fmtCurrency(card.delta)}`}
                </div>
              </div>
            )
          })}
        </div>
      )}

      {result && (
        <div className="sim-panel text-xs text-muted" role="note">
          Baseline sums Cube actuals for {params.country === 'All' ? 'all countries' : params.country},
          {' '}{result.baseline_period_label} ({result.baseline_row_count} grouped rows). The {result.granularity.replace('_', ' ')} setting groups the rows;
          {' '}it does not select a single quarter. Cube effective tax was {result.baseline_effective_tax_rate_pct === null
            ? 'unavailable'
            : `${result.baseline_effective_tax_rate_pct.toFixed(2)}%`}; the scenario applies {result.scenario_tax_rate_pct.toFixed(2)}% tax.
          {' '}FX exposure is {result.fx_exposure_pct_from_cube_currency.toFixed(2)}% from the returned Cube currency mix.
          {' '}Investment-yield shock uses a {result.model_reference_yield_pct.toFixed(1)}% model reference yield.
          {' '}Simulated values are model outputs, not stored Cube measures.
        </div>
      )}

      {/* Deep-Dive Tabs */}
      {result && (
        <div className="space-y-4">
          <div className="granularity-pills">
            <button
              type="button"
              className={`granularity-pill ${viewMode === 'claims' ? 'active' : ''}`}
              onClick={() => setViewMode('claims')}
            >
              Claims & Time Trajectory ({params.granularity})
            </button>
            <button
              type="button"
              className={`granularity-pill ${viewMode === 'pnl' ? 'active' : ''}`}
              onClick={() => setViewMode('pnl')}
            >
              Full Profit & Loss (P&L)
            </button>
            <button
              type="button"
              className={`granularity-pill ${viewMode === 'balance_sheet' ? 'active' : ''}`}
              onClick={() => setViewMode('balance_sheet')}
            >
              Balance Sheet & Solvency
            </button>
          </div>

          {viewMode === 'claims' && (
            <div className="space-y-6">
              <ChartCard
                title={`Simulated vs Baseline Trajectory (${params.granularity})`}
                subtitle="Gross Premium, Insurance Claims & Simulated Net Income"
                data={tsChartData}
                xKey="Period"
                yKeys={['Baseline Premium', 'Simulated Premium', 'Baseline Claims', 'Simulated Claims', 'Simulated Net Income']}
                colors={['#38bdf8', '#818cf8', '#f59e0b', '#ef4444', '#10b981']}
                type="line"
                height={360}
              />

              <div className="card">
                <div className="card-header">
                  <h3 className="font-semibold">Business Line Claims & Profitability Impact</h3>
                  <span className="text-xs text-muted">Click a business line button to inspect underlying cube policies</span>
                </div>
                <div className="card-body space-y-3">
                  <DataTable
                    columns={[
                      { key: 'business_line', header: 'Business Line' },
                      { key: 'baseline_premium', header: 'Base Premium', type: 'currency' },
                      { key: 'simulated_premium', header: 'Sim Premium', type: 'currency' },
                      { key: 'baseline_claims', header: 'Base Claims', type: 'currency' },
                      { key: 'simulated_claims', header: 'Sim Claims', type: 'currency' },
                      { key: 'baseline_net_income', header: 'Base Net Inc', type: 'currency' },
                      { key: 'simulated_net_income', header: 'Sim Net Inc', type: 'currency' },
                      { key: 'simulated_loss_ratio_pct', header: 'Sim Loss Ratio %', type: 'percent' },
                    ]}
                    data={result.business_line_impact}
                  />
                  <div className="flex flex-wrap gap-2">
                    {result.business_line_impact.map((b) => (
                      <button
                        key={b.business_line}
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() =>
                          onDrillDown({
                            title: `${b.business_line} — Cube Policy Drill-Down`,
                            business_line: b.business_line,
                            country: params.country,
                          })
                        }
                      >
                        <Layers className="w-3.5 h-3.5" /> Drill Down {b.business_line}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {viewMode === 'pnl' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <ChartCard
                title="Profit & Loss Comparison (Baseline vs Simulated)"
                data={pnlChartData}
                xKey="Item"
                yKeys={['Baseline', 'Simulated']}
                colors={['#38bdf8', '#8b5cf6']}
                type="bar"
                height={360}
              />
              <div className="card">
                <div className="card-header">
                  <h3 className="font-semibold">Full P&L Statement Impact</h3>
                </div>
                <div className="card-body">
                  <DataTable
                    columns={[
                      { key: 'label', header: 'P&L Line Item' },
                      { key: 'baseline', header: 'Baseline', type: 'currency' },
                      { key: 'simulated', header: 'Simulated', type: 'currency' },
                      { key: 'delta', header: 'Impact ($)', type: 'currency', variant: 'variance' },
                      { key: 'delta_pct', header: 'Impact (%)', type: 'percent' },
                    ]}
                    data={result.pnl_statement}
                  />
                </div>
              </div>
            </div>
          )}

          {viewMode === 'balance_sheet' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <ChartCard
                title="Balance Sheet Impact (Baseline vs Simulated)"
                data={bsChartData}
                xKey="Account"
                yKeys={['Baseline', 'Simulated']}
                colors={['#10b981', '#0ea5e9']}
                type="bar"
                height={380}
              />
              <div className="card">
                <div className="card-header">
                  <h3 className="font-semibold">Balance Sheet & Solvency Statement</h3>
                  <span className="badge badge-success">
                    {result.balance_sheet_identity_verified ? 'Balanced: A = L + E' : 'Snapshot Unavailable'}
                  </span>
                </div>
                <div className="card-body">
                  <DataTable
                    columns={[
                      { key: 'category', header: 'Class' },
                      { key: 'label', header: 'Account' },
                      { key: 'baseline', header: 'Baseline', type: 'currency' },
                      { key: 'simulated', header: 'Simulated', type: 'currency' },
                      { key: 'delta', header: 'Delta ($)', type: 'currency', variant: 'variance' },
                    ]}
                    data={result.balance_sheet_statement.filter((r) => r.category !== 'Ratio')}
                    emptyMessage="BalanceSheet cube snapshot unavailable for the selected filter."
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
