import { KPIMetric } from '../App'

interface KPICardProps {
  metric: KPIMetric
}

export function KPICard({ metric }: KPICardProps) {
  const { title, value, change, changeLabel, icon, variant = 'primary' } = metric

  const borderColors = {
    primary: 'var(--color-accent)',
    success: 'var(--color-success)',
    warning: 'var(--color-warning)',
    danger: 'var(--color-danger)',
  }

  return (
    <article
      className="kpi-tile border-l-4"
      style={{ borderLeftColor: borderColors[variant] }}
      role="region"
      aria-label={title}
    >
      <div className="kpi-tile-header">
        <h3 className="kpi-tile-title">{title}</h3>
        {icon && (
          <div className="flex-shrink-0" aria-hidden="true">
            {icon}
          </div>
        )}
      </div>

      <div className="kpi-tile-value">{value}</div>

      {change !== undefined && (
        <div className={`kpi-tile-change ${change >= 0 ? 'positive' : 'negative'}`}>
          <span>{change >= 0 ? '+' : ''}{change.toFixed(1)}%</span>
          {changeLabel && <span className="text-var(--color-text-muted)">{changeLabel}</span>}
        </div>
      )}
    </article>
  )
}