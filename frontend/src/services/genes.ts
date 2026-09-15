import type { components } from '@/api/generated/contract'
import { apiRequest } from '@/api/http'

export type GeneResolveRequest = components['schemas']['GeneResolveRequest']
export type GeneInput = components['schemas']['GeneResolveItem']
type LocalRow = components['schemas']['GeneResolution']
export type GeneRow = Omit<LocalRow, 'status'> & {
  status: LocalRow['status'] | 'pending' | 'protein'
  source?: GeneInput['source']
  source_row?: number | null
}
export interface GeneResolveResponse {
  resolver: 'gencode_local'
  limitation_codes?: Array<'EXACT_IDENTIFIER_ONLY'>
  results: GeneRow[]
  complete?: boolean
}
export interface GeneResolveProgress { phase: 'local' | 'protein'; completed: number; total: number }
type Event = components['schemas']['GeneIdentifyEvent']

export class GeneIdentificationError extends Error {
  constructor(readonly code: string) { super(code) }
}

export async function resolveGenes(
  request: GeneResolveRequest,
  signal?: AbortSignal,
  onProgress?: (progress: GeneResolveProgress) => void,
  onUpdate?: (response: GeneResolveResponse) => void,
  file?: File,
): Promise<GeneResolveResponse> {
  const controller = new AbortController()
  signal?.throwIfAborted()
  const abort = () => controller.abort()
  signal?.addEventListener('abort', abort, { once: true })
  let idleTimer: ReturnType<typeof setTimeout>
  const resetTimeout = () => {
    clearTimeout(idleTimer)
    idleTimer = setTimeout(abort, 45_000)
  }
  resetTimeout()
  let flushTimer: ReturnType<typeof setTimeout> | undefined
  const result: GeneResolveResponse = { resolver: 'gencode_local', results: [], complete: false }
  const flush = () => { clearTimeout(flushTimer); flushTimer = undefined; onUpdate?.(result) }
  const scheduleUpdate = () => { flushTimer ??= setTimeout(flush, 100) }
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  let initialized = false
  let finished = false
  try {
    const query = file ? `?${new URLSearchParams({ filename: file.name, ...request.organism })}` : ''
    const response = await apiRequest(`/api/v1/genes/identify${query}`, {
      method: 'POST', body: file ?? JSON.stringify(request), signal: controller.signal,
      headers: { 'Content-Type': file ? 'application/octet-stream' : 'application/json' },
    }, 'application/x-ndjson')
    if (!response.body) throw new GeneIdentificationError('IDENTIFICATION_INCOMPLETE')
    reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8', { fatal: true })
    let buffer = ''
    const accept = (line: string) => {
      if (!line.trim()) return
      const event = JSON.parse(line) as Event
      if (finished || !Number.isSafeInteger(event.total) || event.total < 0) throw new GeneIdentificationError('INVALID_RESPONSE')
      if (event.type === 'error') throw new GeneIdentificationError(event.code ?? 'IDENTIFICATION_FAILED')
      if (event.type === 'inputs') {
        if (initialized || !Array.isArray(event.items) || event.items.length !== event.total) throw new GeneIdentificationError('INVALID_RESPONSE')
        initialized = true
        result.results = event.items.map(item => ({ input_value: item.value, source: item.source, source_row: item.source_row ?? null, status: 'pending', candidates: [] }))
        flush()
      } else {
        if (!initialized || event.total !== result.results.length) throw new GeneIdentificationError('INVALID_RESPONSE')
        if (event.type === 'results') {
          if (!Array.isArray(event.updates)) throw new GeneIdentificationError('INVALID_RESPONSE')
          for (const { index, result: row } of event.updates) {
            if (!Number.isInteger(index) || result.results[index]?.input_value !== row.input_value || !Array.isArray(row.candidates)
              || !['resolved', 'ambiguous', 'invalid', 'not_found', 'error'].includes(row.status)) throw new GeneIdentificationError('INVALID_RESPONSE')
            result.results[index] = { ...result.results[index], ...row }
          }
        } else if (event.type === 'complete') {
          if (event.completed !== event.total || result.results.some(row => ['pending', 'protein'].includes(row.status))) throw new GeneIdentificationError('IDENTIFICATION_INCOMPLETE')
          finished = true
          result.complete = true
        } else if (event.type !== 'progress') throw new GeneIdentificationError('INVALID_RESPONSE')
        if (event.phase === 'protein') {
          result.results = result.results.map(row => row.status === 'pending' ? { ...row, status: 'protein' } : row)
        }
        scheduleUpdate()
      }
      onProgress?.({ phase: event.phase ?? 'local', completed: event.completed ?? 0, total: event.total })
    }
    while (true) {
      const { value, done } = await reader.read()
      resetTimeout()
      buffer += decoder.decode(value, { stream: !done })
      let end: number
      while ((end = buffer.indexOf('\n')) >= 0) { accept(buffer.slice(0, end)); buffer = buffer.slice(end + 1) }
      if (buffer.length > 16 * 1024 * 1024) throw new GeneIdentificationError('INVALID_RESPONSE')
      if (done) break
    }
    if (buffer.trim()) accept(buffer)
    if (!finished) throw new GeneIdentificationError('IDENTIFICATION_INCOMPLETE')
    flush()
    return result
  } catch (error) {
    if (initialized) {
      result.complete = false
      result.results = result.results.map(row => ['pending', 'protein'].includes(row.status)
        ? { ...row, status: 'error', lookup_error_code: 'IDENTIFICATION_INCOMPLETE' } : row)
      flush()
    }
    signal?.throwIfAborted()
    if (controller.signal.aborted) throw new GeneIdentificationError('LOOKUP_TIMEOUT')
    throw error
  } finally {
    clearTimeout(idleTimer!)
    clearTimeout(flushTimer)
    signal?.removeEventListener('abort', abort)
    await reader?.cancel().catch(() => {})
    reader?.releaseLock()
  }
}
