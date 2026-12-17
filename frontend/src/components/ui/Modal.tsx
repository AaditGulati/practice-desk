import { useEffect, type ReactNode } from 'react'
import { X } from '@phosphor-icons/react'

type Props = {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  wide?: boolean
}

export function Modal({ open, onClose, title, children, wide }: Props) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-stretch justify-end sm:items-center sm:justify-center">
      <button
        type="button"
        aria-label="Close overlay"
        className="absolute inset-0 bg-ink/20"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        className={`relative z-10 flex max-h-[100vh] w-full flex-col border border-line bg-surface shadow-soft animate-fadeUp sm:max-h-[90vh] sm:rounded-panel ${
          wide ? 'sm:max-w-4xl' : 'sm:max-w-lg'
        }`}
      >
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="font-serif text-lg tracking-tight text-ink">{title}</h2>
          <button type="button" className="btn-ghost p-1" onClick={onClose} aria-label="Close">
            <X size={18} weight="bold" />
          </button>
        </div>
        <div className="overflow-auto p-5">{children}</div>
      </div>
    </div>
  )
}
