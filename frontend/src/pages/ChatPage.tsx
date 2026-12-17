import { useEffect, useRef, useState, type FormEvent } from 'react'
import { PaperPlaneTilt } from '@phosphor-icons/react'
import { FadeIn } from '@/components/FadeIn'
import { ChatMessages } from '@/components/chat/ChatMessages'
import { CitationViewer } from '@/components/chat/CitationViewer'
import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/EmptyState'
import { Select } from '@/components/ui/Select'
import { Spinner } from '@/components/ui/Spinner'
import { useWorkspace } from '@/context/WorkspaceContext'
import { ApiError, chatApi, documentsApi } from '@/lib/api'
import type { ChatMessage, CitationRef, DocumentSummary } from '@/lib/types'

export function ChatPage() {
  const { firmId, clientId, client, chatEpoch } = useWorkspace()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [question, setQuestion] = useState('')
  const [scope, setScope] = useState<'all' | string>('all')
  const [readyDocs, setReadyDocs] = useState<DocumentSummary[]>([])
  const [loading, setLoading] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [citation, setCitation] = useState<CitationRef | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  // Reset chat UI when client changes (Milestone 5)
  useEffect(() => {
    setMessages([])
    setSessionId(null)
    setQuestion('')
    setScope('all')
    setError(null)
    setCitation(null)
  }, [clientId, chatEpoch])

  useEffect(() => {
    if (!firmId || !clientId) return
    let cancelled = false
    ;(async () => {
      setLoading(true)
      try {
        const [docs, sessions] = await Promise.all([
          documentsApi.list(firmId, clientId),
          chatApi.listSessions(firmId, clientId),
        ])
        if (cancelled) return
        setReadyDocs(docs.filter((d) => d.status.toLowerCase() === 'ready'))
        const session = sessions[0] || (await chatApi.createSession(firmId, clientId))
        if (cancelled) return
        setSessionId(session.id)
        if (session.id && session.id !== 'default') {
          const msgs = await chatApi.listMessages(firmId, clientId, session.id)
          if (!cancelled) setMessages(msgs)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load chat')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [firmId, clientId, chatEpoch])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!firmId || !clientId || !question.trim() || sending) return
    const q = question.trim()
    const userMsg: ChatMessage = {
      id: `local-${Date.now()}`,
      role: 'user',
      content: q,
      scope,
    }
    setMessages((prev) => [...prev, userMsg])
    setQuestion('')
    setSending(true)
    setError(null)
    try {
      const reply = await chatApi.ask(firmId, clientId, {
        question: q,
        scope,
        document_id: scope === 'all' ? null : scope,
        session_id: sessionId,
      })
      setMessages((prev) => [
        ...prev,
        {
          ...reply,
          id: reply.id || `assistant-${Date.now()}`,
          role: reply.role || 'assistant',
        },
      ])
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Chat request failed')
      setMessages((prev) => prev.filter((m) => m.id !== userMsg.id))
      setQuestion(q)
    } finally {
      setSending(false)
    }
  }

  if (!firmId || !clientId) {
    return (
      <EmptyState
        title="Select a client"
        description="Chat is scoped to the active client. Switching clients clears this conversation."
      />
    )
  }

  return (
    <div className="flex h-[calc(100vh-8.5rem)] min-h-[480px] flex-col gap-4">
      <FadeIn>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="font-serif text-2xl tracking-tight text-ink">Chat</h1>
            <p className="mt-1 text-sm text-muted">
              Grounded Q&A for {client?.name}. Citations open the source page and passage.
            </p>
          </div>
          <div className="w-full max-w-xs sm:w-64">
            <Select
              label="Scope"
              value={scope}
              onChange={(e) => setScope(e.target.value)}
              options={[
                { value: 'all', label: 'All Ready documents' },
                ...readyDocs.map((d) => ({ value: d.id, label: d.filename })),
              ]}
            />
          </div>
        </div>
      </FadeIn>

      <FadeIn delayMs={60} className="panel flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="flex min-h-0 flex-1 flex-col p-4">
          {loading ? (
            <div className="flex flex-1 items-center justify-center gap-2 text-sm text-muted">
              <Spinner /> Loading session…
            </div>
          ) : (
            <>
              <ChatMessages messages={messages} onOpenCitation={setCitation} />
              {sending ? (
                <div className="flex items-center gap-2 px-1 py-2 text-xs text-muted">
                  <Spinner /> Retrieving answer…
                </div>
              ) : null}
              <div ref={bottomRef} />
            </>
          )}
        </div>

        <form onSubmit={onSubmit} className="border-t border-line p-4">
          {error ? <p className="mb-2 text-sm text-pale-red-text">{error}</p> : null}
          <div className="flex gap-2">
            <input
              className="input-field flex-1"
              placeholder="Ask a question about these documents…"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              disabled={sending}
            />
            <Button type="submit" disabled={sending || !question.trim()}>
              <PaperPlaneTilt size={16} weight="bold" />
              Ask
            </Button>
          </div>
          <p className="mt-2 text-[11px] text-muted">
            {readyDocs.length} Ready document{readyDocs.length === 1 ? '' : 's'} in scope.
            Cache HIT/MISS appears on assistant replies when provided by the API.
          </p>
        </form>
      </FadeIn>

      <CitationViewer citation={citation} onClose={() => setCitation(null)} />
    </div>
  )
}
