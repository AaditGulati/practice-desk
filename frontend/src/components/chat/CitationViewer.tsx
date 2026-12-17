import { useEffect, useState } from 'react'
import { citationsApi, documentsApi } from '@/lib/api'
import type { BBox, CitationDetail, CitationRef } from '@/lib/types'
import { Modal } from '@/components/ui/Modal'
import { Spinner } from '@/components/ui/Spinner'
import { Badge } from '@/components/ui/Badge'

type Props = {
  citation: CitationRef | null
  onClose: () => void
}

function HighlightOverlay({ bbox }: { bbox: BBox }) {
  const style = bbox.normalized
    ? {
        left: `${bbox.x * 100}%`,
        top: `${bbox.y * 100}%`,
        width: `${bbox.width * 100}%`,
        height: `${bbox.height * 100}%`,
      }
    : {
        left: bbox.x,
        top: bbox.y,
        width: bbox.width,
        height: bbox.height,
      }

  return (
    <div
      className="pointer-events-none absolute border-2 border-pale-yellow-text/80 bg-pale-yellow-bg/40"
      style={style}
    />
  )
}

export function CitationViewer({ citation, onClose }: Props) {
  const [detail, setDetail] = useState<CitationDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [imgFailed, setImgFailed] = useState(false)

  useEffect(() => {
    if (!citation) {
      setDetail(null)
      return
    }
    let cancelled = false
    setLoading(true)
    setError(null)
    setImgFailed(false)
    ;(async () => {
      try {
        const full = await citationsApi.get(citation.id)
        if (!cancelled) setDetail({ ...citation, ...full })
      } catch {
        if (!cancelled) setDetail(citation)
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [citation])

  const open = Boolean(citation)
  const page = detail?.page ?? citation?.page ?? 1
  const documentId = detail?.document_id || citation?.document_id
  const bbox = detail?.bbox || citation?.bbox
  const passage = detail?.passage || citation?.passage
  const imageUrl =
    documentId && page
      ? documentsApi.pageImageUrl(documentId, Number(page))
      : null

  return (
    <Modal open={open} onClose={onClose} title="Citation" wide>
      {loading ? (
        <div className="flex items-center gap-2 text-sm text-muted">
          <Spinner /> Loading citation…
        </div>
      ) : error ? (
        <p className="text-sm text-pale-red-text">{error}</p>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          <div>
            <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted">
              {detail?.document_filename || citation?.document_filename ? (
                <span className="font-medium text-ink">
                  {detail?.document_filename || citation?.document_filename}
                </span>
              ) : null}
              {page != null ? <Badge tone="neutral">Page {page}</Badge> : null}
            </div>
            <div className="panel relative overflow-hidden bg-canvas">
              {imageUrl && !imgFailed ? (
                <div className="relative">
                  <img
                    src={imageUrl}
                    alt={`Page ${page}`}
                    className="block w-full"
                    onError={() => setImgFailed(true)}
                  />
                  {bbox ? <HighlightOverlay bbox={bbox} /> : null}
                </div>
              ) : (
                <div className="flex min-h-[200px] items-center justify-center px-4 py-10 text-center text-sm text-muted">
                  {bbox
                    ? 'Page preview unavailable. Bounding box data is present for this citation.'
                    : 'No page image for this citation.'}
                  {bbox ? (
                    <pre className="mt-3 w-full overflow-auto rounded-btn bg-surface p-3 text-left font-mono text-[11px] text-muted">
                      {JSON.stringify(bbox, null, 2)}
                    </pre>
                  ) : null}
                </div>
              )}
            </div>
          </div>
          <div>
            <h3 className="label">Passage</h3>
            <div className="panel max-h-[420px] overflow-auto p-4 text-sm leading-relaxed text-ink">
              {passage || 'No passage text available for this citation.'}
            </div>
          </div>
        </div>
      )}
    </Modal>
  )
}
