import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { getExample, type PublicExampleDetail } from '@/services/examples'
import PublicExampleView from './PublicExampleView.vue'
import TaskResultsPanel from '@/components/tasks/TaskResultsPanel.vue'

const history = vi.hoisted(() => ({ saveTaskAccess: vi.fn(), saveTaskHistory: vi.fn(), readTaskCredential: vi.fn() }))
vi.mock('@/services/examples', () => ({ getExample: vi.fn(), downloadExampleArchive: vi.fn() }))
vi.mock('@/services/browserStorage', () => history)
enableAutoUnmount(afterEach)
beforeEach(() => vi.resetAllMocks())
const detail = { task: { id: 'tsk_example', project_name: 'Real example' }, result: {}, qc: {} } as PublicExampleDetail
async function setup() {
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/examples/:taskId', component: PublicExampleView },
    { path: '/help', name: 'help', component: { template: '<div />' } },
  ] })
  await router.push('/examples/tsk_example')
  const wrapper = mount(PublicExampleView, { global: {
    plugins: [router, createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zh, 'en-US': en } })],
    stubs: { TaskResultsPanel: true, RouterLink: false },
  } })
  await flushPromises()
  return { wrapper, router }
}
it('reuses the results UI in public mode without importing task history', async () => {
  vi.mocked(getExample).mockResolvedValue(detail)
  const { wrapper } = await setup()
  expect(wrapper.get('h1').text()).toBe('Real example')
  expect(wrapper.getComponent(TaskResultsPanel).props('publicExample')).toBe(true)
  expect(wrapper.getComponent(TaskResultsPanel).props('accessToken')).toBe('')
  expect(wrapper.get('a').attributes('href')).toBe('/help')
  for (const call of Object.values(history)) expect(call).not.toHaveBeenCalled()
})
it('clears the previous task and retries failures when navigating', async () => {
  vi.mocked(getExample).mockResolvedValueOnce(detail).mockRejectedValueOnce(new Error('unavailable'))
  const { wrapper, router } = await setup()
  await router.push('/examples/tsk_other')
  await flushPromises()
  expect(wrapper.findComponent(TaskResultsPanel).exists()).toBe(false)
  expect(wrapper.text()).not.toContain('Real example')
  vi.mocked(getExample).mockResolvedValue(detail)
  await wrapper.get('.example-retry').trigger('click')
  await flushPromises()
  expect(wrapper.findComponent(TaskResultsPanel).exists()).toBe(true)
})
