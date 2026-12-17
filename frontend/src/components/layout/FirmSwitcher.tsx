import { Buildings } from '@phosphor-icons/react'
import { useWorkspace } from '@/context/WorkspaceContext'

export function FirmSwitcher() {
  const { firms, firmId, setFirmId, firm } = useWorkspace()

  if (!firms.length) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted">
        <Buildings size={16} weight="bold" />
        No firm
      </div>
    )
  }

  return (
    <label className="flex min-w-0 items-center gap-2">
      <Buildings size={16} weight="bold" className="shrink-0 text-muted" />
      <span className="sr-only">Active firm</span>
      <select
        className="max-w-[160px] truncate rounded-btn border border-line bg-surface px-2 py-1.5 text-sm font-medium text-ink outline-none focus:border-ink/30"
        value={firmId || ''}
        onChange={(e) => setFirmId(e.target.value)}
        title={firm?.name}
      >
        {firms.map((f) => (
          <option key={f.id} value={f.id}>
            {f.name}
          </option>
        ))}
      </select>
    </label>
  )
}
