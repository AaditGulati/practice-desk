import { Badge } from '@/components/ui/Badge'

export function CacheBadge({ hit }: { hit?: boolean | null }) {
  if (hit === true) return <Badge tone="green">Cache HIT</Badge>
  if (hit === false) return <Badge tone="blue">Cache MISS</Badge>
  return null
}
