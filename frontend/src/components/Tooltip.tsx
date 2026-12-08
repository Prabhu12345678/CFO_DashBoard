import React from 'react'

interface TooltipProps {
  children: React.ReactElement
  content: React.ReactNode
  position?: 'top' | 'bottom' | 'left' | 'right'
}

export function Tooltip({ children, content, position = 'top' }: TooltipProps) {
  const [visible, setVisible] = React.useState(false)

  return (
    <div
      className="relative inline-block"
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
      onFocus={() => setVisible(true)}
      onBlur={() => setVisible(false)}
    >
      {React.cloneElement(children, {
        'aria-describedby': visible ? 'tooltip' : undefined,
      })}

      {visible && (
        <div
          id="tooltip"
          role="tooltip"
          className={`absolute z-50 px-3 py-2 text-xs text-white bg-var(--color-primary) rounded-md shadow-lg whitespace-nowrap ${
            position === 'top' ? 'bottom-full left-1/2 -translate-x-1/2 mb-2' :
            position === 'bottom' ? 'top-full left-1/2 -translate-x-1/2 mt-2' :
            position === 'left' ? 'right-full top-1/2 -translate-y-1/2 mr-2' :
            'left-full top-1/2 -translate-y-1/2 ml-2'
          }`}
        >
          {content}
          <div
            className={`absolute w-0 h-0 border-4 ${
              position === 'top' ? 'bottom-[-8px] left-1/2 -translate-x-1/2 border-t-var(--color-primary) border-l-transparent border-r-transparent' :
              position === 'bottom' ? 'top-[-8px] left-1/2 -translate-x-1/2 border-b-var(--color-primary) border-l-transparent border-r-transparent' :
              position === 'left' ? 'left-[-8px] top-1/2 -translate-y-1/2 border-l-var(--color-primary) border-t-transparent border-b-transparent' :
              'right-[-8px] top-1/2 -translate-y-1/2 border-r-var(--color-primary) border-t-transparent border-b-transparent'
            }`}
            aria-hidden="true"
          />
        </div>
      )}
    </div>
  )
}