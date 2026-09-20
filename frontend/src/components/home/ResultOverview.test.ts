import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import ResultOverview from './ResultOverview.vue'

enableAutoUnmount(afterEach)

describe.each(['zh-CN', 'en-US'])('Result overview in %s', locale => {
  it('describes current exports and provenance without promising a file preview', () => {
    const wrapper = mount(ResultOverview, {
      global: { plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })] },
    })
    expect(wrapper.findAll('.result-deliverables > li')).toHaveLength(3)
    const exports = wrapper.findAll('.result-deliverables > li')[2]!.text()
    expect(exports).toContain('CSV')
    expect(exports).toContain(locale === 'zh-CN' ? '完整数据包' : 'complete data package')
    expect(exports).toContain(locale === 'zh-CN' ? '参考数据版本' : 'reference releases')
    expect(exports).not.toMatch(/预览|preview/i)
  })
})
