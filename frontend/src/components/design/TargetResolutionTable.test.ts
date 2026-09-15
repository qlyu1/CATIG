import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { NButton, NDataTable, NRadioGroup, NTooltip } from 'naive-ui'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'
import zh from '@/i18n/locales/zh-CN'
import en from '@/i18n/locales/en-US'
import TargetResolutionTable from './TargetResolutionTable.vue'

enableAutoUnmount(afterEach)
const rows = (count: number) => Array.from({ length: count }, (_, i) => ({ input_value: `GENE_${i + 1}`, status: 'not_found' as const, candidates: [] }))
describe('gene resolution table', () => {
  it('keeps guidance out of rows and exposes it through a keyboard-accessible tooltip', async () => {
    const wrapper = mount(TargetResolutionTable, { props: { results: rows(1) }, global: { plugins: [createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zh } })] } })
    expect(wrapper.get('tbody').text()).toContain('未找到')
    expect(wrapper.get('tbody').text()).not.toContain('请核对 ID')
    const trigger = wrapper.get('.resolution-status__trigger')
    expect(trigger.element.tagName).toBe('BUTTON')
    expect(trigger.attributes('aria-label')).toContain('请核对 ID')
    await trigger.trigger('focus')
    await flushPromises()
    const tooltip = wrapper.get('.resolution-status').getComponent(NTooltip)
    expect(tooltip.props('show')).toBe(true)
    expect(document.body.textContent).toContain('请核对 ID')
    await trigger.trigger('keydown', { key: 'Escape' })
    expect(tooltip.props('show')).toBe(false)
  })
  it('keeps the current page during streaming and filters issues without treating pending rows as failures', async () => {
    const wrapper = mount(TargetResolutionTable, { props: { results: rows(45) }, global: { plugins: [createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zh } })] } })
    const table = wrapper.getComponent(NDataTable)
    table.vm.$emit('update:page', 2)
    await wrapper.vm.$nextTick()
    await wrapper.setProps({ results: rows(45).map((row, i) => ({ ...row, status: i === 0 ? 'error' : 'pending', lookup_error_code: i === 0 ? 'UNIPROT_UNAVAILABLE' : null })) })
    expect(table.props('pagination')).toMatchObject({ page: 2 })
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'query_failed')
    await wrapper.vm.$nextTick()
    expect(table.props('pagination')).toMatchObject({ page: 1 })
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    const retry = wrapper.findAllComponents(NButton).find(button => button.text().includes('重试蛋白查询'))!
    await retry.trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
    await wrapper.setProps({ busy: true })
    expect(retry.props('disabled')).toBe(true)
  })
  it.each(['zh-CN', 'en-US'])('paginates all results and resets after new identification (%s)', async locale => {
    const wrapper = mount(TargetResolutionTable, { props: { results: rows(45) }, global: { plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })] } })
    const table = wrapper.getComponent(NDataTable)
    expect(wrapper.findAll('tbody tr')).toHaveLength(20)
    expect(wrapper.find('tbody')!.text()).toContain('GENE_1')
    expect(wrapper.find('tbody')!.text()).not.toContain('GENE_21')
    table.vm.$emit('update:page', 2)
    await wrapper.vm.$nextTick()
    expect(wrapper.find('tbody')!.text()).toContain('GENE_21')
    table.vm.$emit('update:page-size', 50)
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('tbody tr')).toHaveLength(45)
    expect(table.props('pagination')).toMatchObject({ page: 1, pageSize: 50 })
    table.vm.$emit('update:page', 2)
    await wrapper.setProps({ results: rows(2) })
    expect(table.props('pagination')).toMatchObject({ page: 1 })
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
  })

  it('separates unfinished and deleted entries from retryable failures without selection controls', async () => {
    const wrapper = mount(TargetResolutionTable, {
      props: { results: [
        { input_value: 'H2afy2', status: 'not_found', candidates: [], protein_lookup_issue: 'deleted' },
        { input_value: 'P12883', status: 'error', candidates: [], lookup_error_code: 'IDENTIFICATION_INCOMPLETE' },
        { input_value: 'TP53', status: 'error', candidates: [], lookup_error_code: 'GENE_REFERENCE_INVALID' },
      ] },
      global: { plugins: [createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zh } })] },
    })
    expect(wrapper.find('input[type="checkbox"]').exists()).toBe(false)
    expect(wrapper.findAllComponents(NButton).some(button => button.text().includes('重试蛋白查询'))).toBe(false)
    expect(wrapper.get('tbody').text()).toContain('条目已失效')
    expect(wrapper.get('tbody').text()).toContain('未完成')
    expect(wrapper.get('tbody').text()).toContain('参考数据异常')
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'unidentified')
    await wrapper.vm.$nextTick()
    expect(wrapper.getComponent(NDataTable).props('data')).toHaveLength(3)
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'query_failed')
    await wrapper.vm.$nextTick()
    expect(wrapper.getComponent(NDataTable).props('data')).toHaveLength(0)
  })
})
