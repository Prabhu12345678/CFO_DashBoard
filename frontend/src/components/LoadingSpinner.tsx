interface LoadingSpinnerProps {
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

export function LoadingSpinner({ size = 'md', className = '' }: LoadingSpinnerProps) {
  const sizeClasses = {
    sm: 'w-4 h-4 border-1.5',
    md: 'w-8 h-8 border-2',
    lg: 'w-12 h-12 border-2',
  }

  return (
    <div
      className={`spinner ${sizeClasses[size]} ${className}`}
      role="status"
      aria-label="Loading"
    >
      <span className="sr-only">Loading...</span>
    </div>
  )
}

export function LoadingOverlay({ message = 'Loading...' }: { message?: string }) {
  return (
    <div className="fixed inset-0 bg-var(--color-bg)/80 backdrop-blur-sm flex items-center justify-center z-50">
      <div className="bg-var(--color-bg-card) rounded-lg p-8 text-center shadow-lg">
        <LoadingSpinner size="lg" className="mx-auto mb-4" />
        <p className="text-var(--color-text-muted)">{message}</p>
      </div>
    </div>
  )
}

export function Skeleton({ className = '', variant = 'text' }: { className?: string; variant?: 'text' | 'circular' | 'rectangular' }) {
  const baseClass = 'skeleton'
  const variantClasses = {
    text: 'h-4 w-full',
    circular: 'w-12 h-12 rounded-full',
    rectangular: 'w-full h-16 rounded-lg',
  }

  return (
    <div className={`${baseClass} ${variantClasses[variant]} ${className}`} aria-hidden="true" />
  )
}

export function SkeletonCard() {
  return (
    <div className="card">
      <div className="card-header">
        <Skeleton variant="text" className="w-1/4" />
      </div>
      <div className="card-body">
        <Skeleton variant="rectangular" />
      </div>
    </div>
  )
}

export function SkeletonKPI() {
  return (
    <div className="kpi-tile">
      <div className="kpi-tile-header">
        <Skeleton variant="text" className="w-1/3" />
      </div>
      <Skeleton variant="text" className="w-1/2 h-8" />
      <Skeleton variant="text" className="w-1/4 h-4 mt-2" />
    </div>
  )
}

export function SkeletonTable({ rows = 5, columns = 4 }: { rows?: number; columns?: number }) {
  return (
    <div className="card">
      <div className="card-header">
        <Skeleton variant="text" className="w-1/4" />
      </div>
      <div className="card-body">
        <div className="table-container">
          <table className="table">
            <thead>
              <tr>
                {Array.from({ length: columns }).map((_, i) => (
                  <th key={i}><Skeleton variant="text" className="w-full" /></th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: rows }).map((_, rowIndex) => (
                <tr key={rowIndex}>
                  {Array.from({ length: columns }).map((_, colIndex) => (
                    <td key={colIndex}><Skeleton variant="text" className="w-full h-4" /></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}