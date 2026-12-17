import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'

type Props = {
  children: ReactNode
  className?: string
  delayMs?: number
}

export function FadeIn({ children, className = '', delayMs = 0 }: Props) {
  const ref = useRef<HTMLDivElement | null>(null)
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const obs = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true)
          obs.disconnect()
        }
      },
      { threshold: 0.08 },
    )
    obs.observe(el)
    return () => obs.disconnect()
  }, [])

  const style: CSSProperties = {
    animationDelay: visible ? `${delayMs}ms` : undefined,
  }

  return (
    <div
      ref={ref}
      className={`${visible ? 'animate-fadeUp' : 'opacity-0 translate-y-3'} ${className}`}
      style={style}
    >
      {children}
    </div>
  )
}
