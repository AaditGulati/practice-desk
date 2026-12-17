import type { ReactNode } from 'react'

type Tone = 'neutral' | 'green' | 'yellow' | 'red' | 'blue'

const tones: Record<Tone, string> = {
  neutral: 'bg-canvas text-muted',
  green: 'bg-pale-green-bg text-pale-green-text',
  yellow: 'bg-pale-yellow-bg text-pale-yellow-text',
  red: 'bg-pale-red-bg text-pale-red-text',
  blue: 'bg-pale-blue-bg text-pale-blue-text',
}

export function Badge({
  tone = 'neutral',
  children,
  className = '',
}: {
  tone?: Tone
  children: ReactNode
  className?: string
}) {
  return <span className={`badge ${tones[tone]} ${className}`}>{children}</span>
}
