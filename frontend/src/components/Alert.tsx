import React from 'react'
import { X, AlertCircle, CheckCircle, Info, AlertTriangle } from 'lucide-react'

interface AlertProps {
  type: 'error' | 'success' | 'warning' | 'info'
  message: string
  onDismiss?: () => void
  title?: string
}

const typeConfig = {
  error: {
    icon: AlertCircle,
    iconClass: 'text-var(--color-danger)',
    bgClass: 'bg-var(--color-danger)/10 border-var(--color-danger)/20',
    title: 'Error',
  },
  success: {
    icon: CheckCircle,
    iconClass: 'text-var(--color-success)',
    bgClass: 'bg-var(--color-success)/10 border-var(--color-success)/20',
    title: 'Success',
  },
  warning: {
    icon: AlertTriangle,
    iconClass: 'text-var(--color-warning)',
    bgClass: 'bg-var(--color-warning)/10 border-var(--color-warning)/20',
    title: 'Warning',
  },
  info: {
    icon: Info,
    iconClass: 'text-var(--color-info)',
    bgClass: 'bg-var(--color-info)/10 border-var(--color-info)/20',
    title: 'Information',
  },
}

export function Alert({ type, message, onDismiss, title }: AlertProps) {
  const config = typeConfig[type]
  const Icon = config.icon

  return (
    <div
      className={`flex items-start gap-3 p-4 rounded-lg border ${config.bgClass}`}
      role="alert"
      aria-live={type === 'error' ? 'assertive' : 'polite'}
    >
      <Icon className={`w-5 h-5 flex-shrink-0 mt-0.5 ${config.iconClass}`} aria-hidden="true" />
      <div className="flex-1 min-w-0">
        {(title || config.title) && (
          <h4 className="font-semibold text-sm mb-1">{title || config.title}</h4>
        )}
        <p className="text-sm text-var(--color-text)">{message}</p>
      </div>
      {onDismiss && (
        <button
          onClick={onDismiss}
          className="btn-ghost p-1 flex-shrink-0 text-var(--color-text-muted) hover:text-var(--color-text)"
          aria-label="Dismiss"
        >
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  )
}

export function Toast({
  type,
  message,
  onClose,
  duration = 5000
}: AlertProps & { onClose: () => void; duration?: number }) {
  React.useEffect(() => {
    const timer = setTimeout(onClose, duration)
    return () => clearTimeout(timer)
  }, [onClose, duration])

  return (
    <div className="fixed bottom-4 right-4 z-50 animate-slide-in">
      <Alert type={type} message={message} onDismiss={onClose} />
    </div>
  )
}

// Toast container for managing multiple toasts
interface ToastItem {
  id: string
  type: 'error' | 'success' | 'warning' | 'info'
  message: string
  title?: string
}

interface ToastContainerProps {
  toasts: ToastItem[]
  onRemove: (id: string) => void
}

export function ToastContainer({ toasts, onRemove }: ToastContainerProps) {
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2" aria-live="polite">
      {toasts.map((toast) => (
        <Alert
          key={toast.id}
          type={toast.type}
          message={toast.message}
          title={toast.title}
          onDismiss={() => onRemove(toast.id)}
        />
      ))}
    </div>
  )
}