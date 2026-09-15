import { mount } from '@vue/test-utils'
import { NTag } from 'naive-ui'
import { describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import { resultLimitationKeys } from '@/constants/resultLimitations'
import zhCN from '@/i18n/locales/zh-CN'
import type { QcDocument } from '@/services/tasks'

import TaskQcPanel from './TaskQcPanel.vue'

describe('TaskQcPanel', () => {
  it('renders unexecuted checks neutrally and translates every shared scope statement', () => {
    const qc: QcDocument = {
      schema_version: '1.1', task_id: 'tsk_test', overall_status: 'fail',
      checks: [{ category: 'off_target', status: 'not_run', code: 'CRISPRITZ_CFD_NOT_RUN', title: 'Not run' }],
      limitations: Object.keys(resultLimitationKeys),
    }
    const wrapper = mount(TaskQcPanel, {
      props: { qc },
      global: { plugins: [createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zhCN } })] },
    })
    expect(wrapper.findComponent(NTag).props('type')).toBe('default')
    expect(wrapper.findComponent(NTag).text()).toBe('未执行')
    expect(wrapper.text()).toContain('没有合格候选进入脱靶计算')
    const scope = wrapper.get('.qc-limitations').text()
    expect(scope).toContain('邻近 TSS 检查')
    expect(scope).not.toContain('task.results.limitations.')
    expect(scope).not.toContain('Outputs contain')
    wrapper.unmount()
  })
})
