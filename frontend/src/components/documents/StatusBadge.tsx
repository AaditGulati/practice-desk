import { Badge } from '@/components/ui/Badge'

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase()
  let tone: 'green' | 'yellow' | 'red' | 'blue' | 'neutral' = 'neutral'
  if (s === 'ready') tone = 'green'
  else if (s === 'queued') tone = 'blue'
  else if (s === 'processing') tone = 'yellow'
  else if (s === 'failed') tone = 'red'
  return <Badge tone={tone}>{status}</Badge>
}

export function StageBadge({ stage }: { stage?: string | null }) {
  if (!stage) return <span className="text-xs text-muted">—</span>
  return <Badge tone="neutral">{stage}</Badge>
}
