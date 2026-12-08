// API client for CFO Dashboard
// Connects to FastAPI Agent API backed by Cube.js
const API_BASE = '/api'
export const isProductionDeployment = import.meta.env.VITE_CFO_PRODUCTION === 'true'

export type TimeGranularity = 'daily' | 'monthly' | 'quarterly' | 'half_yearly' | 'yearly'

export interface ConfidenceAssessment {
  score: number
  label: 'High' | 'Medium' | 'Low'
  factors: Record<string, number>
  rationale: string[]
}

export interface JustificationItem {
  topic: string
  statement: string
  basis: string
  value: string
}

export interface CubeJSQueryResponse {
  success: boolean
  summary: string
  data: Record<string, any>[]
  columns: string[]
  row_count: number
  execution_time_ms: number
  pipeline_trace?: { total_latency_ms?: number; executed_cube_queries?: Record<string, unknown>[] }
  query: Record<string, any>
  error?: string
  answer?: string
  confidence?: ConfidenceAssessment
  grounding_verified?: boolean
  query_source?: string
  answer_source?: string
  question_intent?: string
  needs_clarification?: boolean
  clarification_question?: string
  clarification_options?: string[]
  llm_status_note?: string | null
  justification?: JustificationItem[]
}

export interface SimulationParams {
  business_line: string
  country: string
  granularity: TimeGranularity
  fiscal_year?: number | null
  premium_rate_change_pct: number
  policy_volume_change_pct: number
  retention_shift_pct: number
  claims_frequency_change_pct: number
  claims_severity_change_pct: number
  expense_ratio_delta_bps: number
  reinsurance_cession_delta_pct: number
  fx_shock_pct: number
  investment_yield_delta_bps: number
  tax_rate_pct: number | null
  reserve_strengthening_pct: number
  capital_injection_millions: number
}

export interface StatementLineItem {
  key: string
  label: string
  category?: string
  baseline: number
  simulated: number
  delta: number
  delta_pct: number
}

export interface SimulationActionItem {
  priority: 'Critical' | 'High' | 'Medium' | 'Opportunity'
  title: string
  trigger: string
  action: string
}

export interface SimulationResponse {
  success: boolean
  parameters: SimulationParams
  granularity: TimeGranularity
  baseline_row_count: number
  baseline_period_label: string
  baseline_effective_tax_rate_pct: number | null
  scenario_tax_rate_pct: number
  fx_exposure_pct_from_cube_currency: number
  model_reference_yield_pct: number
  grounding_verified: boolean
  confidence: ConfidenceAssessment
  kpis: {
    baseline_premium: number
    simulated_premium: number
    baseline_claims: number
    simulated_claims: number
    baseline_net_income: number
    simulated_net_income: number
    baseline_loss_ratio_pct: number
    simulated_loss_ratio_pct: number
    baseline_combined_ratio_pct: number
    simulated_combined_ratio_pct: number
    baseline_equity: number | null
    simulated_equity: number | null
    baseline_solvency_ratio_pct: number | null
    simulated_solvency_ratio_pct: number | null
    baseline_claims_reserves: number | null
    simulated_claims_reserves: number | null
  }
  pnl_statement: StatementLineItem[]
  balance_sheet_statement: StatementLineItem[]
  balance_sheet_identity_verified: boolean
  timeseries: Array<{
    period: string
    baseline_premium: number
    simulated_premium: number
    baseline_claims: number
    simulated_claims: number
    baseline_net_income: number
    simulated_net_income: number
  }>
  business_line_impact: Array<{
    business_line: string
    baseline_premium: number
    simulated_premium: number
    baseline_claims: number
    simulated_claims: number
    baseline_net_income: number
    simulated_net_income: number
    baseline_loss_ratio_pct: number
    simulated_loss_ratio_pct: number
  }>
  recommended_actions?: {
    immediate: SimulationActionItem[]
    short_term: SimulationActionItem[]
    long_term: SimulationActionItem[]
  }
  grounded_summary: string
  cube_queries: Record<string, any>[]
  drilldown_context: {
    business_line: string
    country: string
    fiscal_year?: number | null
  }
}

