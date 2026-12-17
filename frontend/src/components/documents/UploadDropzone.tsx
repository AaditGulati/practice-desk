import { useCallback, useState, type DragEvent } from 'react'
import { FileArrowUp, SpinnerGap } from '@phosphor-icons/react'
import { Button } from '@/components/ui/Button'
import type { UploadResult } from '@/lib/types'

type Props = {
  onUpload: (files: File[]) => Promise<UploadResult | void>
  disabled?: boolean
}

type Notice = { tone: 'error' | 'info'; text: string }

export function UploadDropzone({ onUpload, disabled }: Props) {
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notices, setNotices] = useState<Notice[]>([])

  const handleFiles = useCallback(
    async (list: FileList | File[]) => {
      const files = Array.from(list)
      if (!files.length) return
      setNotices([])
      setBusy(true)
      try {
        const result = await onUpload(files)
        if (result) {
          const next: Notice[] = []
          const queued = result.documents.filter((d) => !d.deduplicated).length
          if (queued) next.push({ tone: 'info', text: `${queued} file${queued === 1 ? '' : 's'} queued for processing.` })
          for (const d of result.documents.filter((doc) => doc.deduplicated)) {
            next.push({
              tone: 'info',
              text: `${d.filename ?? d.original_filename ?? 'File'} is identical to a document already in this workspace; reused the existing copy.`,
            })
          }
          for (const e of result.errors) {
            next.push({ tone: 'error', text: `${e.filename ?? 'File'}: ${e.detail ?? e.error ?? 'rejected'}` })
          }
          setNotices(next)
        }
      } catch (err) {
        setNotices([{ tone: 'error', text: err instanceof Error ? err.message : 'Upload failed' }])
      } finally {
        setBusy(false)
      }
    },
    [onUpload],
  )

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    if (disabled || busy) return
    void handleFiles(e.dataTransfer.files)
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        if (!disabled) setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      className={`panel flex flex-col items-center justify-center gap-3 px-6 py-10 transition-colors ${
        dragging ? 'border-ink/40 bg-canvas' : ''
      } ${disabled ? 'opacity-60' : ''}`}
    >
      <div className="flex h-10 w-10 items-center justify-center rounded-panel bg-canvas text-ink">
        {busy ? <SpinnerGap size={22} className="animate-spin" /> : <FileArrowUp size={22} weight="bold" />}
      </div>
      <div className="text-center">
        <p className="text-sm font-medium text-ink">Drop documents to upload</p>
        <p className="mt-1 text-xs text-muted">
          PDF, PNG or JPEG · up to 25 MB and 50 pages each · 50 PDFs per client. Processing continues in the
          background.
        </p>
      </div>
      <label>
        <input
          type="file"
          multiple
          accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
          className="hidden"
          disabled={disabled || busy}
          onChange={(e) => {
            if (e.target.files) void handleFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <span className="btn-secondary cursor-pointer">{busy ? 'Uploading…' : 'Choose files'}</span>
      </label>
      {notices.length ? (
        <div className="w-full max-w-xl space-y-1 text-xs">
          {notices.map((n, i) => (
            <p key={i} className={n.tone === 'error' ? 'text-pale-red-text' : 'text-muted'}>
              {n.text}
            </p>
          ))}
          <Button type="button" variant="ghost" className="!px-1 !py-0 text-xs" onClick={() => setNotices([])}>
            dismiss
          </Button>
        </div>
      ) : null}
    </div>
  )
}
