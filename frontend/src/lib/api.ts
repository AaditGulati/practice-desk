import type {
  ApiErrorBody,
  ChatMessage,
  ChatSession,
  CitationDetail,
  ClientMember,
  ClientWorkspace,
  DocumentDetail,
  DocumentSummary,
  ExtractionPayload,
  Firm,
  UploadResult,
  User,
} from './types'

export class ApiError extends Error {
  status: number
  body: unknown

  constructor(status: number, message: string, body?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

function formatDetail(body: ApiErrorBody | unknown): string {
  if (!body || typeof body !== 'object') return 'Request failed'
  const b = body as ApiErrorBody
  if (typeof b.detail === 'string') return b.detail
  if (Array.isArray(b.detail)) {
    return b.detail.map((d) => (typeof d === 'string' ? d : d.msg)).join('; ')
  }
  if (typeof b.message === 'string') return b.message
  return 'Request failed'
}

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const res = await fetch(path, {
    ...options,
    credentials: 'include',
    headers,
  })

  if (res.status === 204) {
    return undefined as T
  }

  const contentType = res.headers.get('content-type') || ''
  const isJson = contentType.includes('application/json')
  const body = isJson ? await res.json().catch(() => null) : await res.text().catch(() => null)

  if (!res.ok) {
    throw new ApiError(res.status, formatDetail(body), body)
  }

  return body as T
}

function jsonBody(data: unknown) {
  return JSON.stringify(data)
}

/** Auth */
export const authApi = {
  me: () => request<User>('/api/auth/me'),
  login: (email: string, password: string) =>
    request<User>('/api/auth/login', {
      method: 'POST',
      body: jsonBody({ email, password }),
    }),
  register: (email: string, password: string, full_name: string) =>
    request<User>('/api/auth/register', {
      method: 'POST',
      body: jsonBody({ email, password, full_name }),
    }),
  logout: () =>
    request<void>('/api/auth/logout', { method: 'POST' }),
}

/** Firms */
export const firmsApi = {
  list: () => request<Firm[]>('/api/firms'),
  create: (name: string) =>
    request<Firm>('/api/firms', {
      method: 'POST',
      body: jsonBody({ name }),
    }),
}

/** Clients */
export const clientsApi = {
  list: (firmId: string) =>
    request<ClientWorkspace[]>(`/api/firms/${firmId}/clients`),
  create: (firmId: string, name: string) =>
    request<ClientWorkspace>(`/api/firms/${firmId}/clients`, {
      method: 'POST',
      body: jsonBody({ name }),
    }),
  listMembers: (firmId: string, clientId: string) =>
    request<ClientMember[]>(`/api/firms/${firmId}/clients/${clientId}/members`).catch(() => [] as ClientMember[]),
  addMember: (firmId: string, clientId: string, email: string, role: string) =>
    request<ClientMember>(`/api/firms/${firmId}/clients/${clientId}/members`, {
      method: 'POST',
      body: jsonBody({ email, role }),
    }),
}

/** Documents */
export const documentsApi = {
  list: (firmId: string, clientId: string) =>
    request<DocumentSummary[]>(`/api/firms/${firmId}/clients/${clientId}/documents`),
  upload: (firmId: string, clientId: string, files: File[]) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    return request<UploadResult>(`/api/firms/${firmId}/clients/${clientId}/documents`, {
      method: 'POST',
      body: form,
    })
  },
  get: (documentId: string) =>
    request<DocumentDetail>(`/api/documents/${documentId}`),
  extraction: (documentId: string) =>
    request<ExtractionPayload>(`/api/documents/${documentId}/extraction`),
  retry: (documentId: string) =>
    request<DocumentDetail>(`/api/documents/${documentId}/retry`, { method: 'POST' }),
  exportJsonUrl: (documentId: string) => `/api/documents/${documentId}/export`,
  fileUrl: (documentId: string) => `/api/documents/${documentId}/download`,
  pageImageUrl: (documentId: string, page: number) =>
    `/api/documents/${documentId}/pages/${page}/preview`,
}

/** Chat — thin adapters for likely backend shapes */
export const chatApi = {
  listSessions: (firmId: string, clientId: string) =>
    request<ChatSession[]>(`/api/firms/${firmId}/clients/${clientId}/chat/sessions`).catch(
      async () => {
        // fallback: some backends expose a flat history endpoint
        await request(`/api/firms/${firmId}/clients/${clientId}/chat`).catch(() => null)
        return [] as ChatSession[]
      },
    ),

  createSession: (firmId: string, clientId: string, title?: string) =>
    request<ChatSession>(`/api/firms/${firmId}/clients/${clientId}/chat/sessions`, {
      method: 'POST',
      body: jsonBody({ title: title || null }),
    }).catch(() => ({ id: 'default', title: title || null } as ChatSession)),

  listMessages: (firmId: string, clientId: string, sessionId: string) =>
    request<ChatMessage[]>(
      `/api/firms/${firmId}/clients/${clientId}/chat/sessions/${sessionId}/messages`,
    ).catch(() =>
      request<ChatMessage[]>(`/api/firms/${firmId}/clients/${clientId}/chat/messages`).catch(
        () => [] as ChatMessage[],
      ),
    ),

  ask: (
    firmId: string,
    clientId: string,
    payload: {
      question: string
      scope?: 'all' | string
      document_id?: string | null
      session_id?: string | null
    },
  ) => {
    const body = {
      question: payload.question,
      scope: payload.scope === 'all' || !payload.scope ? 'all' : 'document',
      document_id:
        payload.document_id ||
        (payload.scope && payload.scope !== 'all' ? payload.scope : null),
      session_id: payload.session_id || null,
    }

    const sessionPath = payload.session_id
      ? `/api/firms/${firmId}/clients/${clientId}/chat/sessions/${payload.session_id}/messages`
      : `/api/firms/${firmId}/clients/${clientId}/chat`

    return request<ChatMessage | { message: ChatMessage; cache_hit?: boolean }>(sessionPath, {
      method: 'POST',
      body: jsonBody(body),
    }).then((res) => {
      if (res && typeof res === 'object' && 'message' in res) {
        const wrapped = res as { message: ChatMessage; cache_hit?: boolean }
        return {
          ...wrapped.message,
          cache_hit: wrapped.message.cache_hit ?? wrapped.cache_hit ?? null,
        }
      }
      return res as ChatMessage
    })
  },
}

export const citationsApi = {
  get: (citationId: string) =>
    request<CitationDetail>(`/api/citations/${citationId}`),
}

export function isActiveStatus(status: string | undefined | null) {
  if (!status) return false
  const s = status.toLowerCase()
  return s === 'queued' || s === 'processing'
}