export interface TimeSeriesResponse {
  success: boolean
  granularity: TimeGranularity
  pnl_data: Record<string, any>[]
  balance_sheet_data: Record<string, any>[]
  row_count: number
  exact_totals: Record<string, number>
  confidence: ConfidenceAssessment
  grounding_verified: boolean
  cube_queries: Record<string, any>[]
}

export interface BalanceSheetResponse {
  success: boolean
  granularity: TimeGranularity
  snapshot: Record<string, any>[]
  timeseries: Record<string, any>[]
  totals: Record<string, number>
  derived_ratios: Record<string, number>
  identity_balanced: boolean
  confidence: ConfidenceAssessment
  grounding_verified: boolean
  cube_queries: Record<string, any>[]
}

export interface DrillDownParams {
  cube?: string
  title?: string
  policy_number?: string
  business_line?: string
  status?: string
  country?: string
  customer?: string
  fiscal_year?: number
  fiscal_quarter?: number
  fiscal_half_year?: number
  year_month?: string
  date_value?: string
  limit?: number
}

export interface DrillDownResponse {
  success: boolean
  row_count: number
  execution_time_ms: number
  data: Record<string, any>[]
  columns: string[]
  reconciled_totals: Record<string, number>
  derived_ratios: Record<string, number>
  confidence: ConfidenceAssessment
  grounding_verified: boolean
  query: Record<string, any>
  error?: string
}

export interface LLMConfigSummary {
  configured_provider: string
  active_provider: string
  model: string
  base_url: string
  has_api_key: boolean
  configured: boolean
  ollama_status?: 'ready' | 'model_missing' | 'unreachable'
  temperature: number
  sandbox_mode?: boolean
  web_search_enabled?: boolean
  agent_role?: string
  supported_providers: Array<{ id: string; label: string; default_model: string }>
}

export interface LLMConfigUpdate {
  provider: string
  model?: string
  base_url?: string
  api_key?: string
  temperature?: number
}

export interface VarianceDriver {
  dimension: string
  member: string
  actual: number
  budget: number
  forecast: number
  budget_variance: number
  forecast_variance: number
  budget_variance_pct: number
  forecast_variance_pct: number
  contribution_pct: number
  rank: number
}

export interface VarianceDriversResponse {
  success?: boolean
  cube: string
  dimensions_analyzed: string[]
  top_n: number
  drivers_by_dimension: Record<string, VarianceDriver[]>
  total_budget_variance: number
  total_forecast_variance: number
  summary?: string
}

export interface InsightAlert {
  severity: 'error' | 'warning' | 'info' | 'success'
  title: string
  message: string
}

export interface AIInsightsResponse {
  fiscal_year: number
  generated_at: string
  overall_status?: string
  total_actual_premium?: number
  total_budget_premium?: number
  total_forecast_premium?: number
  total_actual_claims?: number
  total_actual_expenses?: number
  total_net_income?: number
  loss_ratio_pct?: number
  combined_ratio_pct?: number
  balance_sheet?: {
    total_assets: number
    claims_reserves: number
    total_liabilities: number
    shareholders_equity: number
    solvency_ratio_pct: number
  } | null
  total_budget_variance: number
  total_forecast_variance: number
  top_drivers: string[]
  alerts?: InsightAlert[]
  highlights?: string[]
  executive_summary: string
  confidence?: ConfidenceAssessment
  grounding_verified?: boolean
  cube_queries?: Record<string, any>[]
}

export interface DashboardData {
  executiveSummary: CubeJSQueryResponse | null
  waterfall: CubeJSQueryResponse | null
  varianceDrivers: VarianceDriversResponse | null
  trends: CubeJSQueryResponse | null
  geography: CubeJSQueryResponse | null
  topCustomers: CubeJSQueryResponse | null
}

export interface EnterpriseRevenueComponent {
  key: string
  label: string
  member: string
  category: string
  amount: number
  share_of_actual_pct: number
}

export interface EnterpriseBudgetBuildupStep {
  stage: string
  member: string
  amount: number
  kind: 'base' | 'subtotal' | 'delta' | 'total'
}

export interface EnterpriseLossReasonRow {
  loss_reason: string
  category: string
  net_loss: number
  starting_budget: number
  total_budget: number
  record_count: number
}

