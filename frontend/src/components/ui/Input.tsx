import type { InputHTMLAttributes, ReactNode } from 'react'

type Props = InputHTMLAttributes<HTMLInputElement> & {
  label?: string
  hint?: ReactNode
  error?: string
}

export function Input({ label, hint, error, className = '', id, ...rest }: Props) {
  const inputId = id || rest.name
  return (
    <div className="w-full">
      {label ? (
        <label htmlFor={inputId} className="label">
          {label}
        </label>
      ) : null}
      <input id={inputId} className={`input-field ${error ? 'border-pale-red-text' : ''} ${className}`} {...rest} />
      {error ? <p className="mt-1 text-xs text-pale-red-text">{error}</p> : null}
      {hint && !error ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </div>
  )
}
