import { useState } from 'react'
import { Menu, ChevronLeft, ChevronRight, RefreshCw, Bell, User, Sun, Moon } from 'lucide-react'
import { InsightAlert } from '../lib/api'

interface HeaderProps {
  onMenuClick: () => void
  sidebarCollapsed: boolean
  onToggleSidebar: () => void
  lastRefresh: Date | null
  onRefresh: () => void
  loading: boolean
  theme: 'light' | 'dark'
  onToggleTheme: () => void
  alerts?: InsightAlert[]
}

export function Header({
  onMenuClick,
  sidebarCollapsed,
  onToggleSidebar,
  lastRefresh,
  onRefresh,
  loading,
  theme,
  onToggleTheme,
  alerts = [],
}: HeaderProps) {
  const [showAlerts, setShowAlerts] = useState(false)

  return (
    <header className="header" role="banner">
      {/* Left side - Menu toggle */}
      <div className="flex items-center gap-4">
        <button
          className="btn-ghost p-2 lg:hidden"
          onClick={onMenuClick}
          aria-label="Open navigation menu"
        >
          <Menu className="w-5 h-5" />
        </button>

        <button
          className="btn-ghost p-2 hidden lg:flex"
          onClick={onToggleSidebar}
          aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {sidebarCollapsed ? <ChevronRight className="w-5 h-5" /> : <ChevronLeft className="w-5 h-5" />}
        </button>
      </div>

      {/* Center - Title */}
      <div className="hidden md:flex flex-1 justify-center">
        <h1 className="font-semibold text-lg">Insurance CFO Dashboard</h1>
      </div>

      {/* Right side - Actions */}
      <div className="flex items-center gap-2">
        <button
          className="btn btn-secondary btn-sm"
          onClick={onRefresh}
          disabled={loading}
          aria-label="Refresh data"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span className="hidden sm:inline">Refresh</span>
        </button>

        {lastRefresh && (
          <span className="text-sm text-muted hidden md:block">
            Updated {lastRefresh.toLocaleTimeString()}
          </span>
        )}

        <button
          className="btn btn-ghost p-2"
          onClick={onToggleTheme}
          aria-label="Toggle theme"
          title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
        >
          {theme === 'dark' ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
        </button>

        {/* Notifications */}
        <div className="relative">
          <button
            className="btn btn-ghost p-2 relative"
            onClick={() => setShowAlerts(!showAlerts)}
            aria-label="Notifications"
          >
            <Bell className="w-5 h-5" />
            {alerts.length > 0 && (
              <span className="notification-dot" />
            )}
          </button>

          {showAlerts && (
            <div className="notifications-popover">
              <div className="notifications-header">
                <span className="font-semibold text-sm">Variance Alerts ({alerts.length})</span>
                <button className="btn btn-ghost btn-sm" onClick={() => setShowAlerts(false)}>
                  Close
                </button>
              </div>
              <div className="notifications-body">
                {alerts.length === 0 ? (
                  <p className="text-sm text-muted">No active variance alerts.</p>
                ) : (
                  alerts.map((a, idx) => (
                    <div key={idx} className="notification-item">
                      <div className="font-medium text-sm">{a.title}</div>
                      <div className="text-xs text-muted">{a.message}</div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* User badge */}
        <div className="flex items-center gap-2 pl-2">
          <div className="user-avatar">
            <User className="w-4 h-4" />
          </div>
          <span className="hidden md:block font-medium text-sm">CFO User</span>
        </div>
      </div>
    </header>
  )
}
