import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import { useAppStore } from '@/stores/app'

describe('app store', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  it('switches locale explicitly', () => {
    const store = useAppStore()

    expect(store.locale).toBe('zh-CN')
    store.toggleLocale()
    expect(store.locale).toBe('en-US')
  })
})
