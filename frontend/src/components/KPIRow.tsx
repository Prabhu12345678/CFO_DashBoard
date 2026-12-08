import { KPICard } from './KPICard'
import { KPIMetric } from '../App'

interface KPIRowProps {
  metrics: KPIMetric[]
}

export function KPIRow({ metrics }: KPIRowProps) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4" role="region" aria-label="Key Performance Indicators">
      {metrics.map((metric, index) => (
        <KPICard key={index} metric={metric} />
      ))}
    </div>
  )
}