import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import type { StrategyDraft } from '@/types/design'
import RegulatoryAdvancedSettings from './RegulatoryAdvancedSettings.vue'

enableAutoUnmount(afterEach)

const model: StrategyDraft = {
  contextId: 'ctx', contextLabel: 'Context', cellType: '', dataSource: 'FANTOM5',
  matchedSampleIds: '', tssPolicy: 'dominant_active_tss', includeAlternativeTss: false,
  allowTssFallback: true, customTssBed: '', minimumTpm: 1, minimumDetectionFraction: 0.5,
  transcriptPolicy: 'canonical_preferred', avoidLastExon: true,
}

describe.each(['zh-CN', 'en-US'])('TSS fallback option in %s', locale => {
  it('labels the switch, explains its scope, and hides it for custom TSS', async () => {
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(RegulatoryAdvancedSettings, {
      props: { model },
      global: { plugins: [i18n] },
    })
    await wrapper.get('.n-collapse-item__header-main').trigger('click')
    const label = i18n.global.t('tss.allowFallback')
    expect(wrapper.html()).toContain(label)
    const control = wrapper.findAll('[role="switch"]').find(item => item.attributes('aria-label') === label)!
    expect(control.exists()).toBe(true)
    expect(control.attributes('aria-checked')).toBe('true')
    expect(control.attributes('aria-describedby')).toBeTruthy()
    expect(wrapper.text()).toContain(i18n.global.t('tss.fallbackHelp'))
    await control.trigger('click')
    expect(wrapper.emitted('update')).toEqual([[{ allowTssFallback: false }]])
    await wrapper.setProps({ model: { ...model, tssPolicy: 'user_defined_tss' } })
    expect(wrapper.findAll('[role="switch"]').some(item => item.attributes('aria-label') === label)).toBe(false)
  })
})
