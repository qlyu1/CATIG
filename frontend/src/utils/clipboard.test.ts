import { afterEach, describe, expect, it, vi } from 'vitest'

import { copyText } from '@/utils/clipboard'

describe('copyText', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('uses the async clipboard API when available', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText } })

    await expect(copyText('task-link')).resolves.toBe(true)
    expect(writeText).toHaveBeenCalledWith('task-link')
  })

  it('falls back to the legacy copy command on non-secure HTTP pages', async () => {
    const execCommand = vi.fn().mockReturnValue(true)
    vi.stubGlobal('navigator', {})
    Object.defineProperty(document, 'execCommand', {
      configurable: true,
      value: execCommand,
    })

    await expect(copyText('task-link')).resolves.toBe(true)
    expect(execCommand).toHaveBeenCalledWith('copy')
    expect(document.querySelector('textarea')).toBeNull()
  })

  it('reports failure so the UI can expose a selectable link', async () => {
    vi.stubGlobal('navigator', {})
    Object.defineProperty(document, 'execCommand', {
      configurable: true,
      value: undefined,
    })

    await expect(copyText('task-link')).resolves.toBe(false)
  })
})