export interface EnterpriseOrgRow {
  dimension: string
  code: string
  name: string
  actual: number
  prior_year: number
  prior_year_variance: number
  prior_year_variance_pct: number
  budget_variance: number
  budget_variance_pct: number
  forecast_variance: number
  invoiced_revenue: number
  earned_fee: number
  record_count: number
}

export interface EnterpriseOverviewResponse {
  dimension: string
  available_dimensions: string[]
  fiscal_year?: number | null
  yoy_summary: {
    actual: number
    prior_year: number
    prior_year_variance: number
    prior_year_variance_pct: number
    realization_pct: number
    budget_variance: number
    budget_variance_pct: number
    forecast_variance: number
    forecast_variance_pct: number
    record_count: number
  }
  revenue_components: EnterpriseRevenueComponent[]
  budget_buildup: EnterpriseBudgetBuildupStep[]
  loss_reasons: EnterpriseLossReasonRow[]
  org_breakdown: EnterpriseOrgRow[]
  governance: {
    close_periods: Array<{
      period_code: string
      period_name: string
      status: string
      is_current: boolean
      actual: number
      budget_variance: number
      record_count: number
    }>
    budget_versions: Array<{
      version_code: string
      version_name: string
      fiscal_year: number
      version_type: string
      status: string
      record_count: number
    }>
    forecast_versions: Array<{
      version_code: string
      version_name: string
      fiscal_year: number
      forecast_month: number
      version_type: string
      status: string
      record_count: number
    }>
    etl_batches: Array<{
      batch_id: number | string
      batch_type: string
      status: string
      triggered_by: string
      batch_count: number
      records_processed: number
      records_updated: number
    }>
  }
  confidence: ConfidenceAssessment
  grounding_verified: boolean
}

function buildQueryString(params?: Record<string, string | number | boolean | undefined>): string {
  if (!params) return ''
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.append(key, String(value))
    }
  })
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

