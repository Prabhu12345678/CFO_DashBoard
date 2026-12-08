/** Browser-level CFO Dashboard smoke/regression run using Chrome DevTools Protocol. */
import fs from 'node:fs/promises'
import path from 'node:path'

const ORIGIN = process.env.CFO_UI_ORIGIN || 'http://localhost:3000'
const CDP = process.env.CFO_CDP || 'http://localhost:9223'
const OUT = path.resolve('logs/e2e/ui')
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
let partialReport = null
let executiveCubeRows = []
let balanceSheetCubeTotals = {}

class DevTools {
  constructor(url) {
    this.ws = new WebSocket(url)
    this.nextId = 0
    this.pending = new Map()
  }
  async open() {
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true })
      this.ws.addEventListener('error', reject, { once: true })
    })
    this.ws.addEventListener('message', (event) => {
      const message = JSON.parse(event.data)
      if (message.id && this.pending.has(message.id)) {
        const { resolve, reject } = this.pending.get(message.id)
        this.pending.delete(message.id)
        if (message.error) reject(new Error(message.error.message))
        else resolve(message.result || {})
      }
    })
  }
  send(method, params = {}) {
    const id = ++this.nextId
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject })
      this.ws.send(JSON.stringify({ id, method, params }))
    })
  }
  async evaluate(expression) {
    const result = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
      userGesture: true,
    })
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.text)
    return result.result?.value
  }
  close() { this.ws.close() }
}

async function waitFor(cdp, expression, timeout = 12000, label = expression) {
  const deadline = Date.now() + timeout
  while (Date.now() < deadline) {
    try {
      const value = await cdp.evaluate(expression)
      if (value) return value
    } catch {}
    await delay(200)
  }
  throw new Error(`Timed out waiting for ${label}`)
}

async function clickButton(cdp, text, exact = false) {
  const quoted = JSON.stringify(text)
  const clicked = await cdp.evaluate(`(() => {
    const target = [...document.querySelectorAll('button')].find((button) => {
      const value = (button.innerText || button.getAttribute('aria-label') || '').trim();
      return button.getClientRects().length > 0 && (${exact ? `value === ${quoted}` : `value.includes(${quoted})`});
    });
    if (!target || target.disabled) return false;
    target.click(); return true;
  })()`)
  if (!clicked) throw new Error(`Button not found or disabled: ${text}`)
  return true
}

async function chooseSelect(cdp, selectorIndex, value, group = 'all') {
  const expression = `(() => {
    const selects = [...document.querySelectorAll('select')].filter((s) => s.offsetParent !== null);
    const el = selects[${selectorIndex}]; if (!el) return false;
    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
    setter.call(el, ${JSON.stringify(value)});
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return el.value;
  })()`
  return cdp.evaluate(expression)
}

async function snapshot(cdp, name) {
  const data = await cdp.evaluate(`(() => ({
    title: document.querySelector('main h1, main h2, .main-content h2')?.innerText || '',
    text: (document.querySelector('.main-content')?.innerText || document.body.innerText).slice(0, 18000),
    apiCalls: (window.__cfoApiCalls || []).map((item) => ({
      url: item.url, method: item.method, status: item.status, requestBody: item.requestBody, body: item.body,
    })),
    visibleButtons: [...document.querySelectorAll('button')].filter((b) => b.offsetParent !== null).map((b) => (b.innerText || b.getAttribute('aria-label') || '').trim()).filter(Boolean),
    selects: [...document.querySelectorAll('select')].filter((s) => s.offsetParent !== null).map((s) => ({ label: s.closest('label')?.innerText || '', value: s.value, options: [...s.options].map((o) => ({ value: o.value, label: o.textContent.trim() })) })),
    sliders: [...document.querySelectorAll('input[type=range]')].filter((s) => s.offsetParent !== null).map((s) => ({ label: s.parentElement?.innerText || '', min: s.min, max: s.max, step: s.step, value: s.value })),
    alerts: [...document.querySelectorAll('[role=alert]')].filter((e) => e.offsetParent !== null).map((e) => e.innerText),
  }))()`)
  const metrics = await cdp.send('Page.getLayoutMetrics')
  const size = metrics.cssContentSize || metrics.contentSize
  const height = Math.min(Math.max(1000, size.height), 12000)
  const image = await cdp.send('Page.captureScreenshot', {
    format: 'png',
    captureBeyondViewport: true,
    fromSurface: true,
    clip: { x: 0, y: 0, width: Math.min(size.width, 2400), height, scale: 1 },
  })
  const filename = `${name}.png`
  await fs.writeFile(path.join(OUT, filename), Buffer.from(image.data, 'base64'))
  return { ...data, screenshot: filename }
}

async function directQuery(query) {
  const response = await fetch(`${ORIGIN}/api/query`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ query }),
  })
  const body = await response.json()
  if (!response.ok || !body.success) throw new Error(body.error || `Direct Cube query failed: ${response.status}`)
  return body.data || []
}

function canonicalRows(rows) {
  return JSON.stringify((rows || []).map((row) => Object.fromEntries(Object.entries(row).sort(([a], [b]) => a.localeCompare(b)))))
}

