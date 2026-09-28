import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { NMessageProvider, NPopconfirm } from 'naive-ui'
import { createPinia } from 'pinia'
import { defineComponent, h } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'
import zh from '@/i18n/locales/zh-CN'
import { getAdminTask, retryAdminTask, type AdminTaskDetail } from '@/services/admin'
import AdminTaskDetailView from './AdminTaskDetailView.vue'

vi.mock('@/services/admin', () => ({ getAdminTask: vi.fn(), retryAdminTask: vi.fn(), cancelAdminTask: vi.fn(), downloadAdminArtifact: vi.fn() }))
enableAutoUnmount(afterEach)
afterEach(() => vi.clearAllMocks())

it('shows failed-task logs even without artifacts and clears old diagnostics on retry', async () => {
  const detail: AdminTaskDetail = {
    task: { id: 'tsk_test', project_name: 'Library', status: 'failed', species: 'human', assembly: 'hg38',
      mode: 'CRISPRi', stage: 'off_target', progress: 0.45, target_count: 1000, skipped_target_count: 0, attempt: 1,
      created_at: '2026-09-21T00:00:00Z', updated_at: '2026-09-21T01:00:00Z',
      algorithm_profile_id: 'contexttss-crispr-v2', algorithm_profile_version: '0.9.0',
      reference_release_id: 'test-reference', diagnostic_id: 'diag_test', error_code: 'DESIGN_PIPELINE_FAILED' },
    specification: {}, artifacts: [], error_message: 'Pipeline failed',
    diagnostic_log: 'RuntimeError: configured row limit', diagnostic_log_truncated: false,
  }
  vi.mocked(getAdminTask).mockResolvedValue(detail)
  vi.mocked(retryAdminTask).mockResolvedValue({ ...detail.task, status: 'queued', diagnostic_id: null, error_code: null })
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/admin/tasks', name: 'admin-tasks', component: { template: '<div />' } },
    { path: '/admin/tasks/:taskId', component: { template: '<div />' } },
  ] })
  await router.push('/admin/tasks/tsk_test')
  const wrapper = mount(defineComponent({ setup: () => () => h(NMessageProvider, null, { default: () => h(AdminTaskDetailView) }) }), {
    global: { plugins: [createPinia(), router, createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zh } })] },
  })
  await flushPromises()
  expect(wrapper.get('.diagnostic-log').text()).toContain('RuntimeError: configured row limit')
  wrapper.getComponent(NPopconfirm).vm.$emit('positive-click')
  await flushPromises()
  expect(retryAdminTask).toHaveBeenCalledWith('tsk_test')
  expect(wrapper.find('.diagnostic-panel').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('Pipeline failed')
})