async function fetchApi<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${endpoint}`, {
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
    ...options,
  })

  if (!response.ok) {
    const rawText = await response.text().catch(() => '')
    let detail = ''
    try {
      const parsed = rawText ? JSON.parse(rawText) : null
      detail = parsed?.detail || parsed?.error || ''
    } catch {
      detail = rawText.slice(0, 180)
    }
    throw new Error(detail || `API error: ${response.status} ${response.statusText}`.trim())
  }

  return response.json()
}

function queryTemplate(template: string, params?: Record<string, any>) {
  const safeParams = params || {}
  return fetchApi<CubeJSQueryResponse>('/query/template', {
    method: 'POST',
    body: JSON.stringify({
      template,
      params: safeParams,
    }),
  })
}

export const api = {
  health: () => fetchApi<{ status: string; cubejs_connected: boolean; ai_configured?: boolean }>('/health'),

  listCubes: () => fetchApi<string[]>('/cubes'),

  getCubeMetadata: (cubeName: string) => fetchApi<any>(`/cubes/${cubeName}/metadata`),

  queryTemplate,

  listTemplates: () =>
    fetchApi<{ templates: Array<{ name: string; description: string; params: Record<string, any> }> }>('/query/templates'),

  analyzeVarianceDrivers: (params?: {
    cube?: string
    dimensions?: string[]
    top_n?: number
    business_line?: string
    country?: string
  }) =>
    fetchApi<VarianceDriversResponse>('/analysis/variance-drivers', {
      method: 'POST',
      body: JSON.stringify(params || {}),
    }),

  getTopVarianceDrivers: (params?: {
    cube?: string
    dimension?: string
    top_n?: number
  }) =>
    fetchApi<{ positive: VarianceDriver[]; negative: VarianceDriver[] }>(
      `/analysis/variance-drivers/top${buildQueryString(params)}`
    ),

  analyzeBusinessLine: (params?: { cube?: string; business_line?: string }) =>
    fetchApi<any[]>(`/analysis/business-line${buildQueryString(params)}`),

  analyzeGeography: (params?: { cube?: string }) =>
    fetchApi<any[]>(`/analysis/geography${buildQueryString(params)}`),

  getEnterpriseOverview: (params?: { dimension?: string; fiscal_year?: number }) =>
    fetchApi<EnterpriseOverviewResponse>(`/analysis/enterprise/overview${buildQueryString(params)}`),

  getInsights: (refresh = false) =>
    fetchApi<AIInsightsResponse>(`/analysis/insights${buildQueryString({ refresh, use_ai: false })}`),

  refreshCubes: (cubes?: string[]) =>
    fetchApi<{ results: Record<string, { status: string; message?: string; error?: string }> }>('/analysis/refresh-cubes', {
      method: 'POST',
      body: JSON.stringify({ cubes }),
    }),

  naturalLanguageQuery: (question: string, cube?: string, clarificationAnswer?: string) =>
    fetchApi<CubeJSQueryResponse>('/query/natural-language', {
      method: 'POST',
      body: JSON.stringify({
        question,
        cube,
        context: {
          dashboard_agent: true,
          ...(clarificationAnswer ? { clarification_answer: clarificationAnswer } : {}),
        },
      }),
      signal: AbortSignal.timeout(125_000),
    }),

  suggestQuestions: (q: string, limit = 8, useLlm = false) =>
    fetchApi<{
      query: string
      total_indexed: number
      llm_refined: boolean
      suggestions: Array<{
        id: string
        question: string
        family: string
        cubes: string[]
        measures: string[]
        score: number
        match_type: string
      }>
    }>(`/rag/questions/suggest${buildQueryString({ q, limit, use_llm: useLlm })}`),

  getSearchWordCombinations: (limit = 120) =>
    fetchApi<{
      total_indexed: number
      total_combinations: number
      combinations: Array<{
        keywords: string
        family: string
        cubes: string[]
        question_count: number
      }>
    }>(`/rag/search-words${buildQueryString({ limit })}`),

  simulate: (params: SimulationParams) =>
    fetchApi<SimulationResponse>('/simulate', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  getTimeSeries: (params?: {
    granularity?: TimeGranularity
    business_line?: string
    country?: string
    fiscal_year?: number
  }) =>
    fetchApi<TimeSeriesResponse>(`/analysis/timeseries${buildQueryString(params)}`),

  getBalanceSheet: (params?: {
    granularity?: TimeGranularity
    business_line?: string
    country?: string
    fiscal_year?: number
  }) =>
    fetchApi<BalanceSheetResponse>(`/analysis/balance-sheet${buildQueryString(params)}`),

  drillDown: (params: DrillDownParams) => {
    const { title: _title, ...payload } = params
    return fetchApi<DrillDownResponse>('/analysis/drilldown', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  getLLMConfig: () => fetchApi<LLMConfigSummary>('/llm/config'),

  updateLLMConfig: (payload: LLMConfigUpdate) =>
    fetchApi<LLMConfigSummary>('/llm/config', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  queries: {
    executiveSummary: (cube = 'Variance') =>
      queryTemplate('executive_summary', { cube }),

    varianceWaterfall: (cube = 'Variance') =>
      queryTemplate('variance_waterfall', { cube }),

    topCustomersByVariance: (cube = 'Variance', top_n = 20) =>
      queryTemplate('top_customers_by_variance', { cube, top_n }),

    geographicVariance: (cube = 'Variance') =>
      queryTemplate('geographic_variance', { cube }),

    trendAnalysis: (cube = 'Variance', business_line = 'All') =>
      queryTemplate('trend_analysis', { cube, business_line }),

    policyDrillThrough: (
      cube = 'Variance',
      policy_number?: string,
      business_line?: string,
      status?: string,
      limit = 50
    ) =>
      queryTemplate('policy_drill_through', {
        cube,
        ...(policy_number ? { policy_number } : {}),
        ...(business_line && business_line !== 'All' ? { business_line } : {}),
        ...(status && status !== 'All' ? { status } : {}),
        limit,
      }),

    varianceBridgeByDimension: (cube = 'Variance', dimension = 'BusinessLine') =>
      queryTemplate('variance_bridge_by_dimension', { cube, dimension }),

    forecastAccuracy: (cube = 'Variance') =>
      queryTemplate('forecast_accuracy', { cube }),

    enterpriseRevenueComponents: (cube = 'Variance', dimension = 'BusinessLine') =>
      queryTemplate('enterprise_revenue_components', { cube, dimension }),

    budgetBuildupBridge: (dimension = 'BusinessLine') =>
      queryTemplate('budget_buildup_bridge', { dimension }),
  },
}

export default api
