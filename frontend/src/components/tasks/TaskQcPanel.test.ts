import { enableAutoUnmount, mount } from '@vue/test-utils'
import { NTag } from 'naive-ui'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import { resultLimitationKeys } from '@/constants/resultLimitations'
import zhCN from '@/i18n/locales/zh-CN'
import enUS from '@/i18n/locales/en-US'
import type { QcDocument, ResultOverview } from '@/services/tasks'

import TaskQcPanel from './TaskQcPanel.vue'

enableAutoUnmount(afterEach)
const result: ResultOverview = {
  task_id: 'tsk_test', mode: 'CRISPRi', assembly: 'hg38', guides_per_gene: 6,
  algorithm_profile_id: 'test-profile', algorithm_profile_version: '1.2', reference_release_id: 'ref-test',
  checked_target_count: 12, skipped_target_count: 2,
  summary: { target_count: 10, designed_target_count: 6, partial_target_count: 3, failed_target_count: 1,
    candidate_count: 1000, shortlist_count: 900, selected_guide_count: 42, coverage_fraction: 0.9, qc_status: 'review' },
  off_target: { engine: 'CRISPRitz', engine_version: '2.6.6', score_model: 'CFD', maximum_mismatches: 3,
    searched_guide_count: 450, status: 'completed', bulges_included: false, population_variants_included: false },
}
type Check = QcDocument['checks'][number]
function check(code: string, status: Check['status'] = 'pass'): Check {
  return { code, status, category: 'target', title: 'Backend check title' }
}

