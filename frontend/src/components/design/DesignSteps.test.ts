import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { NButton, NInput, NUpload, NUploadDragger } from 'naive-ui'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import type { DesignPreflightResponse, DesignSpecification, GeneResolveResponse, StrategyDraft } from '@/types/design'
import ReviewStep from './ReviewStep.vue'
import StrategyStep from './StrategyStep.vue'
import TargetsStep from './TargetsStep.vue'

enableAutoUnmount(afterEach)

const candidate: GeneResolveResponse['results'][number]['candidates'][number] = {
  gene_id: 'test_gene_1',
  gene_symbol: 'TEST_GENE',
  input_value: 'TEST_GENE',
  source: 'manual',
  species: 'human',
  tax_id: 9606,
}

const strategy: StrategyDraft = {
  contextId: '',
  contextLabel: '',
  cellType: '',
  dataSource: 'FANTOM5',
  matchedSampleIds: '',
  tssPolicy: 'dominant_active_tss',
  allowTssFallback: true,
  includeAlternativeTss: false,
  customTssBed: '',
  minimumTpm: 1,
  minimumDetectionFraction: 0.5,
  transcriptPolicy: 'canonical_preferred',
  avoidLastExon: true,
}

function preflight(blockers = 0): DesignPreflightResponse {
  return {
    blocker_count: blockers,
    findings: [{ code: 'OFF_TARGET_SCOPE_LIMITED', severity: 'warning', title: 'Scope limitation' }],
    required_warning_codes: ['OFF_TARGET_SCOPE_LIMITED'],
    targets: [],
    preflight: {
      id: 'test_check',
      input_checksum: 'test_checksum',
      reference_release_id: 'test_reference',
      expires_at: '2026-09-08T00:00:00Z',
    },
  }
}

