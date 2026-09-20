import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import type { StrategyDraft } from '@/types/design'
import { DESIGN_EXAMPLES } from '@/constants/designExamples'
import RegulatoryAdvancedSettings from './RegulatoryAdvancedSettings.vue'
import StrategyStep from './StrategyStep.vue'

enableAutoUnmount(afterEach)

const model: StrategyDraft = {
  contextId: 'ctx', contextLabel: 'Context', cellType: '', dataSource: 'FANTOM5',
  matchedSampleIds: '', tssPolicy: 'dominant_active_tss', includeAlternativeTss: false,
  allowTssFallback: true, customTssBed: '', minimumTpm: 1, minimumDetectionFraction: 0.5,
  transcriptPolicy: 'canonical_preferred', avoidLastExon: true,
}

describe.each(['zh-CN', 'en-US'])('TSS fallback option in %s', locale => {
  it.each(['CRISPRi', 'CRISPRa'] as const)('shows fallback outside advanced settings for %s and preserves its behavior', async mode => {
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(StrategyStep, {
      props: { model, mode, species: 'human', preflight: null, warningsAcknowledged: false,
        ready: false, busyAction: null, errorCode: null },
      global: { plugins: [i18n], stubs: { ExpressionContextSelector: true, PreflightTargetTable: true } },
    })
    const label = i18n.global.t('tss.allowFallback')
    expect(label).toBe(locale === 'zh-CN'
      ? 'FANTOM 注释缺失时允许使用通用 TSS'
      : 'Allow generic TSS when FANTOM annotation is missing')
    expect(i18n.global.t('design.strategy.findings.NO_ACTIVE_TSS.description'))
      .toContain(locale === 'zh-CN' ? '不触发通用 TSS 回退' : 'does not trigger generic TSS fallback')
    expect(wrapper.html()).toContain(label)
    const control = wrapper.findAll('[role="switch"]').find(item => item.attributes('aria-label') === label)!
    expect(control.exists()).toBe(true)
    expect(control.isVisible()).toBe(true)
    expect(control.element.closest('.n-collapse')).toBeNull()
    expect(control.element.closest('.form-grid__wide')).not.toBeNull()
    expect(control.attributes('aria-checked')).toBe('true')
    expect(control.attributes('aria-describedby')).toBeTruthy()
    expect(wrapper.text()).toContain(i18n.global.t('tss.fallbackHelp'))
    await control.trigger('click')
    expect(wrapper.emitted('update')).toEqual([[{ allowTssFallback: false }]])
    await wrapper.setProps({ model: { ...model, allowTssFallback: false } })
    expect(control.attributes('aria-checked')).toBe('false')
    await wrapper.get('.n-collapse-item__header-main').trigger('click')
    expect(wrapper.getComponent(RegulatoryAdvancedSettings).text()).not.toContain(label)
    expect(wrapper.findAll('[role="switch"]').filter(item => item.attributes('aria-label') === label)).toHaveLength(1)
    for (const field of wrapper.findAll('.switch-field')) {
      const control = field.get('[role="switch"]')
      const help = field.get('.switch-field__help')
      expect(field.element.children[0]).toBe(field.get('.switch-field__title').element)
      expect(control.element.nextElementSibling).toBe(help.element)
      expect(help.element.parentElement).toBe(field.element)
      expect(control.attributes('aria-describedby')).toBe(help.attributes('id'))
    }
    await wrapper.setProps({ model: { ...model, tssPolicy: 'user_defined_tss' } })
    expect(wrapper.findAll('[role="switch"]').some(item => item.attributes('aria-label') === label)).toBe(false)
    await wrapper.setProps({ mode: 'CRISPR-KO', model })
    expect(wrapper.findAll('[role="switch"]').some(item => item.attributes('aria-label') === label)).toBe(false)
    const koControl = wrapper.get('[role="switch"]')
    const koHelp = wrapper.get('.switch-field__help')
    expect(koControl.element.nextElementSibling).toBe(koHelp.element)
    expect(koControl.attributes('aria-describedby')).toBe(koHelp.attributes('id'))
    expect(koControl.attributes('aria-label')).toBe(i18n.global.t('design.strategy.avoidLastExon'))
  })
})

it('keeps the low-activity example as a skipped-target boundary case with fallback enabled', () => {
  const example = DESIGN_EXAMPLES.find(item => item.id === 'lowActivity')!
  expect(example.group).toBe('boundary')
  expect(example.strategy.allowTssFallback).toBe(true)
  for (const messages of [zh, en]) {
    expect(messages.design.examples.items.lowActivity.description).toContain('NO_ACTIVE_TSS')
  }
})