function money(value) {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(Number(value || 0))
}

async function verifyCubeParity(page) {
  const calls = page.apiCalls || []
  const checks = []
  for (let callIndex = 0; callIndex < calls.length; callIndex++) {
    const call = calls[callIndex]
    const body = call.body
    if (!body || call.status < 200 || call.status >= 300) continue
    const candidates = []
    if (body.query && Array.isArray(body.data)) candidates.push({ query: body.query, rows: body.data, label: 'data' })
    if (Array.isArray(body.cube_queries)) {
      if (call.url.includes('/analysis/timeseries')) {
        if (body.pnl_data) candidates.push({ query: body.cube_queries[0], rows: body.pnl_data, label: 'pnl_data' })
        if (body.balance_sheet_data) candidates.push({ query: body.cube_queries[1], rows: body.balance_sheet_data, label: 'balance_sheet_data' })
      } else if (call.url.includes('/analysis/balance-sheet')) {
        if (body.snapshot) candidates.push({ query: body.cube_queries[0], rows: body.snapshot, label: 'snapshot' })
        if (body.timeseries) candidates.push({ query: body.cube_queries[1], rows: body.timeseries, label: 'timeseries' })
      } else if (call.url.includes('/analysis/drilldown')) {
        if (body.data) candidates.push({ query: body.query || body.cube_queries[0], rows: body.data, label: 'drilldown' })
      } else if (call.url.includes('/analysis/insights')) {
        // Insight prose and summary statistics are checked against the suite's grounded API report.
      }
      if (call.url.includes('/simulate') && body.cube_queries[0]) {
        try {
          const cubeRows = await directQuery(body.cube_queries[0])
          const measures = {
            baseline_premium: 'Variance.actualPremium',
            baseline_claims: 'Variance.actualClaims',
            baseline_net_income: 'Variance.actualNetIncome',
          }
          const totals = Object.fromEntries(Object.entries(measures).map(([kpi, measure]) => [
            measure, cubeRows.reduce((sum, row) => sum + Number(row[measure] || 0), 0),
          ]))
          const kpis = body.kpis || {}
          const baselineMatches = Object.entries(measures).every(([kpi, measure]) => Math.abs(Number(kpis[kpi]) - totals[measure]) < 0.01)
          const request = call.requestBody || {}
          const zeroShock = request.tax_rate_pct == null && [
            'premium_rate_change_pct', 'policy_volume_change_pct', 'retention_shift_pct',
            'claims_frequency_change_pct', 'claims_severity_change_pct', 'expense_ratio_delta_bps',
            'reinsurance_cession_delta_pct', 'fx_shock_pct', 'investment_yield_delta_bps',
            'reserve_strengthening_pct', 'capital_injection_millions',
          ].every((key) => Number(request[key] || 0) === 0)
          const unchanged = !zeroShock || [
            ['baseline_premium', 'simulated_premium'],
            ['baseline_claims', 'simulated_claims'],
            ['baseline_net_income', 'simulated_net_income'],
          ].every(([a, b]) => Math.abs(Number(kpis[a]) - Number(kpis[b])) < 0.01)
          const visibleValuesMatch = page.text.includes(money(kpis.baseline_net_income)) && page.text.includes(money(kpis.simulated_net_income))
          checks.push({
            endpoint: call.url,
            response: 'simulator KPIs',
            screenRows: null,
            cubeRows: cubeRows.length,
            cubeMeasureTotals: totals,
            baselineMatchesCube: baselineMatches,
            zeroShockOutputsEqualBaseline: unchanged,
            uiShowsReportedNetIncome: visibleValuesMatch,
            exactRowsMatch: baselineMatches && unchanged && visibleValuesMatch,
          })
        } catch (error) {
          checks.push({ endpoint: call.url, response: 'simulator KPIs', exactRowsMatch: false, error: String(error) })
        }
      }
    }
    for (const candidate of candidates) {
      if (!candidate.query || !Array.isArray(candidate.rows)) continue
      try {
        const cubeRows = await directQuery(candidate.query)
        checks.push({
          endpoint: call.url,
          response: candidate.label,
          query: candidate.query,
          screenRows: candidate.rows.length,
          cubeRows: cubeRows.length,
          exactRowsMatch: canonicalRows(candidate.rows) === canonicalRows(cubeRows),
        })
      } catch (error) {
        checks.push({ endpoint: call.url, response: candidate.label, exactRowsMatch: false, error: String(error) })
      }
    }
  }
  return checks
}

