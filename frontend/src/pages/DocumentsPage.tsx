import { FadeIn } from '@/components/FadeIn'
import { DocumentTable } from '@/components/documents/DocumentTable'
import { UploadDropzone } from '@/components/documents/UploadDropzone'
import { EmptyState } from '@/components/ui/EmptyState'
import { useWorkspace } from '@/context/WorkspaceContext'
import { documentsApi } from '@/lib/api'
import { useDocumentListPolling } from '@/hooks/useDocumentPolling'

export function DocumentsPage() {
  const { firmId, clientId, client } = useWorkspace()
  const { docs, loading, error, reload } = useDocumentListPolling(firmId, clientId)

  if (!firmId || !clientId) {
    return (
      <EmptyState
        title="Select a client"
        description="Documents are scoped to the active client workspace."
      />
    )
  }

  return (
    <div className="space-y-8">
      <FadeIn>
        <div>
          <h1 className="font-serif text-2xl tracking-tight text-ink">Documents</h1>
          <p className="mt-1 text-sm text-muted">
            Upload and inspect files for {client?.name}. Status updates while Queued or Processing.
          </p>
        </div>
      </FadeIn>

      <FadeIn delayMs={60}>
        <UploadDropzone
          onUpload={async (files) => {
            const result = await documentsApi.upload(firmId, clientId, files)
            await reload()
            return result
          }}
        />
      </FadeIn>

      {error ? <p className="text-sm text-pale-red-text">{error}</p> : null}

      <FadeIn delayMs={120}>
        <DocumentTable
          docs={docs}
          loading={loading}
          onRetry={async (id) => {
            await documentsApi.retry(id)
            await reload()
          }}
        />
      </FadeIn>
    </div>
  )
}
