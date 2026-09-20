import { enableAutoUnmount, mount } from '@vue/test-utils'
import { NInputNumber, NTimePicker } from 'naive-ui'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import type { RuntimeSetting } from '@/services/admin'
import AdminSettingsForm from './AdminSettingsForm.vue'

enableAutoUnmount(afterEach)

const items: RuntimeSetting[] = [
  {
    key: 'worker_threads', configured: 4, effective: 4, source: 'environment_or_default',
    safe_limit: 32, minimum: 1, restart_required: true,
  },
  {
    key: 'task_cleanup_minute_of_day', configured: 120, effective: 120, source: 'environment_or_default',
    safe_limit: 1439, minimum: 0, restart_required: false,
  },
]

describe.each(['zh-CN', 'en-US'])('daily cleanup settings (%s)', locale => {
  function render() {
    return mount(AdminSettingsForm, {
      props: { items, saving: false },
      global: { plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })] },
    })
  }

  it('displays a time picker, timezone, and clock-formatted values', () => {
    const wrapper = render()
    expect(wrapper.findAllComponents(NInputNumber)).toHaveLength(1)
    const picker = wrapper.getComponent(NTimePicker)
    expect(picker.props('formattedValue')).toBe('02:00')
    expect(picker.props('clearable')).toBe(false)
    expect(picker.find('input').element.closest('label')?.textContent).toContain(locale === 'zh-CN' ? '每日清理时间' : 'Daily cleanup time')
    expect(wrapper.text()).toContain('UTC+8')
    expect(wrapper.text()).toContain('00:00–23:59')
  })

  it('saves the selected minute of day, including midnight, and resets changes', async () => {
    const wrapper = render()
    wrapper.getComponent(NTimePicker).vm.$emit('update:formatted-value', '03:45')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('save')?.[0]).toEqual([{ task_cleanup_minute_of_day: 225 }])
    await wrapper.get('footer button').trigger('click')
    expect(wrapper.getComponent(NTimePicker).props('formattedValue')).toBe('02:00')
    wrapper.getComponent(NTimePicker).vm.$emit('update:formatted-value', '00:00')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('save')?.[1]).toEqual([{ task_cleanup_minute_of_day: 0 }])
    await wrapper.setProps({ saving: true })
    expect(wrapper.getComponent(NTimePicker).props('disabled')).toBe(true)
  })
})
