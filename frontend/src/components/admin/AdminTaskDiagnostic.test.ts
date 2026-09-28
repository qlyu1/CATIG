import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { copyText } from '@/utils/clipboard'
import AdminTaskDiagnostic from './AdminTaskDiagnostic.vue'

vi.mock('@/utils/clipboard', () => ({ copyText: vi.fn() }))
enableAutoUnmount(afterEach)
afterEach(() => vi.clearAllMocks())
function setup(locale: string, log: string | null = 'Traceback:\nRuntimeError: configured row limit', truncated = false) {
  return mount(AdminTaskDiagnostic, { props: { log, truncated }, global: { plugins: [
    createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } }),
  ] } })
}
describe.each(['zh-CN', 'en-US'])('admin failure log in %s', locale => {
  it('displays escaped log text and copies the exact content', async () => {
    const log = 'Traceback:\nRuntimeError: configured row limit\n<script>alert(1)</script>'
    vi.mocked(copyText).mockResolvedValue(true)
    const wrapper = setup(locale, log)
    expect(wrapper.get('pre').text()).toBe(log)
    expect(wrapper.find('script').exists()).toBe(false)
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(copyText).toHaveBeenCalledWith(log)
    expect(wrapper.get('button').text()).toBe(locale === 'zh-CN' ? '已复制' : 'Copied')
    await wrapper.setProps({ log: 'new attempt' })
    expect(wrapper.get('button').text()).toBe(locale === 'zh-CN' ? '复制日志' : 'Copy log')
  })
  it('explains unavailable logs and disables copying', () => {
    const wrapper = setup(locale, null)
    expect(wrapper.find('pre').exists()).toBe(false)
    expect(wrapper.get('button').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[role="status"]').text()).toContain('Worker')
  })
  it('shows truncation and a manual-copy fallback', async () => {
    vi.mocked(copyText).mockResolvedValue(false)
    const wrapper = setup(locale, 'traceback', true)
    expect(wrapper.get('[role="status"]').text()).toContain(locale === 'zh-CN' ? '开头与结尾' : 'beginning and end')
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="status"]').text()).toContain(locale === 'zh-CN' ? '手动复制' : 'manually')
  })
})
