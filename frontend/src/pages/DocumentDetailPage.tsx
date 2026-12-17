import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowClockwise,
  ArrowLeft,
  DownloadSimple,
  Warning,
} from '@phosphor-icons/react'
import { FadeIn } from '@/components/FadeIn'
import { StageBadge, StatusBadge } from '@/components/documents/StatusBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Spinner } from '@/components/ui/Spinner'
import { documentsApi } from '@/lib/api'
import type { ExtractionPayload, PageTranscription } from '@/lib/types'
import { useDocumentDetailPolling } from '@/hooks/useDocumentPolling'
import { useWorkspace } from '@/context/WorkspaceContext'

const RECON_TONES: Record<string, 'green' | 'red' | 'yellow'> = { ok: 'green', mismatch: 'red', partial: 'yellow' }

function normalizeTranscription(
  t: ExtractionPayload['transcription'],
): PageTranscription[] {
  if (!t) return []
  if (typeof t === 'string') return [{ page: 1, text: t }]
  return t
}

export function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const { doc, loading, error, setDoc } = useDocumentDetailPolling(id)
  const [extraction, setExtraction] = useState<ExtractionPayload | null>(null)
  const [extractError, setExtractError] = useState<string | null>(null)
  const [extractLoading, setExtractLoading] = useState(false)
  const [previewPage, setPreviewPage] = useState(1)
  const [tab, setTab] = useState<'fields' | 'tables' | 'text' | 'warnings' | 'recon'>('fields')
  const [retrying, setRetrying] = useState(false)

  const { firmId, clientId, setFirmId, setClientId } = useWorkspace()

  const ready = doc?.status?.toLowerCase() === 'ready'
  const failed = doc?.status?.toLowerCase() === 'failed'
  const pageCount = doc?.page_count || 1

  // Deep links: the header must show the firm and client this document belongs to
  useEffect(() => {
    if (!doc?.firm_id || !doc.client_workspace_id) return
    if (doc.firm_id !== firmId) setFirmId(doc.firm_id)
    else if (doc.client_workspace_id !== clientId) setClientId(doc.client_workspace_id)
  }, [doc?.firm_id, doc?.client_workspace_id, firmId, clientId, setFirmId, setClientId])

  useEffect(() => {
    if (!id || !ready) {
      setExtraction(null)
      return
    }
    let cancelled = false
    setExtractLoading(true)
    setExtractError(null)
    ;(async () => {
      try {
        const data = await documentsApi.extraction(id)
        if (!cancelled) setExtraction(data)
      } catch (err) {
        if (!cancelled) {
          setExtractError(err instanceof Error ? err.message : 'Extraction unavailable')
        }
      } finally {
        if (!cancelled) setExtractLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [id, ready])

  const pages = useMemo(
    () => normalizeTranscription(extraction?.transcription),
    [extraction],
  )

  const pageText = pages.find((p) => p.page === previewPage)?.text || pages[0]?.text

  const onRetry = async () => {
    if (!id) return
    setRetrying(true)
    try {
      const updated = await documentsApi.retry(id)
      setDoc(updated)
    } finally {
      setRetrying(false)
    }
  }

  if (loading && !doc) {
    return (
      <div className="flex items-center gap-2 py-20 text-sm text-muted">
        <Spinner /> Loading document…
      </div>
    )
  }

  if (error && !doc) {
    return (
      <div className="space-y-4">
        <Link to="/app/documents" className="btn-ghost inline-flex !px-0">
          <ArrowLeft size={16} /> Back
        </Link>
        <p className="text-sm text-pale-red-text">{error}</p>
      </div>
    )
  }

  if (!doc || !id) return null

  const tabs = [
    { id: 'fields' as const, label: 'Fields' },
    { id: 'tables' as const, label: 'Tables' },
    { id: 'text' as const, label: 'Transcription' },
    { id: 'warnings' as const, label: 'Warnings' },
    { id: 'recon' as const, label: 'Reconciliation' },
  ]

  return (
    <div className="space-y-6">
      <FadeIn>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <Link to="/app/documents" className="btn-ghost mb-2 inline-flex !px-0 text-xs">
              <ArrowLeft size={14} /> Documents
            </Link>
            <h1 className="font-serif text-2xl tracking-tight text-ink">{doc.filename}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <StatusBadge status={doc.status} />
              <StageBadge stage={doc.failure_stage || doc.stage} />
              {doc.page_count != null ? (
                <Badge tone="neutral">{doc.page_count} pages</Badge>
              ) : null}
            </div>
            {doc.error_message ? (
              <p className="mt-2 text-sm text-pale-red-text">{doc.error_message}</p>
            ) : null}
          </div>
          <div className="flex flex-wrap gap-2">
            <a
              href={documentsApi.fileUrl(id)}
              className="btn-secondary"
              target="_blank"
              rel="noreferrer"
            >
              <DownloadSimple size={16} weight="bold" />
              Original
            </a>
            {ready ? (
              <a href={documentsApi.exportJsonUrl(id)} className="btn-secondary" download>
                <DownloadSimple size={16} weight="bold" />
                JSON
              </a>
            ) : null}
            {failed ? (
              <Button type="button" onClick={() => void onRetry()} disabled={retrying}>
                <ArrowClockwise size={16} weight="bold" />
                {retrying ? 'Retrying…' : 'Retry'}
              </Button>
            ) : null}
          </div>
        </div>
      </FadeIn>

      {!ready && !failed ? (
        <FadeIn delayMs={40}>
          <div className="panel flex items-center gap-3 px-4 py-3 text-sm text-muted">
            <Spinner />
            Document is {doc.status.toLowerCase()}. You can navigate elsewhere; this page will refresh automatically.
          </div>
        </FadeIn>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <FadeIn delayMs={80} className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium text-ink">Preview</h2>
            {pageCount > 1 ? (
              <div className="flex items-center gap-2 text-xs text-muted">
                <button
                  type="button"
                  className="btn-ghost !px-2 !py-1"
                  disabled={previewPage <= 1}
                  onClick={() => setPreviewPage((p) => Math.max(1, p - 1))}
                >
                  Prev
                </button>
                <span className="font-mono">
                  {previewPage}/{pageCount}
                </span>
                <button
                  type="button"
                  className="btn-ghost !px-2 !py-1"
                  disabled={previewPage >= pageCount}
                  onClick={() => setPreviewPage((p) => Math.min(pageCount, p + 1))}
                >
                  Next
                </button>
              </div>
            ) : null}
          </div>
          <div className="panel overflow-hidden bg-canvas">
            <img
              src={documentsApi.pageImageUrl(id, previewPage)}
              alt={`Page ${previewPage}`}
              className="block w-full"
              onError={(e) => {
                ;(e.target as HTMLImageElement).style.display = 'none'
              }}
            />
            {!ready ? (
              <div className="px-4 py-10 text-center text-sm text-muted">
                Page preview available when extraction completes.
              </div>
            ) : null}
          </div>
        </FadeIn>

        <FadeIn delayMs={120} className="space-y-3">
          <div className="flex flex-wrap gap-1 border-b border-line pb-2">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`rounded-btn px-3 py-1.5 text-sm transition-colors ${
                  tab === t.id ? 'bg-canvas font-medium text-ink' : 'text-muted hover:text-ink'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="panel min-h-[320px] p-4">
            {extractLoading ? (
              <div className="flex items-center gap-2 text-sm text-muted">
                <Spinner /> Loading extraction…
              </div>
            ) : extractError ? (
              <p className="text-sm text-pale-red-text">{extractError}</p>
            ) : !ready ? (
              <p className="text-sm text-muted">Extraction results appear when status is Ready.</p>
            ) : (
              <>
                {tab === 'fields' && (
                  <div className="space-y-2">
                    {!extraction?.fields?.length ? (
                      <p className="text-sm text-muted">No fields extracted.</p>
                    ) : (
                      extraction.fields.map((f, i) => (
                        <div
                          key={`${f.name}-${i}`}
                          className="flex items-start justify-between gap-4 border-b border-line py-2 last:border-0"
                        >
                          <div>
                            <p className="text-xs uppercase tracking-wide text-muted">{f.name}</p>
                            <p className="text-sm text-ink">{String(f.value ?? '—')}</p>
                          </div>
                          <div className="text-right text-[10px] text-muted">
                            {f.page != null ? `p.${f.page}` : null}
                            {f.source ? <div>{f.source}</div> : null}
                            {f.confidence != null ? (
                              <div>{Math.round(Number(f.confidence) * 100)}%</div>
                            ) : null}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                )}

                {tab === 'tables' && (
                  <div className="space-y-6">
                    {!extraction?.tables?.length ? (
                      <p className="text-sm text-muted">No tables extracted.</p>
                    ) : (
                      extraction.tables.map((table, ti) => (
                        <div key={ti} className="overflow-x-auto">
                          {table.name ? (
                            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">
                              {table.name}
                            </p>
                          ) : null}
                          <table className="w-full min-w-[400px] text-left text-xs">
                            {table.headers?.length ? (
                              <thead>
                                <tr className="border-b border-line text-muted">
                                  {table.headers.map((h) => (
                                    <th key={h} className="px-2 py-1.5 font-medium">
                                      {h}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                            ) : null}
                            <tbody>
                              {table.rows.map((row, ri) => (
                                <tr key={ri} className="border-b border-line last:border-0">
                                  {row.map((cell, ci) => (
                                    <td key={ci} className="px-2 py-1.5 text-ink">
                                      {cell == null ? '—' : String(cell)}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ))
                    )}
                  </div>
                )}

                {tab === 'text' && (
                  <pre className="max-h-[480px] overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-ink">
                    {pageText || 'No transcription for this page.'}
                  </pre>
                )}

                {tab === 'warnings' && (
                  <div className="space-y-2">
                    {!extraction?.warnings?.length ? (
                      <p className="text-sm text-muted">No warnings.</p>
                    ) : (
                      extraction.warnings.map((w, i) => (
                        <div key={i} className="flex gap-2 rounded-btn bg-pale-yellow-bg px-3 py-2 text-sm text-pale-yellow-text">
                          <Warning size={16} weight="bold" className="mt-0.5 shrink-0" />
                          <div>
                            <p>{w.message}</p>
                            {w.page != null ? <p className="text-xs opacity-80">Page {w.page}</p> : null}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                )}

                {tab === 'recon' && (
                  <div className="space-y-3">
                    {!extraction?.reconciliation ? (
                      <p className="text-sm text-muted">
                        No reconciliation for this document type
                        {extraction?.document_type ? ` (${extraction.document_type.replace(/_/g, ' ')})` : ''}.
                      </p>
                    ) : (
                      <>
                        <div className="flex flex-wrap items-center gap-2 text-sm">
                          <Badge tone={RECON_TONES[extraction.reconciliation.status] ?? 'neutral'}>
                            {extraction.reconciliation.status.replace(/_/g, ' ')}
                          </Badge>
                          {extraction.reconciliation.line_items_sum ? (
                            <span className="font-mono text-xs text-muted">
                              Line items sum {extraction.reconciliation.line_items_sum}
                            </span>
                          ) : null}
                          {extraction.reconciliation.reported_total ? (
                            <span className="font-mono text-xs text-muted">
                              · Printed total {extraction.reconciliation.reported_total}
                            </span>
                          ) : null}
                        </div>
                        {extraction.reconciliation.checks?.length ? (
                          <table className="w-full text-left text-xs">
                            <thead>
                              <tr className="border-b border-line text-muted">
                                <th className="px-2 py-1.5 font-medium">Check</th>
                                <th className="px-2 py-1.5 font-medium">Computed</th>
                                <th className="px-2 py-1.5 font-medium">Printed</th>
                                <th className="px-2 py-1.5 font-medium">Difference</th>
                                <th className="px-2 py-1.5 font-medium">Result</th>
                              </tr>
                            </thead>
                            <tbody>
                              {extraction.reconciliation.checks.map((c, i) => (
                                <tr key={i} className="border-b border-line last:border-0">
                                  <td className="px-2 py-1.5 text-ink">
                                    {c.check.replace(/_/g, ' ')}
                                    {c.page ? ` (p.${c.page})` : ''}
                                  </td>
                                  <td className="px-2 py-1.5 font-mono">{c.computed}</td>
                                  <td className="px-2 py-1.5 font-mono">{c.reported}</td>
                                  <td className="px-2 py-1.5 font-mono">{c.difference}</td>
                                  <td className="px-2 py-1.5">
                                    <Badge tone={c.status === 'ok' ? 'green' : 'red'}>{c.status}</Badge>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        ) : (
                          <p className="text-sm text-muted">Not enough labelled totals to run a check.</p>
                        )}
                        {extraction.reconciliation.note ? (
                          <p className="text-xs text-muted">{extraction.reconciliation.note}</p>
                        ) : null}
                      </>
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        </FadeIn>
      </div>
    </div>
  )
}
