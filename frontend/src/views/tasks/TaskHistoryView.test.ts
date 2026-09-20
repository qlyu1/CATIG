import { DOMWrapper, enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { NInput, NModal, NPagination, NRadioGroup, NSelect } from 'naive-ui'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { ApiError, type ProblemDetails } from '@/api/http'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import TaskHistoryView from './TaskHistoryView.vue'

const storage = vi.hoisted(() => ({
  listTaskHistory: vi.fn(), listTaskCredentials: vi.fn(), saveTaskHistory: vi.fn(),
  readTaskCredential: vi.fn(), removeLocalTask: vi.fn(),
}))
const api = vi.hoisted(() => ({ deleteDesignTask: vi.fn(), getDesignTask: vi.fn() }))
vi.mock('@/services/browserStorage', () => storage)
vi.mock('@/services/tasks', () => api)
enableAutoUnmount(afterEach)

beforeEach(() => {
  vi.resetAllMocks()
  localStorage.clear()
  storage.listTaskHistory.mockResolvedValue([{ snapshot: { id: 'tsk_one', project_name: 'My design', status: 'completed',
    species: 'human', assembly: 'hg38', mode: 'CRISPRi', target_count: 4, updated_at: '2026-09-20T00:00:00Z' }, savedAt: '' }])
  storage.listTaskCredentials.mockResolvedValue([])
  storage.readTaskCredential.mockResolvedValue({ accessToken: 'tat_private' })
  storage.removeLocalTask.mockResolvedValue(undefined)
  api.deleteDesignTask.mockResolvedValue(undefined)
})

describe.each(['zh-CN', 'en-US'].flatMap(locale => ['table', 'cards'].map(view => ({ locale, view }))))('task deletion in $locale / $view', ({ locale, view }) => {
  async function setup() {
    localStorage.setItem('vivo-sgrna:history-view', view)
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(TaskHistoryView, { attachTo: document.body, global: { plugins: [i18n] } })
    await flushPromises()
    return { wrapper, t: i18n.global.t }
  }

  it('confirms irreversible server deletion before making a request', async () => {
    const { wrapper, t } = await setup()
    await wrapper.get('.task-delete').trigger('click')
    await flushPromises()
    expect(wrapper.getComponent(NModal).props('show')).toBe(true)
    expect(document.body.textContent).toContain(t('history.deleteWarning'))
    expect(api.deleteDesignTask).not.toHaveBeenCalled()
    const dialog = new DOMWrapper(document.querySelector('.n-dialog')!)
    await dialog.findAll('button').find(button => button.text() === t('history.confirmDelete'))!.trigger('click')
    await flushPromises()
    expect(api.deleteDesignTask).toHaveBeenCalledExactlyOnceWith('tsk_one', 'tat_private')
    expect(wrapper.find('.task-name').exists()).toBe(false)
    expect(wrapper.getComponent(NModal).props('show')).toBe(false)
  })

  it('leaves the task untouched when the confirmation is dismissed', async () => {
    const { wrapper } = await setup()
    await wrapper.get('.task-delete').trigger('click')
    wrapper.getComponent(NModal).vm.$emit('update:show', false)
    await flushPromises()
    expect(api.deleteDesignTask).not.toHaveBeenCalled()
    expect(storage.removeLocalTask).not.toHaveBeenCalled()
    expect(wrapper.find('.task-name').exists()).toBe(true)
  })

  it('shows the local storage explanation only in the subtitle', async () => {
    const { wrapper, t } = await setup()
    expect(wrapper.get('.history-heading p').text()).toBe(t('history.description'))
    const heading = wrapper.get('.history-heading')
    expect([...heading.element.children].map(node => node.tagName.toLowerCase())).toEqual(['h1', 'router-link-stub', 'p'])
    expect(wrapper.find('.local-note').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Local browser record')
  })

  it('separately confirms local removal for expired or inaccessible tasks', async () => {
    api.deleteDesignTask.mockRejectedValue(new ApiError({ code: 'TASK_NOT_FOUND' } as ProblemDetails, new Response(null, { status: 404 })))
    const { wrapper, t } = await setup()
    await wrapper.get('.task-delete').trigger('click')
    wrapper.getComponent(NModal).vm.$emit('positive-click')
    await flushPromises()
    expect(storage.removeLocalTask).not.toHaveBeenCalled()
    expect(wrapper.getComponent(NModal).props('positiveText')).toBe(t('history.removeLocal'))
    expect(document.body.textContent).toContain(t('history.localRemovalNotice'))
    wrapper.getComponent(NModal).vm.$emit('positive-click')
    await flushPromises()
    expect(storage.removeLocalTask).toHaveBeenCalledExactlyOnceWith('tsk_one')
    expect(api.deleteDesignTask).toHaveBeenCalledTimes(1)
  })
})

async function setupList(count = 15) {
  storage.listTaskHistory.mockResolvedValue(Array.from({ length: count }, (_, index) => ({
    snapshot: { id: `tsk_${index + 1}`, project_name: `Project ${index + 1}`, status: index % 2 ? 'running' : 'completed',
      species: index % 2 ? 'mouse' : 'human', assembly: index % 2 ? 'mm10' : 'hg38', mode: 'CRISPRi',
      stage: index % 2 ? 'off_target' : 'artifacts', target_count: 1000, updated_at: '2026-09-20T00:00:00Z' }, savedAt: '',
  })))
  const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zh, 'en-US': en } })
  const wrapper = mount(TaskHistoryView, { global: { plugins: [i18n], stubs: { RouterLink: { template: '<a><slot /></a>' } } } })
  await flushPromises()
  return wrapper
}

