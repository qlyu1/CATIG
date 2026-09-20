import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'
import { NTooltip } from 'naive-ui'
import zh from '@/i18n/locales/zh-CN'
import en from '@/i18n/locales/en-US'
import type { GeneDesignResult } from '@/services/tasks'
import TaskGeneNotices from './TaskGeneNotices.vue'

enableAutoUnmount(afterEach)
describe.each(['zh-CN', 'en-US'])('TaskGeneNotices (%s)', locale => {
  function setup(failure: string | null, fallback: string | null, hasSite = true) {
    return mount(TaskGeneNotices, {
      props: { gene: { failure_code: failure, target_evidence: { kind: 'tss', fallback_reason: fallback, selected_peaks: hasSite ? [{}] : [] } } as GeneDesignResult },
      global: { plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })] },
    })
  }
  it('combines warnings with readable titles and inline codes without tooltips', () => {
    const wrapper = setup('GUIDE_QUOTA_NOT_MET', 'FANTOM_ANNOTATION_MISSING')
    expect(wrapper.findAll('.n-alert')).toHaveLength(1)
    expect(wrapper.find('.n-alert__title').exists()).toBe(false)
    expect(wrapper.findAll('.notice-list li')).toHaveLength(2)
    expect(wrapper.text()).toContain(locale === 'zh-CN' ? '通过筛选的 Guide 数量不足' : 'Fewer eligible guides than requested')
    expect(wrapper.text()).toContain(locale === 'zh-CN' ? '已回退通用 TSS' : 'generic TSS used')
    expect(wrapper.findAll('.notice-code').map(code => code.text())).toEqual(['GUIDE_QUOTA_NOT_MET', 'FANTOM_ANNOTATION_MISSING'])
    expect(wrapper.findComponent(NTooltip).exists()).toBe(false)
    expect(wrapper.find('.notice-list [tabindex]').exists()).toBe(false)
  })
  it('distinguishes failed fallback from usable generic evidence', () => {
    const wrapper = setup(null, 'FANTOM_ANNOTATION_MISSING', false)
    expect(wrapper.text()).toContain(locale === 'zh-CN' ? '通用 TSS 检查未通过' : 'Generic TSS checks did not pass')
    expect(wrapper.find('.notice-list p').exists()).toBe(false)
  })
  it('handles unknown codes without leaking translation paths', () => {
    const wrapper = setup('FUTURE_CODE', 'FUTURE_FALLBACK')
    expect(wrapper.text()).toContain(locale === 'zh-CN' ? '需要复核' : 'requires review')
    expect(wrapper.text()).not.toContain('design.strategy.')
    expect(wrapper.text()).not.toContain('resultBrowser.')
    expect(wrapper.findAll('.notice-code').map(code => code.text())).toEqual(['FUTURE_CODE', 'FUTURE_FALLBACK'])
    expect(wrapper.text()).not.toContain(locale === 'zh-CN' ? '悬停' : 'Hover')
  })
  it('renders nothing when there are no notices', () => {
    expect(setup(null, null).find('.gene-notices').exists()).toBe(false)
  })
})
