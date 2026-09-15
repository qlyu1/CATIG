import { afterEach, describe, expect, it, vi } from 'vitest'
import { resolveGenes, type GeneResolveResponse } from './genes'

const request = (values = ['MYH7', 'TP53']) => ({
  organism: { species: 'human' as const, assembly: 'hg38' as const },
  items: values.map(value => ({ value, source: 'manual' as const })),
})
const inputs = (values = ['MYH7', 'TP53']) => ({ type: 'inputs', total: values.length, items: values.map((value, i) => ({ value, source: 'upload', source_row: i + 2 })) })
const row = (input_value: string) => ({ input_value, status: 'not_found', candidates: [] })
const results = { type: 'results', total: 2, completed: 2, updates: [
  { index: 1, result: row('TP53') }, { index: 0, result: row('MYH7') },
] }
const complete = { type: 'complete', total: 2, completed: 2 }
const encoder = new TextEncoder()
const line = (event: unknown) => JSON.stringify(event) + '\n'
const response = (events: unknown[]) => new Response(events.map(line).join(''), { headers: { 'Content-Type': 'application/x-ndjson' } })

describe('streaming gene identification', () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

  it('sends a large list once and preserves backend result order', async () => {
    const values = Array.from({ length: 2501 }, (_, i) => `GENE_${i}`)
    const fetch = vi.fn().mockResolvedValue(response([
      inputs(values), { type: 'results', total: values.length, completed: values.length,
        updates: values.map((value, index) => ({ index, result: row(value) })).reverse() },
      { type: 'complete', total: values.length, completed: values.length },
    ]))
    vi.stubGlobal('fetch', fetch)
    const result = await resolveGenes(request(values))
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(JSON.parse(fetch.mock.calls[0]![1].body).items).toHaveLength(2501)
    expect(result.results.map(row => row.input_value)).toEqual(values)
    expect(result.complete).toBe(true)
  })

  it('uploads original file bytes rather than parsing or splitting in the browser', async () => {
    const file = new File(['gene\nMYH7\nTP53'], '基因.csv')
    const fetch = vi.fn().mockResolvedValue(response([inputs(), results, complete]))
    vi.stubGlobal('fetch', fetch)
    await resolveGenes(request([]), undefined, undefined, undefined, file)
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(fetch.mock.calls[0]![1].body).toBe(file)
    const url = new URL(fetch.mock.calls[0]![0], 'http://localhost')
    expect(url.pathname).toBe('/api/v1/genes/identify')
    expect(url.searchParams.get('filename')).toBe('基因.csv')
    expect(url.searchParams.get('species')).toBe('human')
  })

  it('shows pending inputs immediately then applies incremental results without losing source rows', async () => {
    let stream!: ReadableStreamDefaultController<Uint8Array>
    const updates: GeneResolveResponse[] = []
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(new ReadableStream({ start(controller) { stream = controller } }))))
    const progress = vi.fn()
    const pending = resolveGenes(request(), undefined, progress, value => updates.push(structuredClone(value)))
    stream.enqueue(encoder.encode(line(inputs())))
    await vi.waitFor(() => expect(updates).toHaveLength(1))
    expect(updates[0]!.results.every(row => row.status === 'pending')).toBe(true)
    stream.enqueue(encoder.encode(line(results) + line(complete)))
    stream.close()
    const result = await pending
    expect(result.results.map(row => row.source_row)).toEqual([2, 3])
    expect(progress).toHaveBeenLastCalledWith({ phase: 'local', completed: 2, total: 2 })
    expect(updates.at(-1)!.complete).toBe(true)
  })

  it('decodes split UTF-8 and NDJSON boundaries, accepts heartbeats and final line without newline', async () => {
    const bytes = encoder.encode('\n' + line(inputs(['基因'])) + line({ type: 'results', total: 1, completed: 1,
      updates: [{ index: 0, result: { ...row('基因'), status: 'invalid' } }] }) + JSON.stringify({ type: 'complete', total: 1, completed: 1 }))
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(new ReadableStream({ start(controller) {
      for (let i = 0; i < bytes.length; i += 7) controller.enqueue(bytes.slice(i, i + 7))
      controller.close()
    } }))))
    expect((await resolveGenes(request(['基因']))).results[0]?.status).toBe('invalid')
  })

  it('preserves completed rows and marks unfinished rows when the connection ends early', async () => {
    const updates: GeneResolveResponse[] = []
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response([
      inputs(), { type: 'results', total: 2, completed: 1, updates: [{ index: 0, result: row('MYH7') }] },
    ])))
    await expect(resolveGenes(request(), undefined, undefined, value => updates.push(structuredClone(value))))
      .rejects.toMatchObject({ code: 'IDENTIFICATION_INCOMPLETE' })
    expect(updates.at(-1)).toMatchObject({ complete: false, results: [
      { input_value: 'MYH7', status: 'not_found' },
      { input_value: 'TP53', status: 'error', lookup_error_code: 'IDENTIFICATION_INCOMPLETE' },
    ] })
  })

  it.each([
    [{ ...complete, completed: 0 }, 'IDENTIFICATION_INCOMPLETE'],
    [{ ...results, updates: [{ index: 0, result: row('WRONG') }] }, 'INVALID_RESPONSE'],
    [{ type: 'error', total: 2, code: 'IDENTIFICATION_FAILED' }, 'IDENTIFICATION_FAILED'],
  ])('rejects invalid or failed completion %# without treating partial results as complete', async (event, code) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response([inputs(), event])))
    await expect(resolveGenes(request())).rejects.toMatchObject({ code })
  })

  it('stops the reader when cancelled', async () => {
    const controller = new AbortController()
    const cancel = vi.fn()
    vi.stubGlobal('fetch', vi.fn((_url: string, init: RequestInit) => Promise.resolve(new Response(new ReadableStream({
      start(stream) { init.signal!.addEventListener('abort', () => stream.error(new DOMException('Aborted', 'AbortError'))) }, cancel,
    })))))
    const pending = resolveGenes(request(), controller.signal)
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('times out an idle connection without waiting indefinitely', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn((_url: string, init: RequestInit) => Promise.resolve(new Response(new ReadableStream({
      start(stream) { init.signal!.addEventListener('abort', () => stream.error(new DOMException('Aborted', 'AbortError'))) },
    })))))
    const pending = expect(resolveGenes(request())).rejects.toMatchObject({ code: 'LOOKUP_TIMEOUT' })
    await vi.advanceTimersByTimeAsync(45_000)
    await pending
  })
})