describe.each(['zh-CN', 'en-US'] as const)('TaskQcPanel (%s)', locale => {
  const chinese = locale === 'zh-CN'
  function setup(checks: Check[], overview = result, overall: QcDocument['overall_status'] = 'review') {
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zhCN, 'en-US': enUS } })
    const wrapper = mount(TaskQcPanel, {
      props: { qc: { schema_version: '1.1', task_id: 'tsk_test', overall_status: overall, checks,
        limitations: Object.keys(resultLimitationKeys) }, result: overview },
      global: { plugins: [i18n] },
    })
    return { wrapper, t: i18n.global.t }
  }

  it('renders unexecuted checks neutrally and translates every shared scope statement', () => {
    const zero = { ...result, summary: { ...result.summary, candidate_count: 0, selected_guide_count: 0 },
      off_target: { ...result.off_target, status: 'not_run' as const, searched_guide_count: 0 } }
    const { wrapper, t } = setup([check('GUIDE_FILTERS_APPLIED', 'not_run'), check('CRISPRITZ_CFD_NOT_RUN', 'not_run')], zero, 'fail')
    for (const tag of wrapper.findAllComponents(NTag)) {
      expect(tag.props('type')).toBe('default')
      expect(tag.text()).toBe(t('task.results.qc.checkStatus.not_run'))
    }
    expect(wrapper.get('h3').text()).toBe(t('task.results.qcStatus.fail'))
    const checks = wrapper.get('.qc-list').text()
    expect(checks).toContain(chinese ? '没有候选进入' : 'No candidates entered')
    expect(checks).toContain(chinese ? '没有合格候选进入脱靶计算' : 'No eligible candidate entered off-target assessment')
    expect(checks).toContain(chinese ? '候选总数：0' : 'Candidate total: 0')
    expect(checks).toContain(chinese ? '实际评估的去重序列：0' : 'Unique sequences assessed: 0')
    expect(checks).not.toContain(chinese ? '已应用' : 'were applied')
    for (const key of Object.values(resultLimitationKeys)) expect(wrapper.get('.qc-limitations').text()).toContain(t(key))
    expect(wrapper.text()).not.toContain('task.results.')
  })

  it.each([
    ['TARGET_EVIDENCE_EVALUATED', 'pass', '均有可用靶点证据', 'have usable target evidence'],
    ['TARGET_EVIDENCE_EVALUATED', 'fail', '缺少可用靶点证据', 'lack usable target evidence'],
    ['GUIDE_FILTERS_APPLIED', 'pass', '包含未通过过滤', 'includes candidates that did not pass'],
    ['CRISPRITZ_CFD_COMPLETE', 'pass', '不代表脱靶风险合格', 'does not establish acceptable off-target risk'],
    ['FINAL_SELECTION_COMPLETE', 'pass', '均已满足', 'all meet the requested guide quota'],
    ['FINAL_SELECTION_COMPLETE', 'warning', '配额不足或没有可入选候选', 'fewer guides than requested or no eligible candidates'],
    ['FINAL_SELECTION_COMPLETE', 'fail', '没有入选序列', 'No guides were selected'],
    ['REGULATORY_CONTEXT_ASSESSED', 'pass', '当前注释与窗口范围内', 'within the current annotation and window'],
  ] as const)('explains %s / %s without changing its status', (code, status, zhText, enText) => {
    const { wrapper } = setup([check(code, status)])
    expect(wrapper.get('.qc-list').text()).toContain(chinese ? zhText : enText)
    expect(wrapper.findComponent(NTag).props('type')).toBe({ pass: 'success', warning: 'warning', fail: 'error' }[status])
    expect(wrapper.get('code').text()).toBe(code)
  })

  it.each(['pass', 'warning', 'fail', 'not_run'] as const)('groups the title and %s status above explanations and metadata', status => {
    const { wrapper, t } = setup([check('FINAL_SELECTION_COMPLETE', status)])
    const item = wrapper.get('.qc-item')
    const heading = item.get('.qc-item-heading')
    expect(heading.get('h4').text()).toBe(t('task.results.qc.codes.FINAL_SELECTION_COMPLETE.title'))
    expect(heading.getComponent(NTag).text()).toBe(t(`task.results.qc.checkStatus.${status}`))
    expect(heading.element.firstElementChild?.tagName).toBe('H4')
    expect(item.find('.qc-status').exists()).toBe(false)
    expect(item.get('.qc-item-body .qc-evidence').exists()).toBe(true)
    expect(item.get('.qc-item-meta code').text()).toBe('FINAL_SELECTION_COMPLETE')
    expect(item.get('.qc-item-meta').text()).toContain(t('task.results.qc.category.target'))
    expect(Array.from(item.element.children).map(child => child.tagName)).toEqual(['HEADER', 'DIV', 'FOOTER'])
  })

  it('uses actual counts and task versions, keeping skipped targets and the shortlist distinct', async () => {
    const { wrapper, t } = setup(['SPECIFICATION_VALID', 'GUIDE_FILTERS_APPLIED', 'CRISPRITZ_CFD_COMPLETE',
      'FINAL_SELECTION_COMPLETE', 'VERSIONS_PINNED'].map(code => check(code)))
    for (const [key, value] of Object.entries({ checked: 12, targets: 10, skipped: 2, candidates: 1000,
      assessed: 450, mismatches: 3, designed: 6, partial: 3, failed: 1, selected: 42,
      algorithm: 'test-profile', version: '1.2', reference: 'ref-test' })) {
      expect(wrapper.get('.qc-list').text()).toContain(t(`task.results.qc.evidence.${key}`, { value }))
    }
    expect(wrapper.get('.qc-list').text()).not.toContain('900')
    expect(wrapper.get('.qc-list').text()).toContain(chinese ? '不计为设计失败' : 'not counted as design failures')
    await wrapper.findAll('button')[0]!.trigger('click')
    await wrapper.findAll('button')[1]!.trigger('click')
    expect(wrapper.emitted('showGenes')).toEqual([['partial'], ['failed']])
  })

  it.each(['REGULATORY_CONTEXT_UNAVAILABLE', 'REGULATORY_WINDOW_OVERLAP'])('offers an explicitly unfiltered TSS review for %s', async code => {
    const { wrapper } = setup([check(code, 'warning')])
    expect(wrapper.text()).toContain(chinese ? '此入口显示全部基因' : 'This action shows all genes')
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('showGenes')).toEqual([['all']])
  })

  it('hides quota actions for zero problem counts and preserves the overall pass status', () => {
    const { wrapper, t } = setup([check('FINAL_SELECTION_COMPLETE')], {
      ...result, summary: { ...result.summary, partial_target_count: 0, failed_target_count: 0 },
    }, 'pass_with_limitations')
    expect(wrapper.find('button').exists()).toBe(false)
    expect(wrapper.get('h3').text()).toBe(t('task.results.qcStatus.pass_with_limitations'))
  })

  it('keeps unknown backend titles and codes without invented evidence or actions', () => {
    const { wrapper, t } = setup([check('FUTURE_CHECK_WITH_A_LONG_CODE', 'warning')])
    expect(wrapper.get('.qc-item-heading h4').text()).toBe('Backend check title')
    expect(wrapper.get('code').text()).toBe('FUTURE_CHECK_WITH_A_LONG_CODE')
    expect(wrapper.find('.qc-evidence').exists()).toBe(false)
    expect(wrapper.find('button').exists()).toBe(false)
    expect(wrapper.get('h3').text()).toBe(t('task.results.qcStatus.review'))
  })
})
