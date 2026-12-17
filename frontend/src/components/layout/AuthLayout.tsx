import type { ReactNode } from 'react'
import { FadeIn } from '@/components/FadeIn'

export function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: string
  children: ReactNode
}) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <FadeIn className="w-full max-w-md">
        <div className="mb-8 text-center">
          <p className="font-serif text-2xl font-semibold tracking-tight text-ink">Practice Desk</p>
          <h1 className="mt-4 font-serif text-xl tracking-tight text-ink">{title}</h1>
          {subtitle ? <p className="mt-2 text-sm text-muted">{subtitle}</p> : null}
        </div>
        <div className="panel p-6 sm:p-8">{children}</div>
      </FadeIn>
    </div>
  )
}
