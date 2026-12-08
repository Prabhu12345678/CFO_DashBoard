import React from 'react'
import {
  LayoutDashboard,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react'

interface NavItem {
  id: string
  label: string
  icon: React.ComponentType<{ className?: string }>
}

interface SidebarProps {
  open: boolean
  collapsed: boolean
  onClose: () => void
  onToggleCollapse: () => void
  navItems: NavItem[]
  activeTab: string
  onTabChange: (tab: any) => void
}

export function Sidebar({
  open,
  collapsed,
  onClose,
  onToggleCollapse,
  navItems,
  activeTab,
  onTabChange
}: SidebarProps) {
  return (
    <>
      {/* Overlay for mobile */}
      <div
        className={`fixed inset-0 bg-black/50 z-40 transition-opacity ${open ? 'opacity-100' : 'opacity-0 pointer-events-none'}`}
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Sidebar */}
      <aside
        className={`sidebar ${collapsed ? 'collapsed' : ''} ${open ? 'open' : ''}`}
        role="navigation"
        aria-label="Main navigation"
      >
        {/* Logo/Brand */}
        <div className="flex items-center justify-between h-16 px-4 border-b border-var(--color-border)">
          {!collapsed && (
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 bg-var(--color-accent) rounded-lg flex items-center justify-center">
                <LayoutDashboard className="w-5 h-5 text-white" />
              </div>
              <span className="font-semibold text-lg">CFO Dashboard</span>
            </div>
          )}
          <button
            className="btn-ghost p-2"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="w-5 h-5" /> : <ChevronLeft className="w-5 h-5" />}
          </button>
        </div>

        {/* Navigation */}
        <nav className="flex-1 py-4 px-2 overflow-y-auto" aria-label="Dashboard sections">
          <ul className="space-y-1" role="list">
            {navItems.map((item) => {
              const isActive = activeTab === item.id
              const Icon = item.icon
              return (
                <li key={item.id}>
                  <button
                    role="tab"
                    aria-selected={isActive}
                    aria-controls={`panel-${item.id}`}
                    id={`tab-${item.id}`}
                    onClick={() => onTabChange(item.id)}
                    className={`sidebar-nav-btn ${isActive ? 'active' : ''} ${collapsed ? 'justify-center' : ''}`}
                    title={collapsed ? item.label : undefined}
                  >
                    <Icon className="w-5 h-5 flex-shrink-0" aria-hidden="true" />
                    {!collapsed && <span className="font-medium">{item.label}</span>}
                  </button>
                </li>
              )
            })}
          </ul>
        </nav>

        {/* Footer */}
        <div className="p-4 border-t border-var(--color-border)">
          {!collapsed && (
            <div className="text-xs text-var(--color-text-light) text-center">
              Insurance Analytics Platform
            </div>
          )}
        </div>
      </aside>
    </>
  )
}