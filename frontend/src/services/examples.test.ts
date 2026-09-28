import { afterEach, expect, it, vi } from 'vitest'
import { downloadExampleArchive, exportExampleCsv, getExample, getExampleGene, getExampleGenes, getExamples } from './examples'

afterEach(() => vi.unstubAllGlobals())
it('uses only read-only example endpoints without credentials or caching', async () => {
  const fetch = vi.fn().mockImplementation(() => Promise.resolve(new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })))
  vi.stubGlobal('fetch', fetch)
  await getExamples()
  await getExample('tsk_one')
  await getExampleGenes('tsk_one', { q: 'MYH7', status: 'partial', page: 2, pageSize: 20 })
  await getExampleGene('tsk_one', 'GENE/1')
  await exportExampleCsv('tsk_one', 'guides', true)
  await downloadExampleArchive('tsk_one')
  expect(fetch.mock.calls.map(call => call[0])).toEqual([
    '/api/v1/examples', '/api/v1/examples/tsk_one',
    '/api/v1/examples/tsk_one/result/genes?q=MYH7&status=partial&page=2&page_size=20',
    '/api/v1/examples/tsk_one/result/genes/GENE%2F1',
    '/api/v1/examples/tsk_one/result/export?kind=guides&include_backups=true', '/api/v1/examples/tsk_one/archive',
  ])
  for (const [, options] of fetch.mock.calls) {
    expect(options.credentials).toBe('omit')
    expect(options.cache).toBe('no-store')
    expect(options.headers.has('Authorization')).toBe(false)
    expect(options.method).toBeUndefined()
  }
})
