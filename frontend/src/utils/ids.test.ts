import { afterEach, describe, expect, it, vi } from 'vitest'

import { createUuid } from '@/utils/ids'

describe('createUuid', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('uses randomUUID when the secure-context API is available', () => {
    vi.stubGlobal('crypto', {
      randomUUID: () => '12345678-1234-4234-8234-123456789abc',
      getRandomValues: vi.fn(),
    })

    expect(createUuid()).toBe('12345678-1234-4234-8234-123456789abc')
  })

  it('creates an RFC 4122 version 4 UUID in a non-secure HTTP context', () => {
    vi.stubGlobal('crypto', {
      getRandomValues: (values: Uint8Array) => {
        values.set(Array.from({ length: 16 }, (_, index) => index))
        return values
      },
    })

    const value = createUuid()

    expect(value).toBe('00010203-0405-4607-8809-0a0b0c0d0e0f')
    expect(value).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })
})
