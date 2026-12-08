import { ShieldCheck } from 'lucide-react'
import { ConfidenceAssessment } from '../lib/api'

interface ConfidenceBadgeProps {
  confidence?: ConfidenceAssessment | null
  compact?: boolean
}

export function ConfidenceBadge({ confidence, compact = false }: ConfidenceBadgeProps) {
  if (!confidence) return null
  const pct = Math.round(confidence.score * 100)
  const cls =
    confidence.label === 'High'
      ? 'confidence-badge confidence-high'
      : confidence.label === 'Medium'
      ? 'confidence-badge confidence-medium'
      : 'confidence-badge confidence-low'

  const title = confidence.rationale?.join(' ') || `Confidence ${pct}% (${confidence.label})`

  return (
    <span className={cls} title={title}>
      <ShieldCheck className="w-3.5 h-3.5" />
      <span>
        {compact ? `${pct}%` : `Confidence ${pct}% (${confidence.label})`}
      </span>
    </span>
  )
}
