export interface DocumentInfo {
  id: string
  name: string
  version: string
  status: 'queued' | 'processing' | 'ready' | 'partial' | 'failed'
  pages: number
  chunks: number
  ocr_pages: number[]
  warnings: string[]
  error: string | null
}

export interface Region {
  page: number
  rect: [number, number, number, number]
  ocr: boolean
  label: string
}

export interface Source {
  id: number
  document_id: string
  version: string
  name: string
  text: string
  heading: string
  regions: Region[]
}

export interface Answer {
  answer: string
  status: 'answered' | 'partial' | 'abstained' | 'clarify' | 'conflict'
  sources: Source[]
  trace: Record<string, unknown>
}

export interface Question {
  query: string
  document_ids: string[]
  history: { role: 'user' | 'assistant'; content: string }[]
}

type Update = { type: 'progress' | 'content'; data: string }
type Event = Update | { type: 'error'; message: string } | { type: 'final'; data: Answer }

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

export function errorMessage(error: unknown) {
  if (error instanceof DOMException && error.name === 'TimeoutError')
    return 'Máy chủ chưa phản hồi. Vui lòng thử lại.'
  if (error instanceof TypeError) return 'Không kết nối được với máy chủ. Vui lòng kiểm tra lại.'
  return error instanceof Error ? error.message : 'Đã xảy ra lỗi. Vui lòng thử lại.'
}

async function request(path: string, auth: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers)
  if (auth) headers.set('Authorization', 'Bearer ' + auth)
  const slow = path === '/ask' || path.includes('/pdf') || init.body instanceof FormData
  const timeout = AbortSignal.timeout(slow ? 600_000 : 60_000)
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout
  const response = await fetch('/api/v1' + path, { ...init, headers, signal, cache: 'no-store' })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    const detail =
      typeof error?.detail === 'string' ? error.detail : 'Yêu cầu thất bại (' + response.status + ').'
    throw new ApiError(response.status, detail)
  }
  return response
}

async function json<T>(path: string, auth: string, init?: RequestInit): Promise<T> {
  return (await request(path, auth, init)).json()
}

const sessionKey = 'vietrag.token'

export function forgetSession() {
  sessionStorage.removeItem(sessionKey)
}

export async function session() {
  const active = sessionStorage.getItem(sessionKey)
  if (active) return active
  const { token } = await json<{ token: string }>('/sessions', '', { method: 'POST' })
  sessionStorage.setItem(sessionKey, token)
  return token
}

export const listDocuments = (token: string, signal?: AbortSignal) =>
  json<DocumentInfo[]>('/documents', token, { signal })

export const addDemo = (token: string) => json<DocumentInfo>('/demo', token, { method: 'POST' })

export function upload(token: string, file: File, replaceId?: string) {
  const body = new FormData()
  body.set('file', file)
  if (replaceId) body.set('replace_id', replaceId)
  return json<DocumentInfo>('/documents', token, { method: 'POST', body })
}

export const remove = (token: string, id?: string) =>
  request(id ? '/documents/' + encodeURIComponent(id) : '/sessions/current', token, { method: 'DELETE' })

export async function pdf(token: string, doc: DocumentInfo, signal: AbortSignal) {
  const url =
    '/documents/' + encodeURIComponent(doc.id) + '/pdf?version=' + encodeURIComponent(doc.version)
  const response = await request(url, token, { signal })
  return new Uint8Array(await response.arrayBuffer())
}

// NDJSON lines and UTF-8 code points can straddle arbitrary network boundaries.
// Never treat a truncated draft as a completed, citable answer.
export async function readAnswer(body: ReadableStream<Uint8Array>, update: (event: Update) => void) {
  const reader = body.getReader()
  const decode = new TextDecoder()
  let pending = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      const lines = (pending + decode.decode(value, { stream: !done })).split('\n')
      pending = done ? '' : lines.pop()!
      for (const line of lines) {
        if (!line.trim()) continue
        let event: Event
        try {
          event = JSON.parse(line)
        } catch {
          throw new Error('Không đọc được phản hồi của máy chủ.')
        }
        if (event.type === 'error') throw new Error(event.message)
        if (event.type === 'final') return event.data
        if (event.type === 'progress' || event.type === 'content') update(event)
      }
      if (done) throw new Error('Phản hồi bị gián đoạn. Vui lòng hỏi lại.')
    }
  } finally {
    await reader.cancel().catch(() => {})
  }
}

export async function ask(
  token: string,
  question: Question,
  signal: AbortSignal,
  update: (event: Update) => void,
) {
  const response = await request('/ask', token, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(question),
    signal,
  })
  if (!response.body) throw new Error('Không nhận được phản hồi.')
  return readAnswer(response.body, update)
}
