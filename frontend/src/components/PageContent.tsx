import React from 'react'

interface PageContentProps {
  children: React.ReactNode
}

export function PageContent({ children }: PageContentProps) {
  return (
    <main className="page-content" role="main">
      {children}
    </main>
  )
}