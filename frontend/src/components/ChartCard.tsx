import {
  BarChart,
  Bar,
  Cell,
  ReferenceLine,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  ComposedChart,
  AreaChart,
  Area,
} from 'recharts'

interface ChartCardProps {
  title: string
  subtitle?: string
  data: Record<string, any>[]
  xKey: string
  yKeys: string[]
  colors?: string[]
  type?: 'bar' | 'line' | 'area' | 'horizontalBar' | 'composed'
  stacked?: boolean
  height?: number
  className?: string
}

const DEFAULT_COLORS = [
  '#0ea5e9',
  '#10b981',
  '#f59e0b',
  '#ef4444',
  '#8b5cf6',
  '#ec4899',
  '#06b6d4',
  '#84cc16',
]

// Custom tooltip & compact axis formatters
const currencyFormatter = (value: number | string) => {
  const num = typeof value === 'string' ? parseFloat(value) : value
  if (isNaN(num)) return '$0'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(num)
}

const compactAxisFormatter = (value: number | string) => {
  const num = typeof value === 'string' ? parseFloat(value) : value
  if (isNaN(num)) return '$0'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(num)
}

export function ChartCard({
  title,
  subtitle,
  data,
  xKey,
  yKeys,
  colors = DEFAULT_COLORS,
  type = 'bar',
  stacked = false,
  height = 350,
  className = '',
}: ChartCardProps) {
  // Show empty state if no data
  if (!data || data.length === 0) {
    return (
      <div className={`card ${className}`} style={{ height: `${height}px` }}>
        <div className="card-header">
          <h3 className="font-semibold">{title}</h3>
          {subtitle && <p className="text-sm text-var(--color-text-muted)">{subtitle}</p>}
        </div>
        <div className="card-body flex items-center justify-center h-full">
          <div className="text-center text-var(--color-text-muted)">
            <p>No data available</p>
          </div>
        </div>
      </div>
    )
  }

  const chartColors = yKeys.map((_, i) => colors[i % colors.length])

  const renderBarChart = () => (
    <BarChart data={data} layout={type === 'horizontalBar' ? 'vertical' : 'horizontal'} margin={{ top: 8, right: 24, left: 8, bottom: 8 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
      {type === 'horizontalBar' ? (
        <>
          <XAxis
            type="number"
            tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
            axisLine={{ stroke: 'var(--color-border)' }}
            tickLine={false}
            tickFormatter={compactAxisFormatter}
          />
          <YAxis
            dataKey={xKey}
            type="category"
            interval={0}
            tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
            axisLine={{ stroke: 'var(--color-border)' }}
            tickLine={false}
            width={215}
          />
          <ReferenceLine x={0} stroke="var(--color-border)" />
        </>
      ) : (
        <>
          <XAxis
            dataKey={xKey}
            type="category"
            tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
            axisLine={{ stroke: 'var(--color-border)' }}
            tickLine={false}
            interval={data.length <= 10 ? 0 : 'preserveStartEnd'}
          />
          <YAxis
            type="number"
            tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
            axisLine={{ stroke: 'var(--color-border)' }}
            tickLine={false}
            tickFormatter={compactAxisFormatter}
            width={72}
          />
          <ReferenceLine y={0} stroke="var(--color-border)" />
        </>
      )}
      <Tooltip
        contentStyle={{
          backgroundColor: 'var(--color-bg-card)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-md)',
          boxShadow: 'var(--shadow-lg)',
        }}
        formatter={(value: number, name: string) => [currencyFormatter(value), name]}
        labelFormatter={(label: string) => label}
      />
      <Legend
        wrapperStyle={{ paddingTop: '8px' }}
        formatter={(value: string) => value}
      />
      {yKeys.map((key, index) => (
        <Bar
          key={key}
          dataKey={key}
          name={key}
          fill={chartColors[index]}
          radius={type === 'horizontalBar' ? [0, 4, 4, 0] : [4, 4, 0, 0]}
          stackId={stacked ? 'a' : undefined}
          maxBarSize={40}
        >
          {type === 'horizontalBar' && yKeys.length === 1 &&
            data.map((entry, entryIdx) => {
              const val = Number(entry[key] ?? 0)
              return (
                <Cell
                  key={`cell-${entryIdx}`}
                  fill={val >= 0 ? '#10b981' : '#ef4444'}
                />
              )
            })}
        </Bar>
      ))}
    </BarChart>
  )

  const renderLineChart = () => (
    <LineChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 8 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
      <XAxis
        dataKey={xKey}
        tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
        axisLine={{ stroke: 'var(--color-border)' }}
        tickLine={false}
        interval="preserveStartEnd"
      />
      <YAxis
        tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
        axisLine={{ stroke: 'var(--color-border)' }}
        tickLine={false}
        tickFormatter={compactAxisFormatter}
        width={72}
      />
      <Tooltip
        contentStyle={{
          backgroundColor: 'var(--color-bg-card)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-md)',
          boxShadow: 'var(--shadow-lg)',
        }}
        formatter={(value: number, name: string) => [currencyFormatter(value), name]}
      />
      <Legend
        wrapperStyle={{ paddingTop: '8px' }}
      />
      {yKeys.map((key, index) => (
        <Line
          key={key}
          dataKey={key}
          name={key}
          stroke={chartColors[index]}
          strokeWidth={2}
          dot={{ r: 4, strokeWidth: 2 }}
          activeDot={{ r: 6, strokeWidth: 2 }}
          type="monotone"
        />
      ))}
    </LineChart>
  )

  const renderAreaChart = () => (
    <AreaChart data={data}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
      <XAxis
        dataKey={xKey}
        tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
        axisLine={{ stroke: 'var(--color-border)' }}
        tickLine={false}
        interval={0}
      />
      <YAxis
        tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
        axisLine={{ stroke: 'var(--color-border)' }}
        tickLine={false}
        tickFormatter={currencyFormatter}
        width={60}
      />
      <Tooltip
        contentStyle={{
          backgroundColor: 'var(--color-bg-card)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-md)',
          boxShadow: 'var(--shadow-lg)',
        }}
        formatter={(value: number, name: string) => [currencyFormatter(value), name]}
      />
      <Legend
        wrapperStyle={{ paddingTop: '8px' }}
      />
      {yKeys.map((key, index) => (
        <Area
          key={key}
          dataKey={key}
          name={key}
          stroke={chartColors[index]}
          fill={chartColors[index]}
          fillOpacity={0.15}
          strokeWidth={2}
          type="monotone"
        />
      ))}
    </AreaChart>
  )

  const renderComposedChart = () => (
    <ComposedChart data={data}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
      <XAxis
        dataKey={xKey}
        tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
        axisLine={{ stroke: 'var(--color-border)' }}
        tickLine={false}
        interval={0}
      />
      <YAxis
        tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }}
        axisLine={{ stroke: 'var(--color-border)' }}
        tickLine={false}
        tickFormatter={currencyFormatter}
        width={60}
      />
      <Tooltip
        contentStyle={{
          backgroundColor: 'var(--color-bg-card)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-md)',
          boxShadow: 'var(--shadow-lg)',
        }}
        formatter={(value: number, name: string) => [currencyFormatter(value), name]}
      />
      <Legend
        wrapperStyle={{ paddingTop: '8px' }}
      />
      {yKeys.map((key, index) => (
        index < yKeys.length - 1 ? (
          <Bar
            key={key}
            dataKey={key}
            name={key}
            fill={chartColors[index]}
            radius={[4, 4, 0, 0]}
            maxBarSize={40}
          />
        ) : (
          <Line
            key={key}
            dataKey={key}
            name={key}
            stroke={chartColors[index]}
            strokeWidth={2}
            dot={{ r: 4, strokeWidth: 2 }}
            activeDot={{ r: 6, strokeWidth: 2 }}
            type="monotone"
          />
        )
      ))}
    </ComposedChart>
  )

  const renderChart = () => {
    switch (type) {
      case 'line':
        return renderLineChart()
      case 'area':
        return renderAreaChart()
      case 'horizontalBar':
        return renderBarChart()
      case 'composed':
        return renderComposedChart()
      case 'bar':
      default:
        return renderBarChart()
    }
  }

  return (
    <div className={`card ${className}`} style={{ height: `${height}px`, display: 'flex', flexDirection: 'column' }}>
      <div className="card-header">
        <div>
          <h3 className="font-semibold">{title}</h3>
          {subtitle && <p className="text-sm text-var(--color-text-muted)">{subtitle}</p>}
        </div>
      </div>
      <div className="card-body flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          {renderChart()}
        </ResponsiveContainer>
      </div>
    </div>
  )
}