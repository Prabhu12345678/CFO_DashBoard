import React from 'react'

interface Column {
  key: string
  header: string
  type?: 'text' | 'currency' | 'percent' | 'number' | 'badge'
  variant?: 'variance'
  width?: string
}

interface DataTableProps {
  columns: Column[]
  data: Record<string, any>[]
  className?: string
  emptyMessage?: string
}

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

const percentFormatter = (value: number | string) => {
  const num = typeof value === 'string' ? parseFloat(value) : value
  if (isNaN(num)) return '0%'
  return `${num >= 0 ? '+' : ''}${num.toFixed(1)}%`
}

const numberFormatter = (value: number | string) => {
  const num = typeof value === 'string' ? parseFloat(value) : value
  if (isNaN(num)) return '0'
  return new Intl.NumberFormat('en-US').format(num)
}

const badgeVariantMap: Record<string, string> = {
  Active: 'badge-success',
  Inactive: 'badge-neutral',
  Pending: 'badge-warning',
  Cancelled: 'badge-danger',
  Expired: 'badge-neutral',
}

export function DataTable({ columns, data, className = '', emptyMessage = 'No data available' }: DataTableProps) {
  if (!data || data.length === 0) {
    return (
      <div className={`table-container ${className}`}>
        <div className="card-body py-12 text-center text-var(--color-text-muted)">
          {emptyMessage}
        </div>
      </div>
    )
  }

  return (
    <div className={`table-container ${className}`}>
      <table className="table" role="table">
        <thead>
          <tr>
            {columns.map((col) => {
              const isNumeric = col.type === 'currency' || col.type === 'percent' || col.type === 'number'
              return (
                <th
                  key={col.key}
                  className={isNumeric ? 'numeric' : undefined}
                  style={{ width: col.width }}
                  scope="col"
                >
                  {col.header}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>
          {data.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {columns.map((col) => {
                const value = row[col.key]
                const numericVal = typeof value === 'number' ? value : parseFloat(value)
                let formattedValue: React.ReactNode = value ?? '—'
                let cellClass = ''

                if (col.type === 'currency') {
                  formattedValue = currencyFormatter(value)
                  cellClass = 'numeric'
                  if (col.variant === 'variance' && !isNaN(numericVal)) {
                    cellClass += numericVal >= 0 ? ' positive' : ' negative'
                  }
                } else if (col.type === 'percent') {
                  formattedValue = percentFormatter(value)
                  cellClass = 'numeric'
                  if (!isNaN(numericVal)) {
                    cellClass += numericVal >= 0 ? ' positive' : ' negative'
                  }
                } else if (col.type === 'number') {
                  formattedValue = numberFormatter(value)
                  cellClass = 'numeric'
                } else if (col.type === 'badge') {
                  const variant = badgeVariantMap[value] || 'badge-neutral'
                  formattedValue = <span className={`badge ${variant}`}>{value}</span>
                }

                return (
                  <td
                    key={col.key}
                    className={cellClass}
                    title={typeof formattedValue === 'string' ? formattedValue : undefined}
                  >
                    {formattedValue}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}