import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { getExamples, type PublicExampleList } from '@/services/examples'
import ExampleProjects from './ExampleProjects.vue'

vi.mock('@/services/examples', () => ({ getExamples: vi.fn() }))
enableAutoUnmount(afterEach)
beforeEach(() => vi.resetAllMocks())
const item = { id: 'tsk_public', project_name: 'Human example', species: 'human', assembly: 'hg38', mode: 'CRISPRi',
  target_count: 2, skipped_target_count: 1 } as PublicExampleList['items'][number]
async function setup(locale = 'zh-CN') {
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/help', component: { template: '<div />' } },
    { path: '/examples/:taskId', name: 'public-example', component: { template: '<div />' } },
  ] })
  await router.push('/help')
  const wrapper = mount(ExampleProjects, { global: { plugins: [router,
    createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })], stubs: { RouterLink: false } } })
  await flushPromises()
  return wrapper
}
describe.each(['zh-CN', 'en-US'])('public examples in %s', locale => {
  it('links to actual public tasks without credentials', async () => {
    vi.mocked(getExamples).mockResolvedValue({ items: [item] })
    const wrapper = await setup(locale)
    expect(wrapper.text()).toContain('Human example')
    expect(wrapper.text()).toContain(locale === 'zh-CN' ? '3 个基因' : '3 genes')
    expect(wrapper.get('a').attributes('href')).toBe('/examples/tsk_public')
    expect(wrapper.text()).not.toContain('access_token')
  })
  it('hides the section when no examples have been published', async () => {
    vi.mocked(getExamples).mockResolvedValue({ items: [] })
    expect((await setup(locale)).find('section').exists()).toBe(false)
  })
})
it('offers a retry without affecting the help document', async () => {
  vi.mocked(getExamples).mockRejectedValueOnce(new Error('offline')).mockResolvedValue({ items: [item] })
  const wrapper = await setup()
  expect(wrapper.find('[role="status"]').exists()).toBe(true)
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(wrapper.find('[role="status"]').exists()).toBe(false)
  expect(wrapper.text()).toContain('Human example')
})
