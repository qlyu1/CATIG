import { enableAutoUnmount, mount } from '@vue/test-utils'
import { NButton, NPopconfirm, NSelect } from 'naive-ui'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import { DESIGN_EXAMPLES } from '@/constants/designExamples'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { designCapabilities } from '@/test/designCapabilities'
import DesignExamplePicker from './DesignExamplePicker.vue'

enableAutoUnmount(afterEach)

describe.each(['zh-CN', 'en-US'])('Example picker in %s', locale => {
  async function setup(hasDraftContent = false) {
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(DesignExamplePicker, {
      props: { capabilities: designCapabilities, busyAction: null, hasDraftContent },
      global: { plugins: [i18n] },
    })
    return { wrapper, t: i18n.global.t }
  }

  it('shows translated expectations for every scenario and only loads on explicit action', async () => {
    const { wrapper, t } = await setup()
    expect(wrapper.find('.n-collapse').exists()).toBe(false)
    expect(wrapper.get('h2').text()).toBe(t('design.examples.title'))
    expect(wrapper.get('.example-count').text()).toBe(t('design.examples.count', { count: DESIGN_EXAMPLES.length }))
    expect(wrapper.getComponent(NButton).isVisible()).toBe(true)
    const select = wrapper.getComponent(NSelect)
    expect(select.attributes('aria-label')).toBe(t('design.examples.select'))
    expect(select.attributes('aria-describedby')).toBe(wrapper.get('.example-detail').attributes('id'))
    const groups = select.props('options')!
    expect(groups).toHaveLength(2)
    for (const example of DESIGN_EXAMPLES) {
      await select.vm.$emit('update:value', example.id)
      expect(wrapper.text()).toContain(t(`design.examples.items.${example.id}.description`))
      expect(t(`design.examples.items.${example.id}.title`)).not.toContain('design.examples.')
      expect(wrapper.text().includes(t('design.examples.expectedBlock'))).toBe(example.group === 'boundary')
    }
    expect(wrapper.emitted('load')).toBeUndefined()
    await wrapper.getComponent(NButton).trigger('click')
    expect(wrapper.emitted('load')).toEqual([['fallbackDisabled']])
  })

  it('requires confirmation before replacing a draft and respects busy state', async () => {
    const { wrapper } = await setup(true)
    await wrapper.getComponent(NSelect).vm.$emit('update:value', 'refseq')
    await wrapper.getComponent(NButton).trigger('click')
    expect(wrapper.emitted('load')).toBeUndefined()
    await wrapper.getComponent(NPopconfirm).vm.$emit('negative-click')
    expect(wrapper.emitted('load')).toBeUndefined()
    await wrapper.getComponent(NPopconfirm).vm.$emit('positive-click')
    expect(wrapper.emitted('load')).toEqual([['refseq']])
    await wrapper.setProps({ busyAction: 'example' })
    expect(wrapper.getComponent(NButton).props('disabled')).toBe(true)
    expect(wrapper.getComponent(NSelect).props('disabled')).toBe(true)
    await wrapper.getComponent(NPopconfirm).vm.$emit('positive-click')
    expect(wrapper.emitted('load')).toHaveLength(1)
  })

  it('disables unavailable examples', async () => {
    const { wrapper, t } = await setup()
    await wrapper.getComponent(NSelect).vm.$emit('update:value', 'refseq')
    await wrapper.setProps({ capabilities: {
      ...designCapabilities, organisms: designCapabilities.organisms.filter(item => item.species === 'human'),
    } })
    expect(wrapper.getComponent(NButton).props('disabled')).toBe(true)
    expect(wrapper.text()).toContain(t('design.examples.unavailable'))
  })
})
