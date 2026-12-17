export type User = {
  id: string
  email: string
  full_name: string
}

export type Firm = {
  id: string
  name: string
  role?: string
}

export type ClientWorkspace = {
  id: string
  name: string
  firm_id: string
  role?: string
}

export type ClientMember = {
  id?: string
  email: string
  role: string
  full_name?: string
  user_id?: string
}

export type DocumentStatus = 'Queued' | 'Processing' | 'Ready' | 'Failed' | string
export type DocumentStage = 'validate' | 'extract' | 'index' | 'publish' | string

export type DocumentSummary = {
  id: string
  filename: string
  original_filename?: string
  status: DocumentStatus
  stage?: DocumentStage | null
  failure_stage?: string | null
  error_message?: string | null
  page_count?: number | null
  created_at?: string
  updated_at?: string
  content_type?: string | null
}

export type ExtractedField = {
  name: string
  value: string | number | null
  confidence?: number | null
  page?: number | null
  bbox?: BBox | null
  source?: string | null
}

export type ExtractedTable = {
  name?: string
  page?: number | null
  headers?: string[]
  rows: (string | number | null)[][]
}

export type ExtractionWarning = {
  code?: string
  message: string
  page?: number | null
  severity?: 'info' | 'warning' | 'error' | string
}

export type BBox = {
  x: number
  y: number
  width: number
  height: number
  /** normalized 0-1 coords if true */
  normalized?: boolean
}

export type PageTranscription = {
  page: number
  text: string
  method?: 'native' | 'ocr' | 'mixed' | string
}

export type DocumentDetail = DocumentSummary & {
  firm_id?: string
  client_id?: string
  client_workspace_id?: string
  sha256?: string | null
  attempts?: number
}

export type ReconciliationCheck = {
  check: string
  computed: string
  reported: string
  difference: string
  status: 'ok' | 'mismatch' | string
  page?: number | null
}

export type Reconciliation = {
  status: 'ok' | 'mismatch' | 'partial' | 'not_checked' | string
  line_items_sum?: string | null
  reported_total?: string | null
  checks?: ReconciliationCheck[]
  note?: string
}

export type ExtractionPayload = {
  document_id: string
  document_type?: string | null
  fields?: ExtractedField[]
  tables?: ExtractedTable[]
  warnings?: ExtractionWarning[]
  transcription?: PageTranscription[] | string
  reconciliation?: Reconciliation | null
  raw?: unknown
}

export type UploadResult = {
  documents: (DocumentSummary & { deduplicated?: boolean })[]
  errors: { filename?: string; error?: string; detail?: string }[]
}

export type ChatScope = 'all' | string

export type CitationRef = {
  id: string
  document_id?: string
  document_filename?: string
  page?: number | null
  passage?: string
  bbox?: BBox | null
  score?: number | null
}

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant' | string
  content: string
  created_at?: string
  citations?: CitationRef[]
  cache_hit?: boolean | null
  scope?: ChatScope
}

export type ChatSession = {
  id: string
  title?: string | null
  created_at?: string
  updated_at?: string
}

export type CitationDetail = CitationRef & {
  document_filename?: string
  page_image_url?: string | null
}

export type ApiErrorBody = {
  detail?: string | { msg: string }[] | Record<string, unknown>
  message?: string
}
