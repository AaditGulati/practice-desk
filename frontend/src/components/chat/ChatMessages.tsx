import type { ChatMessage, CitationRef } from '@/lib/types'
import { CacheBadge } from './CacheBadge'
import { Badge } from '@/components/ui/Badge'

type Props = {
  messages: ChatMessage[]
  onOpenCitation: (c: CitationRef) => void
}

export function ChatMessages({ messages, onOpenCitation }: Props) {
  if (!messages.length) {
    return (
      <div className="flex flex-1 items-center justify-center px-6 py-12 text-center">
        <div>
          <p className="font-serif text-xl tracking-tight text-ink">Ask about this client’s documents</p>
          <p className="mt-2 max-w-md text-sm text-muted">
            Answers cite Ready documents only. Switch clients to start a separate conversation.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-1 py-2">
      {messages.map((m, i) => {
        const isUser = m.role === 'user'
        return (
          <div
            key={m.id || `${m.role}-${i}`}
            className={`animate-fadeUp flex ${isUser ? 'justify-end' : 'justify-start'}`}
            style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}
          >
            <div
              className={`max-w-[85%] rounded-panel border border-line px-4 py-3 ${
                isUser ? 'bg-ink text-white' : 'bg-surface text-ink'
              }`}
            >
              <div className="mb-1 flex items-center gap-2">
                <span className={`text-[10px] uppercase tracking-wide ${isUser ? 'text-white/60' : 'text-muted'}`}>
                  {isUser ? 'You' : 'Practice Desk'}
                </span>
                {!isUser ? <CacheBadge hit={m.cache_hit} /> : null}
                {m.scope && m.scope !== 'all' ? <Badge tone="blue">Single doc</Badge> : null}
              </div>
              <p className="whitespace-pre-wrap text-sm leading-relaxed">{m.content}</p>
              {!isUser && m.citations?.length ? (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-line/60 pt-3">
                  {m.citations.map((c, idx) => (
                    <button
                      key={c.id || idx}
                      type="button"
                      onClick={() => onOpenCitation(c)}
                      className="rounded-btn border border-line bg-canvas px-2 py-1 text-left text-xs text-ink transition-transform hover:border-ink/30 active:scale-[0.98]"
                    >
                      <span className="font-medium">[{idx + 1}]</span>{' '}
                      {c.document_filename || c.document_id || 'Source'}
                      {c.page != null ? ` · p.${c.page}` : ''}
                    </button>
                  ))}
                </div>
              ) : null}
            </div>
          </div>
        )
      })}
    </div>
  )
}
