import { useState, useEffect, useRef } from 'react'
import {
  Sparkles,
  Send,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  Code2,
  ShieldCheck,
  Layers,
  Cpu,
  History,
  ChevronDown,
  ChevronUp,
  Search,
} from 'lucide-react'
import { api, isProductionDeployment, AIInsightsResponse, CubeJSQueryResponse, DrillDownParams, LLMConfigSummary } from '../lib/api'
import { DataTable } from './DataTable'
import { LoadingSpinner } from './LoadingSpinner'
import { ConfidenceBadge } from './ConfidenceBadge'

interface AIInsightsPanelProps {
  onDrillDown?: (req: DrillDownParams) => void
}

const RECENT_QUESTIONS_STORAGE_KEY = 'cfo_ai_recent_questions'
const MAX_RECENT_QUESTIONS = 12

const SUGGESTED_QUESTIONS = [
  'Show executive summary by business line',
  'What are the top 10 customers by budget variance?',
  'Show geographic variance across Europe and USA',
  'Show variance waterfall bridge from budget to actual',
  'What is our forecast accuracy by business line?',
  'Show quarterly trend for Motor & Fleet',
  'Show 13 revenue components and prior year YoY by company',
  'Show budget build-up bridge and loss reason attrition',
]

function loadRecentQuestions(): string[] {
  try {
    const raw = localStorage.getItem(RECENT_QUESTIONS_STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.filter((q): q is string => typeof q === 'string' && q.trim().length > 0) : []
  } catch {
    return []
  }
}

export function AIInsightsPanel({ onDrillDown }: AIInsightsPanelProps) {
  const [insights, setInsights] = useState<AIInsightsResponse | null>(null)
  const [loadingInsights, setLoadingInsights] = useState(true)
  const [insightsError, setInsightsError] = useState<string | null>(null)
  const [question, setQuestion] = useState('')
  const [askedQuestion, setAskedQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [nlResult, setNlResult] = useState<CubeJSQueryResponse | null>(null)
  const [nlError, setNlError] = useState<string | null>(null)
  const [showQuery, setShowQuery] = useState(false)
  const [showAnalysis, setShowAnalysis] = useState(false)
  const [showJustification, setShowJustification] = useState(false)
  const [showMatchingQuestions, setShowMatchingQuestions] = useState(false)
  const [showRecentQuestions, setShowRecentQuestions] = useState(false)
  const [showQuickTopics, setShowQuickTopics] = useState(false)
  const [recentQuestions, setRecentQuestions] = useState<string[]>(loadRecentQuestions)
  const [llmConfig, setLlmConfig] = useState<LLMConfigSummary | null>(null)
  const [showLlmEditor, setShowLlmEditor] = useState(false)
  const [llmProvider, setLlmProvider] = useState('ollama')
  const [llmModel, setLlmModel] = useState('llama3.2')
  const [llmBaseUrl, setLlmBaseUrl] = useState('http://host.docker.internal:11434')
  const [llmApiKey, setLlmApiKey] = useState('')
  const [savingLlm, setSavingLlm] = useState(false)
  const [ragSuggestions, setRagSuggestions] = useState<Array<{
    id: string
    question: string
    family: string
    cubes: string[]
    measures: string[]
    score: number
    match_type: string
  }>>([])
  const [ragTotalIndexed, setRagTotalIndexed] = useState(0)
  const [ragLoading, setRagLoading] = useState(false)
  const [useLlamaRerank, setUseLlamaRerank] = useState(false)
  const [searchWordCombos, setSearchWordCombos] = useState<Array<{
    keywords: string
    family: string
    cubes: string[]
    question_count: number
  }>>([])
  const [showAllSearchWords, setShowAllSearchWords] = useState(false)
  const questionInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const trimmed = question.trim()
    if (trimmed.length < 1) {
      setRagSuggestions([])
      setShowMatchingQuestions(false)
      return
    }
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        setRagLoading(true)
        const res = await api.suggestQuestions(trimmed, 8, useLlamaRerank)
        if (!cancelled) {
          setRagSuggestions(res.suggestions || [])
          setRagTotalIndexed(res.total_indexed || 0)
        }
      } catch {
        if (!cancelled) setRagSuggestions([])
      } finally {
        if (!cancelled) setRagLoading(false)
      }
    }, 220)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [question, useLlamaRerank])

  const loadLlmConfig = async () => {
    try {
      const cfg = await api.getLLMConfig()
      setLlmConfig(cfg)
      setLlmProvider(cfg.active_provider || 'ollama')
      setLlmModel(cfg.model || 'llama3.2')
      setLlmBaseUrl(cfg.base_url || 'http://host.docker.internal:11434')
    } catch (err) {
      console.error('Failed to load LLM config:', err)
    }
  }

  const loadInsights = async (refresh = false) => {
    try {
      setLoadingInsights(true)
      setInsightsError(null)
      const data = await api.getInsights(refresh)
      setInsights(data)
    } catch (err) {
      setInsightsError(err instanceof Error ? err.message : 'Executive insights unavailable')
    } finally {
      setLoadingInsights(false)
    }
  }

  useEffect(() => {
    loadInsights(false)
    if (!isProductionDeployment) loadLlmConfig()
    api.getSearchWordCombinations(120)
      .then((res) => {
        setSearchWordCombos(res.combinations || [])
        if (res.total_indexed) setRagTotalIndexed(res.total_indexed)
      })
      .catch(() => {})
  }, [])

  const handleSaveLlm = async () => {
    try {
      setSavingLlm(true)
      const updated = await api.updateLLMConfig({
        provider: llmProvider,
        model: llmModel.trim() || undefined,
        base_url: llmBaseUrl.trim() || undefined,
        api_key: llmApiKey.trim() || undefined,
      })
      setLlmConfig(updated)
      setShowLlmEditor(false)
    } catch (err) {
      setNlError(err instanceof Error ? err.message : 'Failed to switch LLM provider')
    } finally {
      setSavingLlm(false)
    }
  }

  const saveRecentQuestion = (prompt: string) => {
    const cleaned = prompt.trim()
    if (!cleaned) return
    setRecentQuestions((prev) => {
      const next = [cleaned, ...prev.filter((q) => q.toLowerCase() !== cleaned.toLowerCase())].slice(0, MAX_RECENT_QUESTIONS)
      try {
        localStorage.setItem(RECENT_QUESTIONS_STORAGE_KEY, JSON.stringify(next))
      } catch {
        // Ignore storage quota / private-mode errors
      }
      return next
    })
  }

  const clearRecentQuestions = () => {
    setRecentQuestions([])
    setShowRecentQuestions(false)
    try {
      localStorage.removeItem(RECENT_QUESTIONS_STORAGE_KEY)
    } catch {
      // Ignore storage errors
    }
  }

  const handleAsk = async (q?: string, clarificationAnswer?: string) => {
    const prompt = (q ?? question).trim()
    if (asking || !prompt) return
    if (q) setQuestion(q)
    setAskedQuestion(prompt)
    saveRecentQuestion(prompt)

    setShowMatchingQuestions(false)
    setShowRecentQuestions(false)
    setShowQuickTopics(false)

    try {
      setAsking(true)
      setNlError(null)
      setNlResult(null)
      setShowQuery(false)
      setShowAnalysis(false)
      setShowJustification(false)
      const res = await api.naturalLanguageQuery(prompt, 'Variance', clarificationAnswer)
      setNlResult(res)
      if (res.success && (!res.data || res.data.length === 0) && res.answer) {
        setShowAnalysis(true)
      }
      if (!res.success && !res.needs_clarification) {
        setNlError(res.error || res.answer || res.summary)
      }
    } catch (err) {
      setNlError(err instanceof Error && err.name === 'TimeoutError'
        ? 'The question took too long. Try a narrower question with one metric and a fiscal year.'
        : err instanceof Error ? err.message : 'Failed to execute AI query')
    } finally {
      setAsking(false)
    }
  }

  const formatColHeader = (col: string) => {
    const raw = col.includes('.') ? col.split('.')[1] : col
    if (raw === 'priorYearGrowthPct') return 'YoY Growth'
    return raw.replace(/([A-Z])/g, ' $1').replace(/^./, (s) => s.toUpperCase())
  }

  const getColLeaf = (col: string) => (col.includes('.') ? col.split('.')[1] : col).toLowerCase()

  const inferColType = (col: string): 'text' | 'currency' | 'percent' | 'number' => {
    const leaf = getColLeaf(col)
    if (
      leaf.endsWith('name') ||
      leaf.endsWith('code') ||
      leaf.endsWith('type') ||
      leaf.endsWith('id') ||
      leaf === 'fiscalyear' ||
      leaf === 'year' ||
      leaf === 'fiscalquarter' ||
      leaf === 'quarter' ||
      leaf === 'fiscalhalfyear' ||
      leaf === 'fiscalyearhalf' ||
      leaf === 'fiscalmonth' ||
      leaf === 'yearmonth' ||
      leaf === 'month' ||
      leaf === 'fiscalperiod' ||
      leaf === 'period' ||
      leaf === 'datevalue' ||
      leaf === 'date'
    ) {
      return 'text'
    }
    if (leaf.includes('pct') || leaf.includes('accuracy')) return 'percent'
    if (leaf.includes('ratio') || leaf.includes('margin') || leaf.includes('count')) {
      return 'number'
    }
    if (
      leaf === 'amount' ||
      leaf === 'actual' ||
      leaf === 'loss' ||
      leaf === 'timing' ||
      leaf === 'fluctuation' ||
      leaf === 'termination' ||
      leaf === 'deferrals' ||
      leaf === 'invoiced' ||
      leaf === 'provisions' ||
      leaf === 'issued' ||
      leaf === 'adhoc' ||
      leaf === 'cessions' ||
      leaf === 'received' ||
      leaf === 'ceded' ||
      leaf === 'allocation' ||
      leaf === 'outstanding' ||
      leaf.includes('premium') ||
      leaf.includes('claims') ||
      leaf.includes('expenses') ||
      leaf.includes('profit') ||
      leaf.includes('variance') ||
      leaf.includes('var') ||
      leaf.includes('income') ||
      leaf.includes('tax') ||
      leaf.includes('assets') ||
      leaf.includes('liabilities') ||
      leaf.includes('equity') ||
      leaf.includes('reserves') ||
      leaf.includes('capital') ||
      leaf.includes('cash') ||
      leaf.includes('portfolio') ||
      leaf.includes('receivable') ||
      leaf.includes('recoverables') ||
      leaf.includes('payables') ||
      leaf.includes('costs') ||
      leaf.includes('budget') ||
      leaf.includes('forecast') ||
      leaf.includes('revenue') ||
      leaf.includes('netloss') ||
      leaf.includes('newbusiness') ||
      leaf.includes('prioryear') ||
      leaf.includes('adjustment') ||
      leaf.includes('transfer') ||
      leaf.includes('oneoff') ||
      leaf.includes('lastrecord') ||
      leaf.includes('lastreceipt') ||
      leaf.includes('reversal') ||
      leaf.includes('cancellation') ||
      leaf.includes('amount')
    ) {
      return 'currency'
    }
    return 'text'
  }

  const statusBadgeClass =
    insights?.overall_status === 'On Track'
      ? 'badge-success'
      : insights?.overall_status === 'Off Track'
      ? 'badge-danger'
      : 'badge-warning'

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-accent" />
            AI Financial Insights & Natural Language Assistant
          </h2>
          <p className="text-sm text-muted">
            Automated variance commentary and natural-language Cube.js querying
          </p>
        </div>
        <div className="flex items-center gap-2">
          {onDrillDown && (
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => onDrillDown({ title: 'AI Executive Brief — Cube Policy Drill-Down' })}
            >
              <Layers className="w-4 h-4" />
              Drill Down Cube Facts
            </button>
          )}
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => loadInsights(true)}
            disabled={loadingInsights}
          >
            <RefreshCw className={`w-4 h-4 ${loadingInsights ? 'animate-spin' : ''}`} />
            Regenerate Insights
          </button>
        </div>
      </div>

      {/* Executive Summary Card */}
      <div className="card">
        <div className="card-header">
          <div className="flex items-center gap-3 flex-wrap">
            <h3 className="font-semibold">Executive Brief</h3>
            {insights?.overall_status && (
              <span className={`badge ${statusBadgeClass}`}>{insights.overall_status}</span>
            )}
            <ConfidenceBadge confidence={insights?.confidence} />
            {insights?.grounding_verified && (
              <span className="badge badge-success flex items-center gap-1">
                <ShieldCheck className="w-3 h-3" /> Fact-Grounded
              </span>
            )}
          </div>
          {insights?.generated_at && (
            <span className="text-xs text-muted">
              FY{insights.fiscal_year} • Generated {insights.generated_at}
            </span>
          )}
        </div>
        <div className="card-body space-y-4">
          {loadingInsights ? (
            <div className="flex items-center gap-3 py-4">
              <LoadingSpinner size="sm" />
              <span className="text-sm text-muted">Analyzing live cube metrics...</span>
            </div>
          ) : insightsError ? (
            <p role="alert" className="text-sm text-muted">{insightsError}</p>
          ) : insights ? (
            <>
              <p className="text-sm" style={{ whiteSpace: 'pre-line', lineHeight: 1.6 }}>
                {insights.executive_summary}
              </p>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {insights.alerts && insights.alerts.length > 0 && (
                  <div className="insight-box">
                    <h4 className="font-semibold text-sm mb-2 flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 text-warning" />
                      Key Variance Alerts
                    </h4>
                    <ul className="insight-list">
                      {insights.alerts.map((alert, i) => (
                        <li key={i} className="text-sm">
                          <strong>{alert.title}:</strong> {alert.message}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {insights.top_drivers && insights.top_drivers.length > 0 && (
                  <div className="insight-box">
                    <h4 className="font-semibold text-sm mb-2 flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 text-success" />
                      Top Variance Drivers
                    </h4>
                    <ul className="insight-list">
                      {insights.top_drivers.map((driver, i) => (
                        <li key={i} className="text-sm">
                          {driver}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </>
          ) : (
            <p className="text-sm text-muted">No insights available yet.</p>
          )}
        </div>
      </div>

      {/* Natural Language Query Assistant */}
      <div className="card">
        <div className="card-header flex-wrap gap-2">
          <h3 className="font-semibold">Ask the CFO AI Analyst</h3>
          <div className="flex items-center gap-2 flex-wrap">
            <span
              className="badge badge-success flex items-center gap-1"
              title="Expert Cube Data Business Analyst — Sandbox Mode Only (Web Search Disabled)"
            >
              <ShieldCheck className="w-3 h-3" />
              Sandbox Only • Web Search Off
            </span>
            {llmConfig && (
              <span className="badge badge-info flex items-center gap-1">
                <Cpu className="w-3 h-3" />
                {llmConfig.active_provider}: {llmConfig.model}
                {llmConfig.ollama_status === 'ready' && ' (ready)'}
              </span>
            )}
            {!isProductionDeployment && <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setShowLlmEditor(!showLlmEditor)}
            >
              <Cpu className="w-3.5 h-3.5" />
              {showLlmEditor ? 'Close LLM Settings' : 'Switch LLM Provider'}
            </button>}
          </div>
        </div>
        <div className="card-body space-y-4">
          {llmConfig?.ollama_status === 'unreachable' && (
            <p role="status" className="text-sm text-muted">The dashboard can’t reach Ollama. Start Ollama and check the base URL in LLM Settings.</p>
          )}
          {llmConfig?.ollama_status === 'model_missing' && (
            <p role="status" className="text-sm text-muted">Ollama is reachable. Install {llmConfig.model} or select an installed model in LLM Settings.</p>
          )}
          {showLlmEditor && (
            <div className="insight-box space-y-3">
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                <label className="text-xs space-y-1">
                  <span className="text-muted">Provider</span>
                  <select
                    className="input w-full"
                    value={llmProvider}
                    onChange={(e) => {
                      const p = e.target.value
                      setLlmProvider(p)
                      if (p === 'ollama') {
                        setLlmModel('llama3.2')
                        setLlmBaseUrl('http://host.docker.internal:11434')
                      } else if (p === 'openai_compatible') {
                        setLlmModel('llama3.2')
                        setLlmBaseUrl('http://host.docker.internal:11434/v1')
                      } else if (p === 'anthropic') {
                        setLlmModel('claude-3-5-sonnet-20241022')
                        setLlmBaseUrl('')
                      } else {
                        setLlmModel('deterministic')
                        setLlmBaseUrl('')
                      }
                    }}
                  >
                    <option value="ollama">Local Ollama (Llama 3.2)</option>
                    <option value="openai_compatible">OpenAI-Compatible (vLLM / LM Studio)</option>
                    <option value="anthropic">Anthropic Claude</option>
                    <option value="none">Deterministic Only (No LLM)</option>
                  </select>
                </label>

                <label className="text-xs space-y-1">
                  <span className="text-muted">Model Name</span>
                  <input
                    type="text"
                    className="input w-full"
                    value={llmModel}
                    onChange={(e) => setLlmModel(e.target.value)}
                    placeholder="llama3.2"
                  />
                </label>

                <label className="text-xs space-y-1">
                  <span className="text-muted">Base URL (Local / Custom)</span>
                  <input
                    type="text"
                    className="input w-full"
                    value={llmBaseUrl}
                    onChange={(e) => setLlmBaseUrl(e.target.value)}
                    placeholder="http://host.docker.internal:11434"
                  />
                </label>

                <label className="text-xs space-y-1">
                  <span className="text-muted">API Key (Optional for Local)</span>
                  <input
                    type="password"
                    className="input w-full"
                    value={llmApiKey}
                    onChange={(e) => setLlmApiKey(e.target.value)}
                    placeholder="Optional for Ollama/vLLM"
                  />
                </label>
              </div>
              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={handleSaveLlm}
                  disabled={savingLlm}
                >
                  {savingLlm ? 'Applying...' : 'Apply LLM Provider'}
                </button>
              </div>
            </div>
          )}
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              handleAsk()
            }}
          >
            <input
              ref={questionInputRef}
              type="text"
              className="input flex-1"
              aria-label="Question for the CFO AI Analyst"
              maxLength={2000}
              placeholder="Ask a financial question (e.g. 'What are the top 10 customers by budget variance?')"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
            <button
              type="submit"
              className="btn btn-primary flex-shrink-0"
              disabled={asking || !question.trim()}
            >
              {asking ? <LoadingSpinner size="sm" /> : <Send className="w-4 h-4" />}
              <span>{asking ? 'Analyzing...' : 'Ask AI'}</span>
            </button>
          </form>

          {/* Compact on-demand helper bar */}
          <div className="flex items-center gap-2 flex-wrap">
            {recentQuestions.length > 0 && (
              <button
                type="button"
                className={`btn btn-sm ${showRecentQuestions ? 'btn-secondary' : 'btn-ghost'}`}
                onClick={() => {
                  const next = !showRecentQuestions
                  setShowRecentQuestions(next)
                  if (next) {
                    setShowMatchingQuestions(false)
                    setShowQuickTopics(false)
                  }
                }}
              >
                <History className="w-3.5 h-3.5" />
                <span>Recent Questions ({recentQuestions.length})</span>
                {showRecentQuestions ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
              </button>
            )}

            {question.trim().length >= 1 && (ragLoading || ragSuggestions.length > 0) && (
              <button
                type="button"
                className={`btn btn-sm ${showMatchingQuestions ? 'btn-secondary' : 'btn-ghost'}`}
                onClick={() => {
                  const next = !showMatchingQuestions
                  setShowMatchingQuestions(next)
                  if (next) {
                    setShowRecentQuestions(false)
                    setShowQuickTopics(false)
                  }
                }}
              >
                <Sparkles className="w-3.5 h-3.5 text-accent" />
                <span>
                  Matching Questions
                  {!ragLoading && ragSuggestions.length > 0 ? ` (${ragSuggestions.length})` : ''}
                </span>
                {ragLoading ? (
                  <LoadingSpinner size="sm" />
                ) : showMatchingQuestions ? (
                  <ChevronUp className="w-3.5 h-3.5" />
                ) : (
                  <ChevronDown className="w-3.5 h-3.5" />
                )}
              </button>
            )}

            <button
              type="button"
              className={`btn btn-sm ${showQuickTopics ? 'btn-secondary' : 'btn-ghost'}`}
              onClick={() => {
                const next = !showQuickTopics
                setShowQuickTopics(next)
                if (next) {
                  setShowRecentQuestions(false)
                  setShowMatchingQuestions(false)
                }
              }}
            >
              <Search className="w-3.5 h-3.5" />
              <span>Quick Topics</span>
              {showQuickTopics ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>

          {showRecentQuestions && recentQuestions.length > 0 && (
            <div className="insight-box border text-xs space-y-2" aria-label="Previously asked questions">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-muted flex items-center gap-1.5">
                  <History className="w-3.5 h-3.5 text-accent" />
                  Previously Used Questions
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm text-xs"
                  onClick={clearRecentQuestions}
                >
                  Clear
                </button>
              </div>
              <div className="divide-y max-h-52 overflow-y-auto">
                {recentQuestions.map((rq) => (
                  <button
                    key={rq}
                    type="button"
                    className="w-full text-left py-2 px-2 hover:bg-surface-hover rounded flex items-center justify-between gap-3 transition-colors"
                    onClick={() => {
                      setQuestion(rq)
                      setShowRecentQuestions(false)
                      questionInputRef.current?.focus()
                    }}
                    disabled={asking}
                  >
                    <span className="font-medium text-sm">{rq}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {showMatchingQuestions && question.trim().length >= 1 && (ragLoading || ragSuggestions.length > 0) && (
            <div className="insight-box border text-xs space-y-2" aria-label="RAG suggested questions">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="font-semibold text-muted flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-accent" />
                  Matching Questions from RAG ({ragTotalIndexed.toLocaleString()} indexed)
                  {ragLoading && <LoadingSpinner size="sm" />}
                </span>
                <button
                  type="button"
                  className={`btn btn-sm ${useLlamaRerank ? 'btn-primary' : 'btn-ghost'}`}
                  onClick={() => setUseLlamaRerank(!useLlamaRerank)}
                  title="Use Llama 3.2 to re-rank RAG candidates"
                >
                  <Cpu className="w-3 h-3" />
                  <span>{useLlamaRerank ? 'Llama Rank: ON' : 'Llama Rank'}</span>
                </button>
              </div>
              {ragSuggestions.length > 0 && (
                <div className="divide-y max-h-60 overflow-y-auto">
                  {ragSuggestions.map((item) => (
                    <button
                      key={`${item.id}-${item.question}`}
                      type="button"
                      className="w-full text-left py-2 px-2 hover:bg-surface-hover rounded flex items-center justify-between gap-3 transition-colors"
                      onClick={() => {
                        setQuestion(item.question)
                        setShowMatchingQuestions(false)
                        questionInputRef.current?.focus()
                      }}
                      disabled={asking}
                    >
                      <span className="font-medium text-sm">{item.question}</span>
                      <span className="flex items-center gap-1.5 flex-shrink-0">
                        {item.cubes.slice(0, 2).map((c) => (
                          <span key={c} className="badge badge-neutral">{c}</span>
                        ))}
                        <span className="badge badge-info">{item.family}</span>
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {showQuickTopics && (
            searchWordCombos.length > 0 ? (
              <div className="insight-box border space-y-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="text-xs text-muted font-medium">
                    Unique Search Words (click to populate input, edit, then click Ask AI):
                  </span>
                  {searchWordCombos.length > 10 && (
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm text-xs"
                      onClick={() => setShowAllSearchWords(!showAllSearchWords)}
                    >
                      {showAllSearchWords
                        ? 'Hide Full Search-Word Inventory'
                        : `Show All Search-Word Combinations (${searchWordCombos.length})`}
                    </button>
                  )}
                </div>
                <div className="flex flex-wrap gap-2 max-h-48 overflow-y-auto">
                  {(showAllSearchWords ? searchWordCombos : searchWordCombos.slice(0, 10)).map((combo) => (
                    <button
                      key={combo.keywords}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        setQuestion(combo.keywords)
                        setShowQuickTopics(false)
                        questionInputRef.current?.focus()
                      }}
                      disabled={asking}
                      title={`Cubes: ${combo.cubes.join(', ')} (${combo.question_count} questions)`}
                    >
                      {combo.keywords}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="insight-box border flex flex-wrap gap-2">
                {SUGGESTED_QUESTIONS.map((sq) => (
                  <button
                    key={sq}
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => {
                      setQuestion(sq)
                      setShowQuickTopics(false)
                      questionInputRef.current?.focus()
                    }}
                    disabled={asking}
                  >
                    {sq}
                  </button>
                ))}
              </div>
            )
          )}

          {nlError && (
            <div role="alert" className="insight-box border-l-4 text-sm text-danger flex items-center gap-2" style={{ borderLeftColor: 'var(--color-danger)' }}>
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              <span>{nlError}</span>
            </div>
          )}

          {nlResult?.needs_clarification && (
            <div role="status" className="insight-box border-l-4 text-sm space-y-3" style={{ borderLeftColor: 'var(--color-accent)' }}>
              <p className="font-medium">{nlResult.clarification_question || nlResult.answer || nlResult.summary}</p>
              {nlResult.clarification_options && nlResult.clarification_options.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {nlResult.clarification_options.map((option) => (
                    <button
                      key={option}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={asking}
                      onClick={() => handleAsk(askedQuestion, option)}
                    >
                      {option}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {nlResult && nlResult.success && (
            <div className="space-y-4 pt-2">
              <div className="flex items-center justify-between gap-3 flex-wrap py-2 px-3 rounded border" style={{ background: 'rgba(15, 23, 42, 0.35)', borderColor: 'rgba(148, 163, 184, 0.2)' }}>
                <div className="flex items-center gap-2 flex-wrap text-sm">
                  {askedQuestion && (
                    <span className="font-medium">"{askedQuestion}"</span>
                  )}
                  <span className="text-xs text-muted">
                    {nlResult.row_count} rows • {(nlResult.pipeline_trace?.total_latency_ms ?? nlResult.execution_time_ms).toFixed(0)} ms
                  </span>
                  <ConfidenceBadge confidence={nlResult.confidence} compact />
                  {nlResult.grounding_verified && (
                    <span className="badge badge-success flex items-center gap-1">
                      <ShieldCheck className="w-3 h-3" /> Grounded
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  {nlResult.answer && (
                    <button
                      type="button"
                      className={`btn btn-sm ${showAnalysis ? 'btn-secondary' : 'btn-ghost'}`}
                      onClick={() => setShowAnalysis(!showAnalysis)}
                    >
                      <Sparkles className="w-3.5 h-3.5 text-accent" />
                      <span>{showAnalysis ? 'Hide AI Analysis' : 'AI Analysis'}</span>
                      {showAnalysis ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                    </button>
                  )}
                  {nlResult.query && (
                    <button
                      type="button"
                      className={`btn btn-sm ${showQuery ? 'btn-secondary' : 'btn-ghost'}`}
                      onClick={() => setShowQuery(!showQuery)}
                    >
                      <Code2 className="w-3.5 h-3.5" />
                      <span>{showQuery ? 'Hide Query' : 'View Cube.js Query'}</span>
                    </button>
                  )}
                </div>
              </div>

              {showAnalysis && nlResult.answer && (
                <div className="insight-answer">
                  <div className="flex items-center justify-between mb-2 flex-wrap gap-2">
                    <span className="font-semibold text-sm flex items-center gap-2 flex-wrap">
                      <Sparkles className="w-4 h-4 text-accent" />
                      AI Analysis
                    </span>
                    <div className="flex items-center gap-3">
                      {nlResult.justification && nlResult.justification.length > 0 && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => setShowJustification(!showJustification)}
                        >
                          <ShieldCheck className="w-4 h-4" />
                          {showJustification ? 'Hide Fact Justification' : 'View Fact Justification'}
                        </button>
                      )}
                    </div>
                  </div>
                  {(nlResult.query_source || nlResult.answer_source) && (
                    <div
                      className="text-xs mb-3 p-2.5 rounded border flex flex-col gap-1"
                      style={{ background: 'rgba(15, 23, 42, 0.5)', borderColor: 'rgba(148, 163, 184, 0.25)' }}
                    >
                      <div className="flex flex-wrap gap-x-5 gap-y-1">
                        {nlResult.query_source && (
                          <span>
                            <strong className="text-muted">Query Framed By:</strong>{' '}
                            <span className="text-accent">{nlResult.query_source}</span>
                          </span>
                        )}
                        {nlResult.answer_source && (
                          <span>
                            <strong className="text-muted">Answer Formatted By:</strong>{' '}
                            <span className="text-success">{nlResult.answer_source}</span>
                          </span>
                        )}
                        {nlResult.question_intent && (
                          <span>
                            <strong className="text-muted">Detected Intent:</strong>{' '}
                            <span>{nlResult.question_intent}</span>
                          </span>
                        )}
                      </div>
                      {nlResult.llm_status_note && (
                        <div className="text-warning flex items-center gap-1.5">
                          <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0" />
                          <span>{nlResult.llm_status_note}</span>
                        </div>
                      )}
                    </div>
                  )}
                  <p className="text-sm" style={{ whiteSpace: 'pre-line', lineHeight: 1.65 }}>
                    {nlResult.answer}
                  </p>
                  {showJustification && nlResult.justification && nlResult.justification.length > 0 && (
                    <div
                      className="mt-3 pt-3 border-t space-y-2"
                      style={{ borderColor: 'rgba(148, 163, 184, 0.2)' }}
                    >
                      <div className="text-xs font-semibold uppercase tracking-wide text-muted flex items-center gap-1.5">
                        <ShieldCheck className="w-3.5 h-3.5 text-success" />
                        Point-to-Point Cube.js Justification Trail
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {nlResult.justification.map((item, idx) => (
                          <div
                            key={`${item.topic}-${idx}`}
                            className="p-2 rounded text-xs border"
                            style={{ background: 'rgba(15, 23, 42, 0.35)', borderColor: 'rgba(148, 163, 184, 0.18)' }}
                          >
                            <div className="flex items-center justify-between gap-2 font-semibold mb-0.5">
                              <span>{idx + 1}. {item.topic}</span>
                              {item.value && <span className="text-accent">{item.value}</span>}
                            </div>
                            <div className="text-muted">{item.basis}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {showQuery && nlResult.query && (
                <pre className="query-preview">
                  {JSON.stringify(
                    nlResult.pipeline_trace?.executed_cube_queries?.length
                      ? nlResult.pipeline_trace.executed_cube_queries : nlResult.query,
                    null, 2,
                  )}
                </pre>
              )}

              {nlResult.data && nlResult.data.length > 0 && (
                <DataTable
                  columns={(nlResult.columns.length > 0
                    ? nlResult.columns
                    : Object.keys(nlResult.data[0])
                  ).map((col) => ({
                    key: col,
                    header: formatColHeader(col),
                    type: inferColType(col),
                    variant: getColLeaf(col).includes('var') ? 'variance' : undefined,
                  }))}
                  data={nlResult.data.slice(0, 25)}
                />
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
