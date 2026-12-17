import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { clientsApi, firmsApi } from '@/lib/api'
import {
  getStoredClientId,
  getStoredFirmId,
  setStoredClientId,
  setStoredFirmId,
} from '@/lib/storage'
import type { ClientWorkspace, Firm } from '@/lib/types'
import { useAuth } from './AuthContext'

type WorkspaceState = {
  firms: Firm[]
  clients: ClientWorkspace[]
  firmId: string | null
  clientId: string | null
  firm: Firm | null
  client: ClientWorkspace | null
  loading: boolean
  chatEpoch: number
  setFirmId: (id: string) => void
  setClientId: (id: string) => void
  refreshFirms: () => Promise<Firm[]>
  refreshClients: (firmId?: string) => Promise<ClientWorkspace[]>
  bumpChatEpoch: () => void
}

const WorkspaceContext = createContext<WorkspaceState | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const [firms, setFirms] = useState<Firm[]>([])
  const [clients, setClients] = useState<ClientWorkspace[]>([])
  const [firmId, setFirmIdState] = useState<string | null>(() => getStoredFirmId())
  const [clientId, setClientIdState] = useState<string | null>(() => getStoredClientId())
  const [loading, setLoading] = useState(false)
  // Guards must not treat "not fetched yet" as "no firms" (it would bounce deep links to onboarding)
  const [loadedForUser, setLoadedForUser] = useState<string | null>(null)
  const [chatEpoch, setChatEpoch] = useState(0)

  const bumpChatEpoch = useCallback(() => setChatEpoch((n) => n + 1), [])

  const refreshFirms = useCallback(async () => {
    const list = await firmsApi.list()
    setFirms(list)
    return list
  }, [])

  const refreshClients = useCallback(async (overrideFirmId?: string) => {
    const fid = overrideFirmId ?? firmId
    if (!fid) {
      setClients([])
      return []
    }
    const list = await clientsApi.list(fid)
    setClients(list)
    return list
  }, [firmId])

  const setFirmId = useCallback(
    (id: string) => {
      setFirmIdState(id)
      setStoredFirmId(id)
      setClientIdState(null)
      setStoredClientId(null)
      setClients([])
      bumpChatEpoch()
    },
    [bumpChatEpoch],
  )

  const setClientId = useCallback(
    (id: string) => {
      setClientIdState(id)
      setStoredClientId(id)
      bumpChatEpoch()
    },
    [bumpChatEpoch],
  )

  useEffect(() => {
    if (!user) {
      setFirms([])
      setClients([])
      return
    }

    let cancelled = false
    ;(async () => {
      setLoading(true)
      try {
        const list = await refreshFirms()
        if (cancelled) return
        const stored = getStoredFirmId()
        const nextFirm =
          (stored && list.find((f) => f.id === stored)?.id) || list[0]?.id || null
        if (nextFirm) {
          setFirmIdState(nextFirm)
          setStoredFirmId(nextFirm)
          const clientList = await clientsApi.list(nextFirm)
          if (cancelled) return
          setClients(clientList)
          const storedClient = getStoredClientId()
          const nextClient =
            (storedClient && clientList.find((c) => c.id === storedClient)?.id) ||
            clientList[0]?.id ||
            null
          setClientIdState(nextClient)
          setStoredClientId(nextClient)
        } else {
          setFirmIdState(null)
          setClientIdState(null)
          setStoredFirmId(null)
          setStoredClientId(null)
        }
      } catch {
        if (!cancelled) {
          setFirms([])
          setClients([])
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
          setLoadedForUser(user.id)
        }
      }
    })()

    return () => {
      cancelled = true
    }
  }, [user, refreshFirms])

  useEffect(() => {
    if (!user || !firmId) return
    let cancelled = false
    ;(async () => {
      try {
        const list = await clientsApi.list(firmId)
        if (cancelled) return
        setClients(list)
        if (clientId && !list.find((c) => c.id === clientId)) {
          const next = list[0]?.id || null
          setClientIdState(next)
          setStoredClientId(next)
          bumpChatEpoch()
        } else if (!clientId && list[0]) {
          setClientIdState(list[0].id)
          setStoredClientId(list[0].id)
        }
      } catch {
        /* keep existing */
      }
    })()
    return () => {
      cancelled = true
    }
  }, [user, firmId]) // eslint-disable-line react-hooks/exhaustive-deps

  const firm = useMemo(() => firms.find((f) => f.id === firmId) || null, [firms, firmId])
  const client = useMemo(
    () => clients.find((c) => c.id === clientId) || null,
    [clients, clientId],
  )

  const workspaceLoading = loading || (!!user && loadedForUser !== user.id)

  const value = useMemo(
    () => ({
      firms,
      clients,
      firmId,
      clientId,
      firm,
      client,
      loading: workspaceLoading,
      chatEpoch,
      setFirmId,
      setClientId,
      refreshFirms,
      refreshClients,
      bumpChatEpoch,
    }),
    [
      firms,
      clients,
      firmId,
      clientId,
      firm,
      client,
      workspaceLoading,
      chatEpoch,
      setFirmId,
      setClientId,
      refreshFirms,
      refreshClients,
      bumpChatEpoch,
    ],
  )

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext)
  if (!ctx) throw new Error('useWorkspace must be used within WorkspaceProvider')
  return ctx
}
