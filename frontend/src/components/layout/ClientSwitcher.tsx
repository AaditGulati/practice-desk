import { UsersThree } from '@phosphor-icons/react'
import { useWorkspace } from '@/context/WorkspaceContext'

export function ClientSwitcher() {
  const { clients, clientId, setClientId, client } = useWorkspace()

  if (!clients.length) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted">
        <UsersThree size={16} weight="bold" />
        No client
      </div>
    )
  }

  return (
    <label className="flex min-w-0 items-center gap-2">
      <UsersThree size={16} weight="bold" className="shrink-0 text-muted" />
      <span className="sr-only">Active client</span>
      <select
        className="max-w-[180px] truncate rounded-btn border border-line bg-surface px-2 py-1.5 text-sm font-medium text-ink outline-none focus:border-ink/30"
        value={clientId || ''}
        onChange={(e) => setClientId(e.target.value)}
        title={client?.name}
      >
        {clients.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </select>
    </label>
  )
}