describe.each(['zh-CN', 'en-US'] as const)('Design steps in %s', locale => {
  function translations() {
    return createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
  }

  function reviewSpecification(): DesignSpecification {
    return {
      schema_version: '1.0', project: { name: 'Review task' },
      organism: { species: 'human', assembly: 'hg38' },
      experiment: { mode: 'CRISPRi', guides_per_gene: 6, nuclease: 'SpCas9', pam: 'NGG' },
      targets: [candidate], preflight: preflight().preflight, acknowledged_warnings: [],
      strategy: {
        kind: 'regulatory', context_id: 'human:test', data_source: 'FANTOM5',
        tss_policy: 'dominant_active_tss', minimum_tpm: 1, minimum_detection_fraction: 0.5,
        include_alternative_tss: false, allow_tss_fallback: true,
      },
    }
  }

  function mountReview(specification: DesignSpecification) {
    const i18n = translations()
    const check = preflight()
    check.required_warning_codes = specification.acknowledged_warnings ?? []
    check.findings = check.required_warning_codes.map(code => ({ code, severity: 'warning', title: code }))
    const wrapper = mount(ReviewStep, {
      props: {
        specification, preflight: check, contextLabel: 'Test context', saveStatus: 'saved',
        busyAction: null, errorCode: null, canSubmit: true, notificationEmail: '',
      },
      global: { plugins: [i18n] },
    })
    return { wrapper, t: i18n.global.t }
  }

  it.each([undefined, []])('describes the default sample scope without a zero-sample or zero-warning message', matchedIds => {
    const specification = reviewSpecification()
    if (specification.strategy.kind !== 'regulatory') throw new Error('Expected regulatory strategy')
    specification.strategy.matched_sample_ids = matchedIds
    const { wrapper, t } = mountReview(specification)
    expect(wrapper.get('.review-ready').text()).toContain(t('design.review.readyDescription'))
    expect(wrapper.find('.review-limitations').exists()).toBe(false)
    const sample = wrapper.findAll('.review-definition-list > div')
      .find(item => item.get('dt').text() === t('design.review.matchedSampleIds'))!
    expect(sample.get('dd').text()).toBe(t('design.review.allContextSamples'))
    expect(wrapper.get('.review-columns').text()).toContain(t('design.review.expressionThreshold'))
  })

  it('shows explicit sample counts and consistent acknowledged task findings', () => {
    const specification = reviewSpecification()
    if (specification.strategy.kind !== 'regulatory') throw new Error('Expected regulatory strategy')
    specification.strategy.matched_sample_ids = ['sample-1', 'sample-2']
    specification.acknowledged_warnings = ['GENERIC_TSS_FALLBACK']
    const { wrapper, t } = mountReview(specification)
    expect(wrapper.get('.review-ready').text()).toContain(t('design.review.readyDescriptionWithWarnings', { count: 1 }))
    expect(wrapper.get('.review-limitations').text()).toContain(t('design.review.limitationsConfirmed', { count: 1 }))
    expect(wrapper.get('.review-columns').text()).toContain(t('design.review.specifiedSamples', { count: 2 }))
    expect(wrapper.get('.review-columns').text()).not.toContain(t('design.review.allContextSamples'))
  })

  it('hides inactive expression thresholds for custom TSS without changing task parameters or submission', async () => {
    const specification = reviewSpecification()
    if (specification.strategy.kind !== 'regulatory') throw new Error('Expected regulatory strategy')
    specification.strategy.tss_policy = 'user_defined_tss'
    specification.strategy.custom_tss_bed = 'chr1\t100\t101\tTEST_GENE\t0\t+'
    const original = JSON.stringify(specification)
    const { wrapper, t } = mountReview(specification)
    expect(wrapper.get('.review-columns').text()).not.toContain(t('design.review.expressionThreshold'))
    expect(wrapper.get('.review-columns').text()).toContain(t('design.strategy.customTssBed'))
    const submit = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.actions.submitTask'))!
    await submit.trigger('click')
    expect(wrapper.emitted('submit')).toHaveLength(1)
    expect(JSON.stringify(specification)).toBe(original)
  })

  function mountTargets(resolution: GeneResolveResponse | null = null, ready = false) {
    const i18n = translations()
    const wrapper = mount(TargetsStep, {
      props: {
        targetText: 'TEST_GENE', resolution, inputCount: 1, ready,
        busyAction: null, errorCode: null,
      },
      global: { plugins: [i18n] },
    })
    return { wrapper, t: i18n.global.t }
  }

  it('uploads the original file immediately without parsing it into the editor', async () => {
    const { wrapper } = mountTargets()
    const upload = wrapper.getComponent(NUpload)
    expect(upload.props('defaultUpload')).toBe(false)
    const read = vi.fn()
    const selectedFile = { name: 'genes.csv', size: 30, text: read } as unknown as File
    const beforeUpload = upload.props('onBeforeUpload')!
    expect(await beforeUpload({ file: { id: 'test', name: 'genes.csv', status: 'pending', file: selectedFile }, fileList: [] })).toBe(false)
    expect(wrapper.emitted('upload')?.[0]).toEqual([selectedFile])
    expect(wrapper.emitted('updateText')).toBeUndefined()
    expect(read).not.toHaveBeenCalled()
    expect(wrapper.emitted('resolve')).toBeUndefined()
  })

  it('keeps the concise helper inside the uploader and allows clearing the input', async () => {
    const { wrapper, t } = mountTargets()
    expect(wrapper.getComponent(NUploadDragger).text()).toContain(t('design.targets.uploadHelp'))
    const input = wrapper.getComponent(NInput)
    expect(input.props('clearable')).toBe(true)
    expect(input.props('resizable')).toBe(false)
    expect(input.props('autosize')).toBe(false)
    await input.trigger('mouseenter')
    await input.get('.n-base-clear__clear').trigger('click')
    expect(wrapper.emitted('updateText')?.[0]).toEqual([''])
  })

  it('uses the Naive UI dragger and a keyboard-accessible file selection button', async () => {
    const { wrapper, t } = mountTargets()
    expect(wrapper.get('.target-entry-editor').find('textarea').exists()).toBe(true)
    expect(wrapper.get('.target-entry-upload').findComponent(NUploadDragger).exists()).toBe(true)
    const input = wrapper.get('input[type="file"]').element as HTMLInputElement
    const click = vi.spyOn(input, 'click').mockImplementation(() => {})
    const choose = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.targets.uploadChoose'))!
    await choose.trigger('click')
    expect(click).toHaveBeenCalledTimes(1)
    await wrapper.setProps({ busyAction: 'resolving' })
    expect(choose.props('disabled')).toBe(true)
    expect(wrapper.getComponent(NUpload).props('disabled')).toBe(true)
    click.mockRestore()
  })

  it('imports dropped files through the Naive UI drag-and-drop handler', async () => {
    const { wrapper } = mountTargets()
    const file = new File(['gene\nMYH7'], 'genes.csv', { type: 'text/csv' })
    Object.defineProperty(file, 'text', { value: async () => 'gene\nMYH7' })
    await wrapper.get('.n-upload-trigger').trigger('drop', {
      dataTransfer: { items: [{ webkitGetAsEntry: () => ({ isFile: true, isDirectory: false, file: (resolve: (value: File) => void) => resolve(file) }) }] },
    })
    await flushPromises()
    expect(wrapper.emitted('upload')?.[0]).toEqual([file])
    expect(wrapper.emitted('updateText')).toBeUndefined()
    expect(wrapper.emitted('resolve')).toBeUndefined()
  })

  it.each(['unavailable', 'species_mismatch', 'no_gene_names'] as const)('shows the protein lookup issue %s beside its input', issue => {
    const { wrapper, t } = mountTargets({ resolver: 'gencode_local', limitation_codes: ['EXACT_IDENTIFIER_ONLY'], results: [
      { input_value: 'P12883', status: issue === 'unavailable' ? 'error' : 'not_found', candidates: [], protein_lookup_issue: issue },
    ] })
    expect(wrapper.get('.target-resolution-table').text()).toContain('P12883')
    expect(wrapper.get('.resolution-status__trigger').attributes('aria-label')).toContain(t(`design.targets.proteinIssues.${issue}`))
    expect(wrapper.get('.target-resolution-table').text()).not.toContain(t(`design.targets.proteinIssues.${issue}`))
    if (issue === 'unavailable') expect(wrapper.get('.resolution-status').text()).toContain(t('design.targets.lookupFailed'))
  })

  it('shows failed local lookups beside the input and keeps submission gated', () => {
    const { wrapper, t } = mountTargets({ resolver: 'gencode_local', results: [
      { input_value: 'FAILED_GENE', status: 'error', candidates: [], lookup_error_code: 'LOOKUP_TIMEOUT' },
      { input_value: 'BAD_REFERENCE', status: 'error', candidates: [] },
    ] })
    const table = wrapper.get('.target-resolution-table')
    expect(table.text()).toContain(t('design.targets.referenceError'))
    expect(table.findAll('.resolution-status__trigger')[0]!.attributes('aria-label')).toContain('LOOKUP_TIMEOUT')
    expect(table.findAll('.resolution-status__trigger')[1]!.attributes('aria-label')).toContain('GENE_REFERENCE_INVALID')
    const next = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.actions.continueStrategy'))!
    expect(next.props('disabled')).toBe(true)
  })

  it('shows local progress and the protein lookup phase only while resolving', async () => {
    const { wrapper, t } = mountTargets()
    await wrapper.setProps({ busyAction: 'resolving', resolutionProgress: { phase: 'local', completed: 500, total: 1000 } })
    expect(wrapper.get('[role="status"]').text()).toContain(t('design.targets.progress.local', { completed: 500, total: 1000 }))
    await wrapper.setProps({ resolutionProgress: { phase: 'protein', completed: 0, total: 50 } })
    expect(wrapper.get('[role="status"]').text()).toContain(t('design.targets.progress.protein', { completed: 0, total: 50 }))
    await wrapper.setProps({ busyAction: null, resolutionProgress: null })
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
  })

  it('shares step names across the homepage, navigation, headings, and next actions', () => {
    const { t } = translations().global
    for (const step of ['experiment', 'targets', 'strategy', 'review']) {
      expect(t(`design.steps.${step}`)).toBe(t(`home.workflow.${step}.title`))
      expect(t(`design.${step}.title`)).toBe(t(`design.steps.${step}`))
    }
    expect(t('design.actions.continueTargets')).toBe(t('design.steps.targets'))
    expect(t('design.actions.continueStrategy')).toBe(t('design.steps.strategy'))
    expect(t('design.actions.continueReview')).toBe(t('design.steps.review'))
  })

  it('emphasizes identification first, then requires a separate continue action', async () => {
    const { wrapper, t } = mountTargets()
    const identify = wrapper.findAllComponents(NButton).find(b => b.text() === t('design.actions.resolveTargets'))!
    const next = wrapper.findAllComponents(NButton).find(b => b.text() === t('design.actions.continueStrategy'))!
    expect(identify.props('type')).toBe('primary')
    expect(next.props('type')).toBe('default')
    expect(next.props('disabled')).toBe(true)
    await identify.trigger('click')
    expect(wrapper.emitted('resolve')).toHaveLength(1)
    expect(wrapper.emitted('continue')).toBeUndefined()

    await wrapper.setProps({
      ready: true,
      resolution: { resolver: 'gencode_local', results: [{ input_value: 'TEST_GENE', status: 'resolved', candidates: [candidate] }] },
    })
    expect(wrapper.get('.matched-gene-id').text()).toContain(candidate.gene_id)
    expect(identify.props('type')).toBe('default')
    expect(next.props('type')).toBe('primary')
    expect(next.props('disabled')).toBe(false)
    expect(wrapper.emitted('continue')).toBeUndefined()
    await next.trigger('click')
    expect(wrapper.emitted('continue')).toHaveLength(1)

    await wrapper.setProps({ busyAction: 'resolving' })
    expect(next.props('disabled')).toBe(true)
    await wrapper.setProps({ ready: false, resolution: null, busyAction: null })
    const identifyAgain = wrapper.findAllComponents(NButton).find(b => b.text() === t('design.actions.resolveTargets'))!
    expect(identifyAgain.props('type')).toBe('primary')
    expect(next.props('disabled')).toBe(true)
    await wrapper.setProps({ inputCount: 0 })
    expect(identifyAgain.props('disabled')).toBe(true)
  })

  it('shows unique gene and excluded entry counts with explicit partial continuation', async () => {
    const { wrapper, t } = mountTargets({ resolver: 'gencode_local', complete: false, results: [
      { input_value: 'TEST_GENE', status: 'resolved', candidates: [candidate] },
      { input_value: 'P12883', status: 'resolved', candidates: [candidate] },
      { input_value: 'BAD', status: 'not_found', candidates: [] },
      { input_value: 'P04637', status: 'error', candidates: [], lookup_error_code: 'IDENTIFICATION_CANCELLED' },
    ] })
    await wrapper.setProps({ ready: true, targetText: '' })
    expect(wrapper.text()).toContain(t('design.targets.selectionSummary', { count: 1, excluded: 2 }))
    const next = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.targets.continuePartial'))!
    expect(next.props('disabled')).toBe(false)
    expect(wrapper.emitted('continue')).toBeUndefined()
    await next.trigger('click')
    expect(wrapper.emitted('continue')).toHaveLength(1)
    const resume = wrapper.findAllComponents(NButton).find(button => button.text().startsWith(t('design.targets.resume')))!
    await resume.trigger('click')
    expect(wrapper.emitted('resume')).toHaveLength(1)
    await wrapper.setProps({ ready: false, hasUnsubmittedTargets: true, targetText: 'NEW_GENE' })
    expect(wrapper.text()).toContain(t('design.targets.unsubmitted'))
    expect(next.props('disabled')).toBe(true)
  })

  it('explains ambiguous entries without presenting the first candidate as a confirmed match', () => {
    const { wrapper, t } = mountTargets({
      resolver: 'gencode_local',
      results: [{
        input_value: 'TEST_GENE', status: 'ambiguous',
        candidates: [candidate, { ...candidate, gene_id: 'test_gene_2' }],
      }],
    })
    expect(wrapper.text()).toContain(t('design.targets.status.ambiguous'))
    expect(wrapper.get('.resolution-status__trigger').attributes('aria-label')).toContain(t('design.targets.ambiguousHelp'))
    expect(wrapper.find('.candidate-data').exists()).toBe(false)
    expect(wrapper.text()).not.toContain(candidate.gene_id)
    const next = wrapper.findAllComponents(NButton).find(b => b.text() === t('design.actions.continueStrategy'))!
    expect(next.props('disabled')).toBe(true)
  })

  it.each(['invalid', 'not_found'] as const)('provides correction guidance for %s entries', status => {
    const { wrapper, t } = mountTargets({
      resolver: 'gencode_local', results: [{ input_value: 'TEST_GENE', status, candidates: [] }],
    })
    expect(wrapper.get('.resolution-status__trigger').attributes('aria-label')).toContain(t('design.targets.editToResolve'))
    expect(wrapper.text()).not.toContain(t('design.targets.editToResolve'))
    expect(wrapper.find('.candidate-data').exists()).toBe(false)
  })

  it('moves emphasis from checking to continuing without bypassing warning acknowledgement', async () => {
    const i18n = translations()
    const wrapper = mount(StrategyStep, {
      props: {
        model: strategy, mode: 'CRISPRi', species: 'human', preflight: null,
        warningsAcknowledged: false, ready: false, busyAction: null, errorCode: null,
      },
      global: {
        plugins: [i18n],
        stubs: { ExpressionContextSelector: true, RegulatoryAdvancedSettings: true },
      },
    })
    const check = wrapper.get('.preflight-zone').findComponent(NButton)
    const next = wrapper.get('.step-actions').findAllComponents(NButton)[1]!
    expect(check.props('type')).toBe('primary')
    expect(next.props('type')).toBe('default')
    expect(next.props('disabled')).toBe(true)
    const scoped = preflight()
    scoped.findings = [{ code: 'CFD_ASSESSMENT_SCOPE', severity: 'info', title: 'Analysis scope' }]
    scoped.required_warning_codes = []
    await wrapper.setProps({ preflight: scoped, warningsAcknowledged: true, ready: true, busyAction: null })
    expect(wrapper.find('.warning-acknowledgement').exists()).toBe(false)
    expect(wrapper.find('.finding-section').exists()).toBe(false)
    expect(wrapper.find('.method-scope').exists()).toBe(true)
    expect(next.props('disabled')).toBe(false)
    await wrapper.setProps({ preflight: null, warningsAcknowledged: false, ready: false })
    await check.trigger('click')
    expect(wrapper.emitted('runPreflight')).toHaveLength(1)
    expect(wrapper.emitted('continue')).toBeUndefined()

    await wrapper.setProps({ preflight: preflight(1) })
    expect(check.props('type')).toBe('primary')
    expect(next.props('disabled')).toBe(true)

    await wrapper.setProps({ preflight: preflight() })
    expect(check.props('type')).toBe('default')
    expect(next.props('disabled')).toBe(true)
    expect(wrapper.find('.warning-acknowledgement').exists()).toBe(true)
    expect(wrapper.emitted('acknowledge')).toBeUndefined()
    expect(wrapper.emitted('continue')).toBeUndefined()

    await wrapper.setProps({ warningsAcknowledged: true, ready: true })
    expect(next.props('type')).toBe('primary')
    expect(next.props('disabled')).toBe(false)
    await next.trigger('click')
    expect(wrapper.emitted('continue')).toHaveLength(1)
    await wrapper.setProps({ busyAction: 'preflight' })
    expect(check.props('disabled')).toBe(true)
    expect(next.props('disabled')).toBe(true)
    await wrapper.setProps({ preflight: null, warningsAcknowledged: false, ready: false, busyAction: null })
    expect(check.props('type')).toBe('primary')
    expect(next.props('disabled')).toBe(true)
  })

  it('groups repeated findings by reason and hides stale results while checking', async () => {
    const i18n = translations()
    const check = preflight()
    check.findings = [
      ...Array.from({ length: 200 }, () => ({ code: 'GENERIC_TSS_FALLBACK', severity: 'warning' as const, title: 'Fallback' })),
      { code: 'GENERIC_TSS_FALLBACK', severity: 'warning', title: 'Fallback', count: 50 },
      { code: 'NO_ACTIVE_TSS', severity: 'blocker', title: 'No TSS', count: 2 },
    ]
    check.required_warning_codes = ['GENERIC_TSS_FALLBACK']
    check.blocker_count = 2
    const wrapper = mount(StrategyStep, {
      props: { model: strategy, mode: 'CRISPRi', species: 'human', preflight: check,
        warningsAcknowledged: false, ready: false, busyAction: null, errorCode: null, targetCount: 300 },
      global: { plugins: [i18n], stubs: { ExpressionContextSelector: true, RegulatoryAdvancedSettings: true } },
    })
    expect(wrapper.findAll('.finding-list > article')).toHaveLength(2)
    expect(wrapper.findAll('.finding-list > article')[0]!.classes()).toContain('finding--blocker')
    expect(wrapper.get('.finding-list').text()).toContain('250')
    expect(wrapper.findAll('.preflight-metrics strong')[2]!.text()).toBe('1')
    expect(wrapper.find('.warning-acknowledgement').exists()).toBe(true)
    await wrapper.setProps({ busyAction: 'preflight' })
    expect(wrapper.find('.preflight-results').exists()).toBe(false)
    expect(wrapper.get('.preflight-loading').text()).toContain('300')
  })
})
