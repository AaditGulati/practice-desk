import { useEffect, useState, type FormEvent } from 'react'
import { Plus, UserPlus } from '@phosphor-icons/react'
import { FadeIn } from '@/components/FadeIn'
import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/EmptyState'
import { Input } from '@/components/ui/Input'
import { Modal } from '@/components/ui/Modal'
import { Select } from '@/components/ui/Select'
import { Spinner } from '@/components/ui/Spinner'
import { useWorkspace } from '@/context/WorkspaceContext'
import { ApiError, clientsApi } from '@/lib/api'
import type { ClientMember } from '@/lib/types'

export function ClientsPage() {
  const { firmId, firm, clients, clientId, setClientId, refreshClients } = useWorkspace()
  const [name, setName] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [memberClientId, setMemberClientId] = useState<string | null>(null)
  const [memberEmail, setMemberEmail] = useState('')
  const [memberRole, setMemberRole] = useState('accountant')
  const [members, setMembers] = useState<ClientMember[]>([])
  const [memberBusy, setMemberBusy] = useState(false)
  const [memberError, setMemberError] = useState<string | null>(null)

  useEffect(() => {
    if (!firmId || !memberClientId) return
    let cancelled = false
    ;(async () => {
      try {
        const list = await clientsApi.listMembers(firmId, memberClientId)
        if (!cancelled) setMembers(list)
      } catch {
        if (!cancelled) setMembers([])
      }
    })()
    return () => {
      cancelled = true
    }
  }, [firmId, memberClientId])

  const onCreate = async (e: FormEvent) => {
    e.preventDefault()
    if (!firmId || !name.trim()) return
    setCreating(true)
    setError(null)
    try {
      const created = await clientsApi.create(firmId, name.trim())
      await refreshClients(firmId)
      setClientId(created.id)
      setName('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create client')
    } finally {
      setCreating(false)
    }
  }

  const onAddMember = async (e: FormEvent) => {
    e.preventDefault()
    if (!firmId || !memberClientId) return
    setMemberBusy(true)
    setMemberError(null)
    try {
      await clientsApi.addMember(firmId, memberClientId, memberEmail.trim(), memberRole)
      const list = await clientsApi.listMembers(firmId, memberClientId)
      setMembers(list)
      setMemberEmail('')
    } catch (err) {
      setMemberError(err instanceof ApiError ? err.message : 'Could not add member')
    } finally {
      setMemberBusy(false)
    }
  }

  if (!firmId) {
    return <EmptyState title="No firm selected" description="Create or select a firm to manage clients." />
  }

  return (
    <div className="space-y-8">
      <FadeIn>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="font-serif text-2xl tracking-tight text-ink">Clients</h1>
            <p className="mt-1 text-sm text-muted">
              Workspaces under {firm?.name}. Active client drives documents and chat.
            </p>
          </div>
        </div>
      </FadeIn>

      <FadeIn delayMs={60}>
        <form onSubmit={onCreate} className="panel flex flex-col gap-3 p-4 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Input
              label="New client"
              name="client_name"
              placeholder="e.g. Acme Traders LLP"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>
          <Button type="submit" disabled={creating || !name.trim()}>
            <Plus size={16} weight="bold" />
            {creating ? 'Creating…' : 'Create'}
          </Button>
        </form>
        {error ? <p className="mt-2 text-sm text-pale-red-text">{error}</p> : null}
      </FadeIn>

      <FadeIn delayMs={120}>
        {!clients.length ? (
          <div className="panel">
            <EmptyState
              title="No clients yet"
              description="Create a client workspace to upload documents and run grounded chat."
            />
          </div>
        ) : (
          <div className="panel overflow-hidden">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-line bg-canvas/60 text-xs uppercase tracking-wide text-muted">
                  <th className="px-4 py-3 font-medium">Name</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium" />
                </tr>
              </thead>
              <tbody>
                {clients.map((c, i) => (
                  <tr
                    key={c.id}
                    className="border-b border-line last:border-0 animate-fadeUp"
                    style={{ animationDelay: `${i * 40}ms` }}
                  >
                    <td className="px-4 py-3 font-medium text-ink">{c.name}</td>
                    <td className="px-4 py-3">
                      {c.id === clientId ? (
                        <span className="badge bg-pale-green-bg text-pale-green-text">Active</span>
                      ) : (
                        <span className="text-xs text-muted">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-2">
                        {c.id !== clientId ? (
                          <Button type="button" variant="secondary" className="!px-2 !py-1 text-xs" onClick={() => setClientId(c.id)}>
                            Set active
                          </Button>
                        ) : null}
                        <Button
                          type="button"
                          variant="ghost"
                          className="!px-2 !py-1 text-xs"
                          onClick={() => {
                            setMemberClientId(c.id)
                            setMemberError(null)
                          }}
                        >
                          <UserPlus size={14} weight="bold" />
                          Members
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </FadeIn>

      <Modal
        open={Boolean(memberClientId)}
        onClose={() => setMemberClientId(null)}
        title="Assign members"
      >
        <p className="mb-4 text-sm text-muted">
          Invite firm users to this client by email. Admins can manage memberships.
        </p>
        <form onSubmit={onAddMember} className="space-y-3">
          <Input
            label="Email"
            type="email"
            required
            value={memberEmail}
            onChange={(e) => setMemberEmail(e.target.value)}
          />
          <Select
            label="Role"
            value={memberRole}
            onChange={(e) => setMemberRole(e.target.value)}
            options={[
              { value: 'accountant', label: 'Accountant' },
              { value: 'admin', label: 'Admin' },
              { value: 'viewer', label: 'Viewer' },
            ]}
          />
          {memberError ? <p className="text-sm text-pale-red-text">{memberError}</p> : null}
          <Button type="submit" disabled={memberBusy || !memberEmail.trim()}>
            {memberBusy ? <Spinner /> : null}
            {memberBusy ? 'Adding…' : 'Add member'}
          </Button>
        </form>
        <div className="mt-6 border-t border-line pt-4">
          <h3 className="label">Current members</h3>
          {!members.length ? (
            <p className="text-sm text-muted">No members listed yet.</p>
          ) : (
            <ul className="space-y-2">
              {members.map((m, i) => (
                <li key={m.user_id || m.email || i} className="flex justify-between text-sm">
                  <span>{m.full_name || m.email}</span>
                  <span className="text-muted">{m.role}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Modal>
    </div>
  )
}