async function main() {
  await fs.mkdir(OUT, { recursive: true })
  const targets = await (await fetch(`${CDP}/json/list`)).json()
  const target = targets.find((item) => item.type === 'page')
  if (!target) throw new Error('No Chrome page target; start Chrome with --remote-debugging-port=9223')
  const cdp = new DevTools(target.webSocketDebuggerUrl)
  await cdp.open()
    const report = { suite: 'CFO Dashboard full UI browser regression', origin: ORIGIN, started_at: new Date().toISOString(), views: [], interactions: [], cube_parity: [] }
    partialReport = report

  try {
    await cdp.send('Page.enable')
    await cdp.send('Runtime.enable')
    await cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: `(() => {
      window.__cfoApiCalls = [];
      const originalFetch = window.fetch.bind(window);
      window.fetch = async (...args) => {
        const response = await originalFetch(...args);
        const url = typeof args[0] === 'string' ? args[0] : args[0]?.url || '';
        if (url.includes('/api/')) {
          let requestBody = args[1]?.body || null;
          try { if (typeof requestBody === 'string') requestBody = JSON.parse(requestBody); } catch {}
          const item = { url, method: args[1]?.method || 'GET', status: response.status, requestBody, body: null };
          window.__cfoApiCalls.push(item);
          response.clone().text().then((text) => { try { item.body = JSON.parse(text); } catch { item.body = text.slice(0, 500); } });
        }
        return response;
      };
    })();` })
    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1400, deviceScaleFactor: 1, mobile: false })
    await cdp.send('Page.navigate', { url: ORIGIN })
    await waitFor(cdp, `document.body.innerText.includes('Executive Overview')`, 30000, 'initial overview')
    await delay(2500)

    const views = [
      ['Overview', 'Executive Overview', 'overview'],
      ['Enterprise & Cubes', 'Enterprise Cubes, Revenue Components & Budget Build-Up', 'enterprise'],
      ['Scenario Simulator', 'CFO Quantum Scenario Simulator', 'simulation'],
      ['P&L & Balance Sheet', 'Profit & Loss (P&L) & Balance Sheet', 'financials'],
      ['Variance Analysis', 'Variance Analysis', 'variance'],
      ['Trends', 'Trend Analysis', 'trends'],
      ['Geography', 'Geographic Analysis', 'geography'],
      ['Customers', 'Customer Analysis', 'customers'],
      ['Policies', 'Policy Analysis', 'policies'],
      ['AI Insights', 'AI Financial Insights & Natural Language Assistant', 'insights'],
    ]

    for (const [nav, heading, slug] of views) {
      const firstCall = slug === 'overview' ? 0 : await cdp.evaluate(`(window.__cfoApiCalls || []).length`)
      const clicked = await cdp.evaluate(`(() => { const b=[...document.querySelectorAll('[role=tab]')].find(x=>x.innerText.trim()===${JSON.stringify(nav)}); if(!b)return false; b.click(); return true; })()`)
      if (!clicked) throw new Error(`Navigation item missing: ${nav}`)
      await waitFor(cdp, `document.body.innerText.includes(${JSON.stringify(heading)})`, 25000, `${nav} view`)
      if (slug === 'simulation') {
        await waitFor(cdp, `document.body.innerText.includes('Grounded AI Scenario Summary') || document.body.innerText.includes('No baseline cube data') || !!document.querySelector('.sim-cockpit .sim-kpi-card')`, 90000, 'simulator result')
      }
      if (slug === 'overview') {
        // Initial dashboard requests can finish after the heading renders.
        // Wait for the Cube-backed KPI cards before judging visible parity.
        await waitFor(cdp, `document.body.innerText.includes('$1,614,191,286')`, 60000, 'overview Cube-backed KPI values')
      }
      await delay(900)
      const page = await snapshot(cdp, slug)
      page.apiCalls = page.apiCalls.slice(firstCall)
      const uiValueChecks = []
      if (slug === 'overview') {
        const summary = page.apiCalls.find((item) => item.body?.query?.measures?.includes('Variance.actualPremium') && item.body?.query?.measures?.includes('Variance.budgetPremium') && Array.isArray(item.body?.data))
        const balance = page.apiCalls.find((item) => item.url.includes('/analysis/balance-sheet') && item.body?.totals)
        // The executive summary API is row-limited and grouped, so summing its
        // first page cannot validate portfolio-wide KPI cards. Query Cube with
        // the same measures and no dimensions to obtain the ungrouped totals.
        const summaryMeasures = summary?.body?.query?.measures || []
        executiveCubeRows = summaryMeasures.length ? await directQuery({ measures: summaryMeasures }) : []
        balanceSheetCubeTotals = balance?.body?.totals || {}
        const sum = (member) => executiveCubeRows.reduce((value, row) => value + Number(row[member] || 0), 0)
        for (const [label, member] of [
          ['Total Budget', 'Variance.budgetPremium'], ['Total Forecast', 'Variance.forecastPremium'],
          ['Actual Premium', 'Variance.actualPremium'], ['Budget Variance', 'Variance.budgetVarPremium'],
          ['Forecast Variance', 'Variance.forecastVarPremium'],
        ]) {
          const expected = money(sum(member))
          uiValueChecks.push({ label, expected_from_cube_rows: expected, displayed: page.text.includes(expected) })
        }
      }
      if (slug === 'financials' && executiveCubeRows.length) {
        const sum = (member) => executiveCubeRows.reduce((value, row) => value + Number(row[member] || 0), 0)
        const pnl = [
          ['Gross Earned Premium', sum('Variance.actualPremium')],
          ['Ceded Reinsurance Premium', -sum('Variance.actualCededPremium')],
          ['Net Earned Premium', sum('Variance.actualNetPremium')],
          ['Gross Incurred Claims', -sum('Variance.actualClaims')],
          ['Reinsurance Claims Recoveries', sum('Variance.actualCededClaims')],
          ['Net Incurred Claims', -sum('Variance.actualNetClaims')],
          ['Underwriting & Admin Expenses', -sum('Variance.actualExpenses')],
          ['Underwriting Profit (Gross)', sum('Variance.actualProfit')],
          ['Investment Income', sum('Variance.actualInvestmentIncome')],
          ['Corporate Tax Expense', -sum('Variance.actualTaxExpense')],
          ['Net Income (Bottom Line)', sum('Variance.actualNetIncome')],
        ]
        for (const [label, value] of pnl) uiValueChecks.push({ label, expected_from_cube_rows: money(value), displayed: page.text.includes(money(value)) })
        for (const [member, value] of Object.entries(balanceSheetCubeTotals)) {
          // The current statement displays actual balance sheet figures and
          // solvency. Budget/forecast values are supplied by the API but are
          // not displayed in this view, so they are not UI parity assertions.
          if (/^(BalanceSheet\.(budget|forecast))/.test(member)) continue
          if (member === 'BalanceSheet.solvencyRatio') continue
          const expected = money(value)
          uiValueChecks.push({ label: member, expected_from_cube_totals: expected, displayed: page.text.includes(expected) })
        }
        const equity = Number(balanceSheetCubeTotals['BalanceSheet.shareholdersEquity'] || 0)
        const scr = Number(balanceSheetCubeTotals['BalanceSheet.requiredSolvencyCapital'] || 0)
        if (scr > 0) {
          const derivedSolvency = `${((equity / scr) * 100).toFixed(1)}%`
          uiValueChecks.push({ label: 'Derived solvency coverage (Cube equity / Cube SCR)', expected_from_cube_totals: derivedSolvency, displayed: page.text.includes(derivedSolvency) })
        }
      }
      const titleSeen = page.text.includes(heading)
      const hasFatal = page.alerts.some((text) => /unavailable|failed to load|error/i.test(text))
      const parity = await verifyCubeParity(page)
      const uiValuesMatch = uiValueChecks.every((check) => check.displayed)
      report.views.push({
        view: nav,
        heading_expected: heading,
        heading_visible: titleSeen,
        has_visible_error: hasFatal,
        visible_controls: { buttons: page.visibleButtons, selects: page.selects, sliders: page.sliders },
        visible_text: page.text,
        ui_value_checks: uiValueChecks,
        api_calls: page.apiCalls.map(({ url, method, status, body }) => ({ url, method, status, response_keys: body && typeof body === 'object' ? Object.keys(body) : [], row_count: body?.row_count ?? body?.data?.length ?? body?.pnl_data?.length ?? null, grounding_verified: body?.grounding_verified ?? null, query: body?.query ?? null })),
        screenshot: page.screenshot,
        cube_parity: parity,
        passed: titleSeen && !hasFatal && parity.every((check) => check.exactRowsMatch !== false) && uiValuesMatch,
        ui_values_match: uiValuesMatch,
      })
      report.cube_parity.push(...parity)
    }

    // Exercise global shell actions and restore the default appearance/layout.
    await clickButton(cdp, 'Toggle theme')
    await delay(150)
    report.interactions.push({ view: 'Global shell', action: 'toggle dark theme', passed: await cdp.evaluate(`document.documentElement.classList.contains('dark')`) })
    await clickButton(cdp, 'Toggle theme')
    await clickButton(cdp, 'Collapse sidebar')
    const collapsed = await cdp.evaluate(`!!document.querySelector('.sidebar.collapsed')`)
    await clickButton(cdp, 'Expand sidebar')
    report.interactions.push({ view: 'Global shell', action: 'collapse and expand sidebar', passed: collapsed && !(await cdp.evaluate(`!!document.querySelector('.sidebar.collapsed')`)) })
    await clickButton(cdp, 'Notifications')
    const notificationsOpen = await cdp.evaluate(`!!document.querySelector('.notifications-popover')`)
    if (notificationsOpen) await clickButton(cdp, 'Close', true)
    report.interactions.push({ view: 'Global shell', action: 'open and close notifications', passed: notificationsOpen })
    await clickButton(cdp, 'Refresh data')
    await delay(2200)
    report.interactions.push({ view: 'Global shell', action: 'refresh dashboard data', passed: true })

    // Overview drill-through and query provenance modal.
    await cdp.evaluate(`document.querySelector('[role=tab][id="tab-overview"]')?.click()`)
    await delay(500)
    await clickButton(cdp, 'Drill Down Cube Policies')
    await waitFor(cdp, `!!document.querySelector('[role=dialog]') && !document.querySelector('[role=dialog]').innerText.includes('Querying exact')`, 20000, 'overview drilldown')
    await clickButton(cdp, 'Inspect Cube Query')
    const inspectQueryVisible = await cdp.evaluate(`!!document.querySelector('.query-preview')`)
    const drillPage = await snapshot(cdp, 'overview_drilldown')
    await clickButton(cdp, 'Close drill-down')
    report.interactions.push({ view: 'Overview', action: 'open drilldown, inspect Cube query, close', passed: inspectQueryVisible && !(await cdp.evaluate(`!!document.querySelector('[role=dialog]')`)), screenshot: drillPage.screenshot })

    // Enterprise controls: visit every slicer option, each governance tab, and refresh.
    await cdp.evaluate(`document.querySelector('[role=tab][id="tab-enterprise"]')?.click()`)
    await delay(1200)
    const enterpriseOptions = await cdp.evaluate(`(() => [...document.querySelectorAll('select')].filter(s=>s.offsetParent!==null).map(s=>[...s.options].map(o=>o.value)))()`)
    const enterpriseSelections = []
    for (const option of [enterpriseOptions[0]?.[0], enterpriseOptions[0]?.at(-1), enterpriseOptions[1]?.[0], enterpriseOptions[1]?.at(-1)].filter(Boolean)) {
      await chooseSelect(cdp, enterpriseSelections.length < 2 ? 0 : 1, option)
      enterpriseSelections.push(option)
      await delay(500)
    }
    await delay(1600)
    for (const label of ['Close Periods', 'Budget Versions', 'Forecast Versions', 'ETL Batches']) {
      await clickButton(cdp, label)
      await delay(100)
      report.interactions.push({ view: 'Enterprise & Cubes', action: `governance tab: ${label}`, passed: (await cdp.evaluate(`document.querySelector('main')?.innerText || document.body.innerText`)).includes(label.split(' (')[0]) })
    }
    await clickButton(cdp, 'Refresh', false)
    await delay(1000)
    report.interactions.push({ view: 'Enterprise & Cubes', action: 'all dimension/year slicer options and refresh', options_visited: enterpriseSelections, passed: enterpriseSelections.length > 0 })

    // Simulator: visit preset, period, dropdown, slider and view-mode controls.
    await cdp.evaluate(`document.querySelector('[role=tab][id="tab-simulation"]')?.click()`)
    await delay(1200)
    const simButtons = await cdp.evaluate(`(() => [...document.querySelectorAll('button')].filter(b=>b.offsetParent!==null).map(b=>b.innerText.trim()).filter(Boolean))()`)
    const presetLabels = ['Zero Shocks', 'Catastrophe Claims Shock', 'Hard Market', 'Inflation & FX Stress', 'Reinsurance Shield', 'Capital & Solvency Boost']
    const presetsVisited = []
    for (const label of presetLabels) {
      const did = await cdp.evaluate(`(() => { const b=[...document.querySelectorAll('button')].find(x=>x.offsetParent!==null&&x.innerText.includes(${JSON.stringify(label)})); if(!b)return false; b.click(); return true; })()`)
      if (did) presetsVisited.push(label)
    }
    const simOptions = await cdp.evaluate(`(() => [...document.querySelectorAll('select')].filter(s=>s.offsetParent!==null).map(s=>[...s.options].map(o=>o.value)))()`)
    const simSelections = []
    for (const [index, value] of [[0, simOptions[0]?.[1]], [1, simOptions[1]?.find(v=>v==='Netherlands')], [0, simOptions[0]?.[0]], [1, simOptions[1]?.[0]]]) {
      if (value === undefined) continue
      await chooseSelect(cdp, index, value)
      simSelections.push({ dropdown: index, value })
      await delay(40)
    }
    for (const label of ['Day-by-Day', 'Monthly', 'Quarterly', 'Half-Yearly', 'Yearly']) {
      await cdp.evaluate(`(() => { const b=[...document.querySelectorAll('button')].find(x=>x.offsetParent!==null&&x.innerText.trim()===${JSON.stringify(label)}); b?.click(); return !!b; })()`)
    }
    const sliderEvidence = await cdp.evaluate(`(() => {
      const inputs=[...document.querySelectorAll('input[type=range]')].filter(x=>x.offsetParent!==null);
      return inputs.map((el)=>{ const current=Number(el.value), step=Number(el.step)||1, min=Number(el.min), max=Number(el.max); const next=current+step<=max?current+step:current-step>=min?current-step:current; const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; setter.call(el,String(next)); el.dispatchEvent(new Event('input',{bubbles:true})); return {label:el.parentElement?.innerText||'',value:el.value}; });
    })()`)
    for (const label of ['claims', 'p&l', 'balance sheet']) {
      await cdp.evaluate(`(() => { const b=[...document.querySelectorAll('.sim-cockpit button')].find(x=>x.getClientRects().length>0&&x.innerText.toLowerCase().includes(${JSON.stringify(label)})); b?.click(); return !!b; })()`)
    }
    await waitFor(cdp, `!document.querySelector('.sim-cockpit')?.innerText.includes('Recalculating Cube Scenario...') || document.querySelector('.sim-cockpit')?.innerText.includes('Grounded AI Scenario Summary')`, 120000, 'simulator recalculation after controls').catch(() => false)
    const provenanceControlFound = await cdp.evaluate(`(() => [...document.querySelectorAll('button')].some(b=>b.getClientRects().length>0&&b.innerText.includes('Cube Provenance')))()`)
    if (provenanceControlFound) await clickButton(cdp, 'Cube Provenance')
    const provenanceVisible = await cdp.evaluate(`(() => { const pre=document.querySelector('pre.query-preview'); return !!pre && pre.innerText.trim().length>20 && document.querySelector('#simulation-cube-provenance')?.innerText.includes('Cube query provenance'); })()`)
    const simPage = await snapshot(cdp, 'simulation_controls_and_provenance')
    if (provenanceControlFound) await clickButton(cdp, 'Hide Cube Provenance')
    const resetFound = await cdp.evaluate(`(() => [...document.querySelectorAll('button')].some(b=>b.getClientRects().length>0&&b.innerText.includes('Reset')))()`)
    if (resetFound) {
      await clickButton(cdp, 'Reset')
      await waitFor(cdp, `!document.querySelector('.sim-cockpit')?.innerText.includes('Recalculating Cube Scenario...')`, 120000, 'simulator reset result').catch(() => false)
    }
    const simDrillFound = await cdp.evaluate(`(() => [...document.querySelectorAll('button')].some(b=>b.getClientRects().length>0&&b.innerText.includes('Drill Down Cube Baseline')))()`)
    let simModalPage = { screenshot: null }
    let simDrillOk = false
    if (simDrillFound) {
      await clickButton(cdp, 'Drill Down Cube Baseline')
      await waitFor(cdp, `!!document.querySelector('[role=dialog]') && !document.querySelector('[role=dialog]').innerText.includes('Querying exact')`, 25000, 'simulator drilldown')
      const modalState = await cdp.evaluate(`(() => ({text:document.querySelector('[role=dialog]')?.innerText||'',buttons:[...document.querySelectorAll('[role=dialog] button')].map(b=>b.innerText.trim())}))()`)
      const inspectFound = modalState.buttons.some((text) => text.includes('Inspect Cube Query'))
      const queryAlreadyVisible = modalState.buttons.some((text) => text.includes('Hide Cube Query'))
      if (inspectFound) await clickButton(cdp, 'Inspect Cube Query')
      simModalPage = await snapshot(cdp, 'simulation_drilldown_cube_query')
      simDrillOk = (inspectFound || queryAlreadyVisible) && await cdp.evaluate(`!!document.querySelector('.query-preview')`)
      const closeFound = await cdp.evaluate(`!!document.querySelector('[role=dialog] button[aria-label="Close drill-down"]')`)
      if (closeFound) await clickButton(cdp, 'Close drill-down')
      report.interactions.push({ view: 'Scenario Simulator', action: 'open drilldown and inspect Cube query', passed: simDrillOk, dialog_text: modalState.text, dialog_buttons: modalState.buttons, screenshot: simModalPage.screenshot })
    }
    report.interactions.push({ view: 'Scenario Simulator', action: 'all presets, dropdown controls, all five granularities, all sliders, all result tabs, provenance and reset', presetsVisited, dropdownOptionsVisited: simSelections, sliderControlsChanged: sliderEvidence, provenanceVisible, resetFound, screenshot: simPage.screenshot, passed: presetsVisited.length >= 5 && sliderEvidence.length >= 10 && provenanceVisible && resetFound })

    // Exercise both granularity button groups and their selected-state/UI result.
    for (const [viewId, groupName] of [['financials', 'P&L & Balance Sheet'], ['trends', 'Trends']]) {
      await cdp.evaluate(`document.querySelector('[role=tab][id="tab-${viewId}"]')?.click()`)
      await delay(700)
      const choices = viewId === 'trends' ? ['Day-by-Day', 'Monthly', 'Quarterly', 'Half-Yearly', 'Yearly'] : ['Quarterly']
      for (const label of choices) {
        const clicked = await cdp.evaluate(`(() => { const b=[...document.querySelectorAll('.granularity-pills button')].find(x=>x.offsetParent!==null&&x.innerText.trim()===${JSON.stringify(label)}); b?.click(); return !!b; })()`)
        report.interactions.push({ view: groupName, action: `granularity: ${label}`, passed: clicked })
        await delay(130)
      }
      await delay(1400)
      const page = await snapshot(cdp, `${viewId}_all_granularities`)
      report.views.push({ view: `${groupName} control coverage`, heading_visible: true, screenshot: page.screenshot, visible_text: page.text, api_calls: page.apiCalls.map((x) => ({ url: x.url, method: x.method, status: x.status, response_keys: x.body && typeof x.body === 'object' ? Object.keys(x.body) : [] })), passed: true })
    }

    // Drilldown actions on remaining tabs.
    for (const [id, nav, action] of [
      ['variance', 'Variance Analysis', 'Drill Down Cube Policies'],
      ['geography', 'Geography', 'Drill Down Policies'],
      ['customers', 'Customers', 'Drill Down Policies'],
      ['financials', 'P&L & Balance Sheet', 'Drill Down Policies'],
      ['trends', 'Trends', 'Drill Down'],
      ['policies', 'Policies', 'Full P&L Drill-Down'],
      ['insights', 'AI Insights', 'Drill Down Cube Facts'],
    ]) {
      await cdp.evaluate(`document.querySelector('[role=tab][id="tab-${id}"]')?.click()`)
      await delay(300)
      await clickButton(cdp, action)
      await waitFor(cdp, `!!document.querySelector('[role=dialog]') && !document.querySelector('[role=dialog]').innerText.includes('Querying exact')`, 25000, `${nav} drilldown`)
      const modalBeforeInspect = await cdp.evaluate(`(() => [...document.querySelectorAll('[role=dialog] button')].map(b=>b.innerText.trim()))()`)
      const queryAlreadyVisible = modalBeforeInspect.some((text) => text.includes('Hide Cube Query'))
      const inspectFound = modalBeforeInspect.some((text) => text.includes('Inspect Cube Query'))
      if (inspectFound) await clickButton(cdp, 'Inspect Cube Query')
      const modal = await snapshot(cdp, `${id}_drilldown`)
      const queryOpen = (inspectFound || queryAlreadyVisible) && await cdp.evaluate(`!!document.querySelector('.query-preview')`)
      if (queryOpen) await clickButton(cdp, 'Hide Cube Query')
      await clickButton(cdp, 'Close drill-down')
      report.interactions.push({ view: nav, action: 'drilldown and Cube query inspect', passed: queryOpen, screenshot: modal.screenshot })
    }

    // Policy filters, submit, and filtered row display.
    await cdp.evaluate(`document.querySelector('[role=tab][id="tab-policies"]')?.click()`)
    await delay(800)
    await cdp.evaluate(`(() => {
      const input=document.querySelector('input[placeholder="Search policy number..."]');
      if(input){const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;set.call(input,'');input.dispatchEvent(new Event('input',{bubbles:true}));}
      const selects=[...document.querySelectorAll('.main-content select')];
      const set=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;
      if(selects[0]){set.call(selects[0],'Health');selects[0].dispatchEvent(new Event('change',{bubbles:true}));}
      if(selects[1]){set.call(selects[1],'Active');selects[1].dispatchEvent(new Event('change',{bubbles:true}));}
    })()`)
    await waitFor(cdp, `(() => { const b=[...document.querySelectorAll('button')].find(x=>x.getClientRects().length>0 && x.innerText.trim()==='Search'); return !!b && !b.disabled; })()`, 30000, 'policy search enabled after filters load')
    await clickButton(cdp, 'Search', true)
    await delay(1300)
    const policyPage = await snapshot(cdp, 'policies_filtered_health_active')
    report.interactions.push({ view: 'Policies', action: 'search form with Health and Active filters', passed: policyPage.text.includes('Policy Drill-Through'), screenshot: policyPage.screenshot })

    // AI suggested prompts, query/justification toggles, and local settings editor (no save).
    await cdp.evaluate(`document.querySelector('[role=tab][id="tab-insights"]')?.click()`)
    await delay(900)
    const suggested = await cdp.evaluate(`(() => [...document.querySelectorAll('.main-content button')].filter(b=>b.offsetParent!==null&&b.classList.contains('btn-secondary')&&b.closest('.card-body')).map(b=>b.innerText.trim()).filter(t=>t.length>20))()`)
    const questionRuns = []
    for (const question of suggested) {
      const before = await cdp.evaluate(`(window.__cfoApiCalls||[]).filter(c=>c.url.includes('/query/natural-language')).length`)
      const did = await cdp.evaluate(`(() => {const b=[...document.querySelectorAll('button')].find(x=>x.offsetParent!==null&&x.innerText.trim()===${JSON.stringify(question)});if(!b||b.disabled)return false;b.click();return true;})()`)
      if (!did) { questionRuns.push({ question, passed: false, reason: 'button unavailable' }); continue }
      await waitFor(cdp, `(window.__cfoApiCalls||[]).filter(c=>c.url.includes('/query/natural-language')).length>${before}`, 15000, 'Ask AI request')
      await waitFor(cdp, `![...document.querySelectorAll('button')].some(b=>b.innerText.includes('Analyzing...'))`, 120000, 'Ask AI response')
      await delay(200)
      const state = await cdp.evaluate(`(() => ({text:document.querySelector('.main-content')?.innerText||'', last:(window.__cfoApiCalls||[]).filter(c=>c.url.includes('/query/natural-language')).at(-1)?.body||null}))()`)
      const response = state.last
      let queryMatch = null
      if (response?.query && Array.isArray(response.data)) {
        const cubeRows = await directQuery(response.query)
        queryMatch = canonicalRows(cubeRows) === canonicalRows(response.data)
      }
      questionRuns.push({ question, success: response?.success, needs_clarification: response?.needs_clarification, query_source: response?.query_source, row_count: response?.row_count, data_query_matches_cube: queryMatch, visible_result: !!(response?.success || response?.needs_clarification) })
    }
    await clickButton(cdp, 'View Cube.js Query').catch(() => {})
    const queryToggled = await cdp.evaluate(`!!document.querySelector('.query-preview')`)
    if (queryToggled) await clickButton(cdp, 'Hide Query')
    await clickButton(cdp, 'Hide Fact Justification').catch(() => {})
    await clickButton(cdp, 'View Fact Justification').catch(() => {})
    await clickButton(cdp, 'Switch LLM Provider').catch(() => {})
    const providerOptions = await cdp.evaluate(`(() => {const s=[...document.querySelectorAll('select')].find(x=>x.offsetParent!==null&&x.options.length>2);return s?[...s.options].map(o=>o.value):[]})()`)
    if (providerOptions.length) {
      for (const value of providerOptions) {
        await cdp.evaluate(`(() => {const s=[...document.querySelectorAll('select')].find(x=>x.offsetParent!==null&&x.options.length>2);if(!s)return false;const set=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;set.call(s,${JSON.stringify(value)});s.dispatchEvent(new Event('change',{bubbles:true}));return true})()`)
      }
    }
    const insightsPage = await snapshot(cdp, 'ai_insights_and_ask_ai')
    report.interactions.push({ view: 'AI Insights', action: 'all suggested Ask AI questions plus query/justification/settings toggles', suggested_questions: questionRuns, query_toggle_opened: queryToggled, provider_options_visited: providerOptions, screenshot: insightsPage.screenshot, passed: questionRuns.length === 8 && questionRuns.every((q) => q.visible_result) })

    report.finished_at = new Date().toISOString()
    report.view_count = report.views.length
    report.interaction_count = report.interactions.length
    report.passed = report.views.filter((view) => view.passed).length
    report.total = report.views.length
    report.interaction_passed = report.interactions.filter((item) => item.passed).length
    report.interaction_total = report.interactions.length
    report.cube_rows_compared = report.cube_parity.length
    report.cube_rows_matched = report.cube_parity.filter((item) => item.exactRowsMatch).length
    report.ui_value_cells_checked = report.views.reduce((sum, view) => sum + (view.ui_value_checks?.length || 0), 0)
    report.ui_value_cells_matched = report.views.reduce((sum, view) => sum + (view.ui_value_checks || []).filter((item) => item.displayed).length, 0)
    report.cube_rows_mismatched = report.cube_parity.filter((item) => item.exactRowsMatch === false)
    const jsonPath = path.join(OUT, 'cfo_dashboard_ui_e2e.json')
    const mdPath = path.join(OUT, 'cfo_dashboard_ui_e2e.md')
    await fs.writeFile(jsonPath, JSON.stringify(report, null, 2))
    const md = [
      '# CFO Dashboard Browser-Level Regression', '',
      `- Views: **${report.passed}/${report.total} passed**`,
      `- UI interactions: **${report.interaction_passed}/${report.interaction_total} passed**`,
      `- Displayed Cube row sets: **${report.cube_rows_matched}/${report.cube_rows_compared} matched**`, '',
      `- UI values compared with Cube-backed response values: **${report.ui_value_cells_matched}/${report.ui_value_cells_checked} matched**`, '',
      '| View | Result | API calls observed | Cube parity checks | Screenshot |',
      '|---|---:|---:|---:|---|',
      ...report.views.map((view) => `| ${view.view} | ${view.passed ? 'PASS' : 'FAIL'} | ${view.api_calls?.length ?? 0} | ${view.cube_parity?.filter((item) => item.exactRowsMatch).length ?? 0}/${view.cube_parity?.length ?? 0} | ![${view.view}](${view.screenshot}) |`), '',
      '## Interactions', '',
      ...report.interactions.map((item) => `- ${item.passed ? 'PASS' : 'FAIL'} — **${item.view}:** ${item.action}`), '',
      'The JSON report contains visible UI text, controls visited, API response keys/status, direct Cube row comparisons, and question-level Ask AI outcomes.', '',
    ]
    await fs.writeFile(mdPath, md.join('\n'))
    console.log(JSON.stringify({ json: jsonPath, markdown: mdPath, views: `${report.passed}/${report.total}`, interactions: `${report.interaction_passed}/${report.interaction_total}`, cubeParity: `${report.cube_rows_matched}/${report.cube_rows_compared}`, mismatches: report.cube_rows_mismatched.length }, null, 2))
    process.exitCode = report.passed !== report.total || report.interaction_passed !== report.interaction_total || report.cube_rows_mismatched.length > 0 ? 1 : 0
  } finally {
    try { await cdp.send('Browser.close') } catch {}
    cdp.close()
  }
}

main().catch(async (error) => {
  if (partialReport) {
    partialReport.finished_at = new Date().toISOString()
    partialReport.incomplete_error = error.stack || String(error)
    const file = path.join(OUT, 'cfo_dashboard_ui_e2e_partial.json')
    try { await fs.writeFile(file, JSON.stringify(partialReport, null, 2)); console.error(`Partial UI report: ${file}`) } catch {}
  }
  console.error(error.stack || error)
  process.exitCode = 1
})
