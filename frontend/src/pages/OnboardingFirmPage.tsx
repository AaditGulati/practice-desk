import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { AuthLayout } from '@/components/layout/AuthLayout'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { useAuth } from '@/context/AuthContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { ApiError, firmsApi } from '@/lib/api'

export function OnboardingFirmPage() {
  const { user, loading: authLoading } = useAuth()
  const { firms, loading: wsLoading, setFirmId, refreshFirms } = useWorkspace()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (authLoading || wsLoading) return null
  if (!user) return <Navigate to="/login" replace />
  if (firms.length > 0) return <Navigate to="/app" replace />

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      const firm = await firmsApi.create(name.trim())
      await refreshFirms()
      setFirmId(firm.id)
      navigate('/app/clients', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create firm')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title="Create your firm"
      subtitle="Firms hold client workspaces, memberships, and document access."
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <Input
          label="Firm name"
          name="name"
          required
          placeholder="e.g. Northbridge Advisory"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        {error ? <p className="text-sm text-pale-red-text">{error}</p> : null}
        <Button type="submit" className="w-full" disabled={submitting || !name.trim()}>
          {submitting ? 'Creating…' : 'Continue'}
        </Button>
      </form>
    </AuthLayout>
  )
}
