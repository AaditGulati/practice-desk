import { Link } from 'react-router-dom'
import { ArrowClockwise } from '@phosphor-icons/react'
import type { DocumentSummary } from '@/lib/types'
import { StageBadge, StatusBadge } from './StatusBadge'
import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/EmptyState'
import { Spinner } from '@/components/ui/Spinner'

type Props = {
  docs: DocumentSummary[]
  loading?: boolean
  onRetry: (id: string) => Promise<void>
}

function formatDate(iso?: string) {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return iso
  }
}

export function DocumentTable({ docs, loading, onRetry }: Props) {
  if (loading && !docs.length) {
    return (
      <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted">
        <Spinner /> Loading documents…
      </div>
    )
  }

  if (!docs.length) {
    return (
      <EmptyState
        title="No documents yet"
        description="Upload invoices, notices, or registers for this client. You can keep working while they process."
      />
    )
  }

  return (
    <div className="panel overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead>
            <tr className="border-b border-line bg-canvas/60 text-xs uppercase tracking-wide text-muted">
              <th className="px-4 py-3 font-medium">File</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Stage</th>
              <th className="px-4 py-3 font-medium">Pages</th>
              <th className="px-4 py-3 font-medium">Updated</th>
              <th className="px-4 py-3 font-medium" />
            </tr>
          </thead>
          <tbody>
            {docs.map((doc, i) => (
              <tr
                key={doc.id}
                className="border-b border-line last:border-0 animate-fadeUp"
                style={{ animationDelay: `${i * 40}ms` }}
              >
                <td className="px-4 py-3">
                  <Link
                    to={`/app/documents/${doc.id}`}
                    className="font-medium text-ink underline-offset-2 hover:underline"
                  >
                    {doc.filename}
                  </Link>
                  {doc.error_message ? (
                    <p className="mt-0.5 max-w-xs truncate text-xs text-pale-red-text">{doc.error_message}</p>
                  ) : null}
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={doc.status} />
                </td>
                <td className="px-4 py-3">
                  <StageBadge stage={doc.failure_stage || doc.stage} />
                </td>
                <td className="px-4 py-3 font-mono text-xs text-muted">{doc.page_count ?? '—'}</td>
                <td className="px-4 py-3 text-xs text-muted">{formatDate(doc.updated_at || doc.created_at)}</td>
                <td className="px-4 py-3 text-right">
                  {doc.status.toLowerCase() === 'failed' ? (
                    <Button
                      type="button"
                      variant="secondary"
                      className="!px-2 !py-1 text-xs"
                      onClick={() => void onRetry(doc.id)}
                    >
                      <ArrowClockwise size={14} weight="bold" />
                      Retry
                    </Button>
                  ) : (
                    <Link to={`/app/documents/${doc.id}`} className="btn-ghost !px-2 !py-1 text-xs">
                      Open
                    </Link>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
