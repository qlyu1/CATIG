import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'

import { useAppStore } from '@/stores/app'

describe('app store', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  it('defaults to English when there is no saved preference', () => {
    expect(useAppStore().locale).toBe('en-US')
  })

  it.each(['en-US', 'zh-CN'] as const)('restores a saved %s preference', locale => {
    localStorage.setItem('vivo-sgrna:locale', locale)
    expect(useAppStore().locale).toBe(locale)
  })

  it('keeps the chosen language when the app starts again', async () => {
    const store = useAppStore()
    store.toggleLocale()
    await nextTick()
    store.$dispose()
    setActivePinia(createPinia())
    expect(useAppStore().locale).toBe('zh-CN')
  })
})
