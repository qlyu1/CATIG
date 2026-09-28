import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { NMessageProvider, NModal, NPagination, NSelect } from 'naive-ui'
import { createPinia } from 'pinia'
import { defineComponent, h } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { getAdminTasks, setAdminTaskExample, type AdminTask } from '@/services/admin'
import AdminTaskTable from '@/components/admin/AdminTaskTable.vue'
import AdminTasksView from './AdminTasksView.vue'

vi.mock('@/services/admin', () => ({ getAdminTasks: vi.fn(), cancelAdminTask: vi.fn(), retryAdminTask: vi.fn(), setAdminTaskExample: vi.fn() }))
enableAutoUnmount(afterEach)
afterEach(() => {
  vi.useRealTimers()
  vi.clearAllMocks()
})

const task: AdminTask = {
  id: 'tsk_test', project_name: 'Human library', status: 'cancelled', species: 'human', assembly: 'hg38',
  mode: 'CRISPRi', stage: null, progress: 0, target_count: 1000, skipped_target_count: 0, attempt: 1,
  created_at: '2026-09-21T00:00:00Z', updated_at: '2026-09-21T01:00:00Z',
  algorithm_profile_id: 'contexttss-crispr-v2', algorithm_profile_version: '0.9.0',
  reference_release_id: 'test-reference', diagnostic_id: null, error_code: null,
}

describe.each(['zh-CN', 'en-US'] as const)('Admin task workspace in %s', locale => {
  it('groups filters, task rows and pagination while preserving search requests', async () => {
    vi.mocked(getAdminTasks).mockResolvedValue({ items: [task], page: 1, page_size: 25, total: 1 })
    const router = createRouter({ history: createMemoryHistory(), routes: [
      { path: '/admin/tasks', component: { template: '<div />' } },
      { path: '/admin/tasks/:taskId', name: 'admin-task-detail', component: { template: '<div />' } },
    ] })
    await router.push('/admin/tasks')
    const wrapper = mount(defineComponent({ setup: () => () => h(NMessageProvider, null, { default: () => h(AdminTasksView) }) }), {
      global: { plugins: [createPinia(), router, createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })], stubs: { RouterLink: false } },
    })
    await flushPromises()
    expect(wrapper.findAll('.admin-panel')).toHaveLength(1)
    const panel = wrapper.get('.task-panel')
    expect(panel.find('.task-filters input').exists()).toBe(true)
    expect(panel.get('tbody').text()).toContain('Human library')
    expect(panel.get('tbody').text()).toContain(locale === 'zh-CN' ? '已取消' : 'Cancelled')
    expect(panel.find('.admin-pagination').exists()).toBe(true)
    expect(panel.get('.task-results').find('table').exists()).toBe(true)
    expect(panel.get('.task-results').find('.admin-pagination').exists()).toBe(false)
    expect(panel.get('a').attributes('href')).toBe('/admin/tasks/tsk_test')
    const exampleSelect = panel.findAllComponents(NSelect).find(item => item.attributes('aria-label') === (locale === 'zh-CN' ? '按任务类型筛选' : 'Filter by task type'))!
    exampleSelect.vm.$emit('update:value', 'example')
    await flushPromises()
    expect(getAdminTasks).toHaveBeenLastCalledWith({ page: 1, pageSize: 25, isExample: true })
    exampleSelect.vm.$emit('update:value', 'all')
    await flushPromises()

    const completed = { ...task, status: 'completed' as const, is_example: false }
    wrapper.getComponent(AdminTaskTable).vm.$emit('example', completed)
    await flushPromises()
    expect(wrapper.getComponent(NModal).props('show')).toBe(true)
    expect(setAdminTaskExample).not.toHaveBeenCalled()
    vi.mocked(setAdminTaskExample).mockResolvedValue({ ...completed, is_example: true })
    wrapper.getComponent(NModal).vm.$emit('positive-click')
    await flushPromises()
    expect(setAdminTaskExample).toHaveBeenCalledWith(task.id, true)
    expect(wrapper.getComponent(NModal).props('show')).toBe(false)
    expect(panel.get('.task-pagination-summary').text()).toBe(locale === 'zh-CN' ? '第 1–1 条 · 共 1 个任务' : '1–1 of 1 tasks')
    expect(wrapper.getComponent(NPagination).props('showQuickJumper')).toBe(true)

    vi.mocked(getAdminTasks).mockResolvedValue({ items: [task], page: 3, page_size: 25, total: 51 })
    wrapper.getComponent(NPagination).vm.$emit('update:page', 3)
    await flushPromises()
    expect(getAdminTasks).toHaveBeenLastCalledWith({ page: 3, pageSize: 25 })
    expect(panel.get('.task-pagination-summary').text()).toBe(locale === 'zh-CN' ? '第 51–51 条 · 共 51 个任务' : '51–51 of 51 tasks')

    vi.mocked(getAdminTasks).mockResolvedValue({ items: [task], page: 1, page_size: 50, total: 1 })
    wrapper.getComponent(NPagination).vm.$emit('update:pageSize', 50)
    await flushPromises()
    expect(getAdminTasks).toHaveBeenLastCalledWith({ page: 1, pageSize: 50 })

    vi.mocked(getAdminTasks).mockResolvedValue({ items: [], page: 1, page_size: 50, total: 0 })
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await panel.get('.task-filters input').setValue('Human')
    await vi.advanceTimersByTimeAsync(400)
    expect(getAdminTasks).toHaveBeenLastCalledWith({ page: 1, pageSize: 50, query: 'Human' })
    expect(panel.get('.task-pagination-summary').text()).toBe(locale === 'zh-CN' ? '共 0 个任务' : '0 tasks')
    expect(wrapper.findComponent(NPagination).exists()).toBe(false)
  })
})