it('defaults to a paginated table and remembers a card selection without fetching task details', async () => {
  const wrapper = await setupList()
  expect(wrapper.findAll('tbody tr')).toHaveLength(12)
  expect(wrapper.getComponent(NPagination).props('pageCount')).toBe(2)
  wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'cards')
  await flushPromises()
  expect(wrapper.find('table').exists()).toBe(false)
  expect(wrapper.findAll('.task-card')).toHaveLength(12)
  expect(localStorage.getItem('vivo-sgrna:history-view')).toBe('cards')
  expect(api.getDesignTask).not.toHaveBeenCalled()
  wrapper.unmount()
  const restored = await setupList()
  expect(restored.findAll('.task-card')).toHaveLength(12)
})

it('shares search and status filters across views, resets pagination and recovers from no matches', async () => {
  const wrapper = await setupList()
  wrapper.getComponent(NPagination).vm.$emit('update:page', 2)
  await flushPromises()
  expect(wrapper.findAll('tbody tr')).toHaveLength(3)
  await wrapper.getComponent(NInput).get('input').setValue('PROJECT 2')
  await flushPromises()
  expect(wrapper.findAll('.task-name').map(node => node.text())).toEqual(['Project 2'])
  wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'cards')
  await flushPromises()
  expect(wrapper.findAll('.task-card')).toHaveLength(1)
  wrapper.getComponent(NSelect).vm.$emit('update:value', 'completed')
  await flushPromises()
  expect(wrapper.find('.task-card').exists()).toBe(false)
  expect(wrapper.text()).toContain('没有符合条件的任务')
  await wrapper.get('.history-empty button').trigger('click')
  await flushPromises()
  expect(wrapper.findAll('.task-card')).toHaveLength(12)
  expect(wrapper.getComponent(NPagination).props('page')).toBe(1)
  await wrapper.getComponent(NInput).get('input').setValue('tsk_15')
  await flushPromises()
  expect(wrapper.findAll('.task-name').map(node => node.text())).toEqual(['Project 15'])
})

it('returns to the previous page when deleting the last task on the current page', async () => {
  const wrapper = await setupList(13)
  wrapper.getComponent(NPagination).vm.$emit('update:page', 2)
  await flushPromises()
  expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  await wrapper.get('.task-delete').trigger('click')
  wrapper.getComponent(NModal).vm.$emit('positive-click')
  await flushPromises()
  expect(wrapper.findAll('tbody tr')).toHaveLength(12)
  expect(wrapper.getComponent(NPagination).props('pageCount')).toBe(1)
  expect(wrapper.getComponent(NPagination).props('page')).toBe(1)
  expect(api.deleteDesignTask).toHaveBeenCalledExactlyOnceWith('tsk_13', 'tat_private')
})

it('does not show completed tasks as still in a calculation stage or present snapshot progress as a percentage', async () => {
  const wrapper = await setupList(2)
  const rows = wrapper.findAll('tbody tr')
  expect(rows[0]!.find('.task-stage').exists()).toBe(false)
  expect(rows[1]!.get('.task-stage').text()).toBe(zh.task.stage.off_target)
  expect(wrapper.text()).not.toContain('%')
})

it('changes page size for both views and keeps pagination visible for a single page', async () => {
  const wrapper = await setupList(25)
  wrapper.getComponent(NPagination).vm.$emit('update:page', 3)
  await flushPromises()
  expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  wrapper.getComponent(NPagination).vm.$emit('update:page-size', 24)
  await flushPromises()
  expect(wrapper.getComponent(NPagination).props('page')).toBe(1)
  expect(wrapper.findAll('tbody tr')).toHaveLength(24)
  wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'cards')
  await flushPromises()
  expect(wrapper.findAll('.task-card')).toHaveLength(24)
  wrapper.getComponent(NPagination).vm.$emit('update:page-size', 48)
  await flushPromises()
  expect(wrapper.findAll('.task-card')).toHaveLength(25)
  expect(wrapper.getComponent(NPagination).props('pageCount')).toBe(1)
  expect(wrapper.getComponent(NPagination).props('showSizePicker')).toBe(true)
  expect(wrapper.get('.history-pagination .history-result-count').text()).toBe('显示 25 / 25 个任务')
  expect(wrapper.findAll('.history-result-count')).toHaveLength(1)
})
