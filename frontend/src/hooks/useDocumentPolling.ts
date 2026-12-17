import { useEffect, useRef, useState } from 'react'
import { documentsApi, isActiveStatus } from '@/lib/api'
import type { DocumentDetail, DocumentSummary } from '@/lib/types'

const INTERVAL_MS = 2500

export function useDocumentListPolling(
  firmId: string | null,
  clientId: string | null,
  enabled = true,
) {
  const [docs, setDocs] = useState<DocumentSummary[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const timer = useRef<number | null>(null)

  const load = async (silent = false) => {
    if (!firmId || !clientId) {
      setDocs([])
      return
    }
    if (!silent) setLoading(true)
    try {
      const list = await documentsApi.list(firmId, clientId)
      setDocs(list)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load documents')
    } finally {
      if (!silent) setLoading(false)
    }
  }

  useEffect(() => {
    void load(false)
  }, [firmId, clientId]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!enabled || !firmId || !clientId) return

    const needsPoll = docs.some((d) => isActiveStatus(d.status))
    if (!needsPoll) {
      if (timer.current) {
        window.clearInterval(timer.current)
        timer.current = null
      }
      return
    }

    timer.current = window.setInterval(() => {
      void load(true)
    }, INTERVAL_MS)

    return () => {
      if (timer.current) {
        window.clearInterval(timer.current)
        timer.current = null
      }
    }
  }, [docs, enabled, firmId, clientId]) // eslint-disable-line react-hooks/exhaustive-deps

  return { docs, setDocs, loading, error, reload: () => load(false) }
}

export function useDocumentDetailPolling(documentId: string | undefined, enabled = true) {
  const [doc, setDoc] = useState<DocumentDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!documentId) return
    let cancelled = false
    let timer: number | null = null

    const tick = async (silent = false) => {
      if (!silent) setLoading(true)
      try {
        const detail = await documentsApi.get(documentId)
        if (cancelled) return
        setDoc(detail)
        setError(null)
        if (enabled && isActiveStatus(detail.status)) {
          timer = window.setTimeout(() => void tick(true), INTERVAL_MS)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load document')
        }
      } finally {
        if (!cancelled && !silent) setLoading(false)
      }
    }

    void tick(false)
    return () => {
      cancelled = true
      if (timer) window.clearTimeout(timer)
    }
  }, [documentId, enabled])

  return { doc, setDoc, loading, error }
}
