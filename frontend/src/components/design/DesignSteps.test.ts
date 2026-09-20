import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { NButton, NDataTable, NInput, NInputNumber, NModal, NRadioGroup, NUpload, NUploadDragger } from 'naive-ui'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { designCapabilities } from '@/test/designCapabilities'
import type { DesignPreflightResponse, DesignSpecification, GeneResolveResponse, StrategyDraft } from '@/types/design'
import ReviewStep from './ReviewStep.vue'
import StrategyStep from './StrategyStep.vue'
import TargetsStep from './TargetsStep.vue'
import ExperimentStep from './ExperimentStep.vue'
import SkippedTargetsNotice from '@/components/common/SkippedTargetsNotice.vue'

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

  it('links to privacy next to the optional email without leaving the current form', () => {
    const { wrapper, t } = mountReview(reviewSpecification())
    const note = wrapper.get('.review-notification__privacy')
    expect(note.text()).toContain(t('publicPages.notificationPrivacy'))
    const link = note.get('a')
    expect(link.text()).toBe(t('publicPages.navigation.privacy'))
    expect(link.attributes('href')).toBe('/privacy')
    expect(link.attributes('target')).toBe('_blank')
    expect(link.attributes('rel')).toBe('noopener noreferrer')
  })

  it.each([undefined, []])('describes the default sample scope without a zero-sample or zero-warning message', matchedIds => {
    const specification = reviewSpecification()
    if (specification.strategy.kind !== 'regulatory') throw new Error('Expected regulatory strategy')
    specification.strategy.matched_sample_ids = matchedIds
    const { wrapper, t } = mountReview(specification)
    expect(wrapper.get('.review-ready').text()).toBe(t('design.review.readyTitle'))
    expect(wrapper.get('.step-header').find('p').exists()).toBe(false)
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
    expect(wrapper.get('.review-ready').text()).toBe(t('design.review.readyTitle'))
    expect(wrapper.get('.review-limitations').text()).toContain(t('design.review.limitationsConfirmed', { count: 1 }))
    expect(wrapper.get('.review-limitations').text()).toContain(t('design.strategy.findings.GENERIC_TSS_FALLBACK.title'))
    expect(wrapper.get('.review-limitations').element.closest('details')).toBeNull()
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
    expect(wrapper.get('.review-columns').text()).not.toContain(t('design.review.allowFallback'))
    expect(wrapper.get('.review-columns').text()).toContain(t('design.strategy.customTssBed'))
    const submit = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.actions.submitTask'))!
    await submit.trigger('click')
    expect(wrapper.emitted('submit')).toHaveLength(1)
    expect(JSON.stringify(specification)).toBe(original)
  })

  it('groups task scale and keeps expiry visible while configuration details start collapsed', async () => {
    const specification = reviewSpecification()
    specification.experiment.algorithm_profile = { id: 'test-profile', version: '2.0' }
    const { wrapper, t } = mountReview(specification)
    const summary = wrapper.get('.review-summary')
    expect(summary.findAll('dd').map(item => item.text())).toEqual(['Review task', '1', '6'])
    const details = wrapper.get<HTMLDetailsElement>('.specification-details')
    expect(details.element.open).toBe(false)
    expect(details.find('pre').exists()).toBe(false)
    expect(details.get('summary').text()).toBe(t('design.review.configurationDetails'))
    expect(details.text()).toContain('test-profile · 2.0')
    expect(details.text()).toContain(specification.preflight.reference_release_id)
    expect(details.text()).toContain(t('design.review.specificationVersion'))
    expect(wrapper.get('.review-columns').text()).not.toContain('human:test')
    const expiry = wrapper.get('.review-expiration time')
    expect(expiry.attributes('datetime')).toBe(specification.preflight.expires_at)
    expect(expiry.element.closest('details')).toBeNull()
    details.element.open = true
    await details.trigger('toggle')
    expect(JSON.parse(details.get('pre').text())).toEqual(specification)
  })

  it.each([undefined, '', '   ', 'Test context', '  Test context  '])('omits an empty or duplicate cell label: %s', async cellType => {
    const specification = reviewSpecification()
    if (specification.strategy.kind !== 'regulatory') throw new Error('Expected regulatory strategy')
    specification.strategy.cell_type = cellType
    const { wrapper, t } = mountReview(specification)
    await wrapper.setProps({ contextLabel: '  Test context  ' })
    expect(wrapper.get('.review-columns').text()).not.toContain(t('design.review.cellType'))
    expect(wrapper.get('.review-columns').text().match(/Test context/g)).toHaveLength(1)
  })

  it('preserves a distinct cell label and falls back to the context ID when its name is missing', async () => {
    const specification = reviewSpecification()
    if (specification.strategy.kind !== 'regulatory') throw new Error('Expected regulatory strategy')
    specification.strategy.cell_type = '  Custom cell label  '
    const original = JSON.stringify(specification)
    const { wrapper, t } = mountReview(specification)
    expect(wrapper.get('.review-columns').text()).toContain(t('design.review.cellType'))
    expect(wrapper.get('.review-columns').text()).toContain('Custom cell label')
    await wrapper.setProps({ contextLabel: '   ' })
    expect(wrapper.get('.review-columns').text()).toContain('human:test')
    expect(JSON.stringify(specification)).toBe(original)
  })

  it('labels the optional completion email, emits edits and clearing, and disables it while submitting', async () => {
    const { wrapper, t } = mountReview(reviewSpecification())
    const email = wrapper.get('.review-notification').getComponent(NInput)
    expect(wrapper.get('.review-notification').text()).toContain(t('design.review.notificationEmail'))
    expect(email.get('input').attributes('type')).toBe('email')
    expect(email.get('input').attributes('placeholder')).toBe('name@example.org')
    await email.get('input').setValue('scientist@example.org')
    expect(wrapper.emitted('updateNotificationEmail')?.at(-1)).toEqual(['scientist@example.org'])
    await wrapper.setProps({ notificationEmail: 'scientist@example.org' })
    expect(email.get<HTMLInputElement>('input').element.value).toBe('scientist@example.org')
    await email.trigger('mouseenter')
    await email.get('.n-base-clear__clear').trigger('click')
    expect(wrapper.emitted('updateNotificationEmail')?.at(-1)).toEqual([''])
    await wrapper.setProps({ busyAction: 'submitting', canSubmit: false })
    expect(email.get<HTMLInputElement>('input').element.disabled).toBe(true)
    const buttons = wrapper.findAllComponents(NButton)
    expect(buttons.every(button => button.props('disabled'))).toBe(true)
    expect(buttons.find(button => button.text() === t('design.actions.submitTask'))?.props('loading')).toBe(true)
  })

  it('preserves submission gating, save failures, and errors', async () => {
    const { wrapper, t } = mountReview(reviewSpecification())
    await wrapper.setProps({ canSubmit: false, saveStatus: 'failed', errorCode: 'SAVE_FAILED' })
    const submit = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.actions.submitTask'))!
    expect(submit.props('disabled')).toBe(true)
    await submit.trigger('click')
    expect(wrapper.emitted('submit')).toBeUndefined()
    expect(wrapper.text()).toContain(t('design.review.saveRequired'))
    expect(wrapper.text()).toContain(t('design.errorWithCode', { code: 'SAVE_FAILED' }))
    const back = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.actions.back'))!
    await back.trigger('click')
    expect(wrapper.emitted('back')).toHaveLength(1)
  })

  it('bounds the gene list at twelve entries while preserving the complete specification', async () => {
    const specification = reviewSpecification()
    specification.targets = Array.from({ length: 40 }, (_, index) => ({
      ...candidate, gene_id: `test_gene_${index}`, gene_symbol: `GENE_${index}`,
    }))
    const { wrapper, t } = mountReview(specification)
    expect(wrapper.findAll('.review-target-list > div')).toHaveLength(12)
    expect(wrapper.get('.review-target-list').text()).toContain(t('design.review.moreTargets', { count: 28 }))
    expect(wrapper.get('.review-target-list').text()).not.toContain('GENE_12')
    expect(wrapper.get('.review-summary').findAll('dd').map(item => item.text())).toEqual(['Review task', '40', '240'])
    const details = wrapper.get<HTMLDetailsElement>('.specification-details')
    details.element.open = true
    await details.trigger('toggle')
    expect(JSON.parse(wrapper.get('.specification-details pre').text()).targets).toHaveLength(40)
  })

  it('retains mouse knockout parameters without regulatory context fields', () => {
    const specification = reviewSpecification()
    specification.organism = { species: 'mouse', assembly: 'mm10' }
    specification.experiment.mode = 'CRISPRko'
    specification.strategy = { kind: 'knockout', transcript_policy: 'canonical_preferred', target_region: 'coding_sequence', avoid_last_exon: true }
    const { wrapper, t } = mountReview(specification)
    const parameters = wrapper.get('.review-columns')
    expect(parameters.text()).toContain(`${t('design.review.species.mouse')} · mm10`)
    expect(parameters.text()).toContain(t('design.review.policy.canonical_preferred'))
    expect(parameters.text()).toContain(t('design.review.codingSequence'))
    expect(parameters.text()).toContain(t('design.review.avoided'))
    expect(parameters.text()).not.toContain(t('design.review.expressionContext'))
    expect(wrapper.get('.specification-details').text()).not.toContain(t('design.review.contextId'))
  })

  it.each([true, false])('uses enabled/disabled labels for regulatory options: %s', enabled => {
    const specification = reviewSpecification()
    if (specification.strategy.kind !== 'regulatory') throw new Error('Expected regulatory strategy')
    specification.strategy.allow_tss_fallback = enabled
    specification.strategy.include_alternative_tss = enabled
    const { wrapper, t } = mountReview(specification)
    for (const key of ['allowFallback', 'includeAlternativeTss']) {
      const option = wrapper.findAll('.review-columns .review-definition-list > div')
        .find(item => item.get('dt').text() === t(`design.review.${key}`))!
      expect(option.get('dd').text()).toBe(t(`design.review.${enabled ? 'enabled' : 'disabled'}`))
    }
  })

  it('keeps skipped-target notices visible outside configuration details', () => {
    const specification = reviewSpecification()
    specification.skipped_targets = [{ gene_id: 'skipped_gene', gene_symbol: 'SKIPPED', issue_code: 'NO_ACTIVE_TSS' }]
    const { wrapper, t } = mountReview(specification)
    const skipped = wrapper.getComponent(SkippedTargetsNotice)
    expect(skipped.props('targets')).toEqual(specification.skipped_targets)
    expect(skipped.props('planned')).toBe(true)
    expect(skipped.text()).toContain(t('design.skipped.planned', { count: 1 }))
    expect(skipped.element.closest('details')).toBeNull()
    expect(wrapper.get('.review-summary').findAll('dd').map(item => item.text())).toEqual(['Review task', '1', '6'])
  })

  it('groups skipped genes with the target list without duplicate warnings or single-page controls', () => {
    const specification = reviewSpecification()
    specification.skipped_targets = [{ gene_id: 'skipped_gene', gene_symbol: 'SKIPPED', issue_code: 'NO_ACTIVE_TSS' }]
    specification.acknowledged_warnings = ['TARGETS_SKIPPED', 'GENERIC_TSS_FALLBACK']
    const { wrapper, t } = mountReview(specification)
    const skipped = wrapper.getComponent(SkippedTargetsNotice)
    expect(skipped.element.closest('.review-targets')).not.toBeNull()
    expect(skipped.text()).toContain('SKIPPED')
    expect(skipped.text()).toContain(t('design.strategy.findings.NO_ACTIVE_TSS.title'))
    expect(skipped.getComponent(NDataTable).props('pagination')).toBe(false)
    expect(wrapper.get('.review-limitations').text()).not.toContain(t('design.strategy.findings.TARGETS_SKIPPED.title'))
    expect(wrapper.get('.review-limitations').text()).toContain(t('design.review.limitationsConfirmed', { count: 1 }))
    expect(wrapper.get('.review-limitations').text()).toContain(t('design.strategy.findings.GENERIC_TSS_FALLBACK.title'))
    expect(specification.acknowledged_warnings).toEqual(['TARGETS_SKIPPED', 'GENERIC_TSS_FALLBACK'])
  })

  it.each([0, 1, 10, 11, 1000])('keeps skipped lists bounded with %i genes', count => {
    const specification = reviewSpecification()
    specification.skipped_targets = Array.from({ length: count }, (_, index) => ({
      gene_id: `skipped_${index}`, gene_symbol: `SKIPPED_${index}`, issue_code: 'NO_ACTIVE_TSS',
    }))
    specification.acknowledged_warnings = count ? ['TARGETS_SKIPPED'] : []
    const { wrapper } = mountReview(specification)
    expect(wrapper.find('.review-limitations').exists()).toBe(false)
    expect(wrapper.find('.skipped-targets').exists()).toBe(count > 0)
    if (count) {
      const table = wrapper.getComponent(SkippedTargetsNotice).getComponent(NDataTable)
      expect(table.props('pagination')).toEqual(count > 10 ? { pageSize: 10 } : false)
      expect(table.findAll('tbody tr')).toHaveLength(Math.min(count, 10))
    }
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

  it('combines input guidance in the header without a warning alert and preserves errors', async () => {
    const { wrapper, t } = mountTargets()
    const description = t('design.targets.description')
    expect(wrapper.get('.step-header p').text()).toBe(description)
    expect(wrapper.text().split(description)).toHaveLength(2)
    for (const example of ['Ensembl', 'UniProt', 'RefSeq', 'NCBI Gene', 'HGNC', 'MGI']) {
      expect(description).toContain(example)
    }
    expect(wrapper.find('.n-alert').exists()).toBe(false)
    expect(wrapper.get('.target-entry-editor .target-scope-hint').text()).toBe(t('design.targets.scopeHint'))
    await wrapper.setProps({ errorCode: 'LOOKUP_TIMEOUT' })
    expect(wrapper.get('.error-alert').text()).toContain(t('design.targets.errors.LOOKUP_TIMEOUT'))
  })

  it('shows the mitochondrial exclusion reason in the review skip list', () => {
    const specification = reviewSpecification()
    specification.skipped_targets = [{
      gene_id: 'ENSG_MITO', gene_symbol: 'MT-ATP8', issue_code: 'MITOCHONDRIAL_TARGET_UNSUPPORTED',
    }]
    const { wrapper, t } = mountReview(specification)
    expect(wrapper.getComponent(SkippedTargetsNotice).text())
      .toContain(t('design.strategy.findings.MITOCHONDRIAL_TARGET_UNSUPPORTED.title'))
    expect(wrapper.text()).not.toContain('design.strategy.findings.MITOCHONDRIAL_TARGET_UNSUPPORTED')
  })

  it('loads gene examples below the editor without submitting and disables the action while busy', async () => {
    const { wrapper, t } = mountTargets()
    const button = wrapper.get('.target-input-actions').getComponent(NButton)
    expect(button.text()).toBe(t('design.targets.loadExampleGenes'))
    expect(wrapper.get('.target-input-actions .target-input-count').text()).toBe(t('design.targets.tableTotal', { count: 1 }))
    expect(wrapper.find('.input-meta').exists()).toBe(false)
    expect(wrapper.text()).not.toContain(locale === 'zh-CN' ? '自动去除空行与重复输入' : 'Blank lines and duplicate inputs')
    expect(wrapper.get('.target-entry-editor').findComponent(NInput).exists()).toBe(true)
    await button.trigger('click')
    expect(wrapper.emitted('loadExampleGenes')).toEqual([[]])
    expect(wrapper.emitted('resolve')).toBeUndefined()
    await wrapper.setProps({ busyAction: 'resolving' })
    expect(button.props('disabled')).toBe(true)
    await button.trigger('click')
    expect(wrapper.emitted('loadExampleGenes')).toHaveLength(1)
  })

  it('does not render the configuration examples in the first step', () => {
    const i18n = translations()
    const wrapper = mount(ExperimentStep, {
      props: {
        model: { projectName: 'Project', species: 'human', assembly: 'hg38', mode: 'CRISPRi', guidesPerGene: 6 },
        capabilities: designCapabilities, ready: true,
      },
      global: { plugins: [i18n] },
    })
    expect(wrapper.find('.example-picker').exists()).toBe(false)
    expect(wrapper.text()).not.toContain(i18n.global.t('design.examples.title'))
  })

  it('displays the server default algorithm profile instead of a fixed ID or first entry', async () => {
    const profile = { ...designCapabilities.algorithm_profiles[0]!, id: 'contexttss-crispr-v2', version: '0.9.0', is_default: true }
    const wrapper = mount(ExperimentStep, {
      props: {
        model: { projectName: 'Project', species: 'human', assembly: 'hg38', mode: 'CRISPRi', guidesPerGene: 6 },
        capabilities: { ...designCapabilities, algorithm_profiles: [{ ...profile, id: 'other-profile', is_default: false }, profile] },
        ready: true,
      },
      global: { plugins: [translations()] },
    })
    await wrapper.get('.n-collapse-item__header-main').trigger('click')
    await flushPromises()
    expect(wrapper.get('.profile-readout code').text()).toBe('contexttss-crispr-v2 · 0.9.0')
  })

  it('keeps identification beside the editor and only navigation in the footer', async () => {
    const { wrapper, t } = mountTargets()
    const identify = wrapper.get('.target-input-submit').getComponent(NButton)
    expect(identify.text()).toBe(t('design.actions.resolveTargets'))
    expect(wrapper.get('.target-entry-editor').findComponent(NInput).exists()).toBe(true)
    expect(wrapper.get('.step-actions').findAllComponents(NButton).map(button => button.text()))
      .toEqual([t('design.actions.back'), t('design.actions.continueStrategy')])
    await identify.trigger('click')
    expect(wrapper.emitted('resolve')).toHaveLength(1)
    expect(wrapper.emitted('continue')).toBeUndefined()
    await wrapper.setProps({ targetText: '   ', inputCount: 10 })
    expect(identify.props('disabled')).toBe(true)
    await identify.trigger('click')
    expect(wrapper.emitted('resolve')).toHaveLength(1)
  })

  it('requires confirmation to clear results from their heading and disables clearing while busy', async () => {
    const resolution: GeneResolveResponse = {
      resolver: 'gencode_local', results: [{ input_value: 'TEST_GENE', status: 'resolved', candidates: [candidate] }],
    }
    const { wrapper, t } = mountTargets(resolution, true)
    const clear = wrapper.get('.resolution-heading').getComponent(NButton)
    const toolbar = wrapper.get('.resolution-heading > .resolution-toolbar')
    expect(toolbar.findComponent(NRadioGroup).exists()).toBe(true)
    expect(clear.element.parentElement).toBe(toolbar.element)
    expect(toolbar.element.previousElementSibling?.tagName).toBe('H2')
    expect(toolbar.element.lastElementChild).toBe(clear.element)
    const modal = wrapper.getComponent(NModal)
    expect(clear.text()).toBe(t('design.targets.clear'))
    expect(clear.props('type')).toBe('warning')
    expect(clear.props('text')).toBe(false)
    await clear.trigger('click')
    expect(modal.props('show')).toBe(true)
    expect(modal.props('content')).toBe(t('design.targets.clearConfirm'))
    expect(wrapper.emitted('clear')).toBeUndefined()
    modal.vm.$emit('update:show', false)
    await flushPromises()
    expect(wrapper.emitted('clear')).toBeUndefined()
    await clear.trigger('click')
    modal.vm.$emit('positive-click')
    expect(wrapper.emitted('clear')).toHaveLength(1)
    await wrapper.setProps({ busyAction: 'resolving' })
    expect(clear.props('disabled')).toBe(true)
    await clear.trigger('click')
    expect(wrapper.emitted('clear')).toHaveLength(1)
    await wrapper.setProps({ busyAction: null, resolution: { resolver: 'gencode_local', results: [] } })
    expect(wrapper.get('.resolution-heading').findComponent(NButton).exists()).toBe(false)
  })

  it('keeps cancellation near progress even before the server sends any rows', async () => {
    const { wrapper, t } = mountTargets()
    await wrapper.setProps({ targetText: '', inputCount: 0, busyAction: 'resolving' })
    const controls = wrapper.get('.target-resolution-controls')
    expect(controls.get('[role="status"]').text()).toContain(t('design.targets.uploadReading'))
    const cancel = controls.getComponent(NButton)
    expect(cancel.text()).toBe(t('design.targets.cancel'))
    await cancel.trigger('click')
    expect(wrapper.emitted('cancel')).toHaveLength(1)
    expect(wrapper.get('.resolution-heading').findComponent(NButton).exists()).toBe(false)
    expect(wrapper.get('.step-actions').findAllComponents(NButton)).toHaveLength(2)
    expect(wrapper.get('.target-input-submit').getComponent(NButton).props('disabled')).toBe(true)
  })

  it('clears only the text when using the input clear control', async () => {
    const resolution: GeneResolveResponse = {
      resolver: 'gencode_local', results: [{ input_value: 'TEST_GENE', status: 'resolved', candidates: [candidate] }],
    }
    const { wrapper } = mountTargets(resolution, true)
    const input = wrapper.get('.target-entry-editor').getComponent(NInput)
    await input.trigger('mouseenter')
    await input.get('.n-base-clear__clear').trigger('click')
    expect(wrapper.emitted('updateText')).toEqual([['']])
    expect(wrapper.emitted('clear')).toBeUndefined()
    expect(wrapper.get('.target-resolution-table').text()).toContain('TEST_GENE')
  })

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

  it.each(['not_in_reference', 'unsupported_identifier'] as const)('shows the mapping issue %s beside its input', issue => {
    const { wrapper, t } = mountTargets({ resolver: 'gencode_local', limitation_codes: ['EXACT_IDENTIFIER_ONLY'], results: [
      { input_value: 'P12883', status: 'not_found', candidates: [], mapping_issue: issue, mapped_symbols: ['MYH7'] },
    ] })
    expect(wrapper.get('.target-resolution-table').text()).toContain('P12883')
    expect(wrapper.get('.resolution-status__trigger').attributes('aria-label')).toContain(t(`design.targets.mappingIssues.${issue}`))
    expect(wrapper.get('.target-resolution-table').text()).not.toContain(t(`design.targets.mappingIssues.${issue}`))
    expect(wrapper.get('.target-resolution-table').text()).toContain('MYH7')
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

  it('shows local progress only while resolving', async () => {
    const { wrapper, t } = mountTargets()
    await wrapper.setProps({ busyAction: 'resolving', resolutionProgress: { phase: 'local', completed: 500, total: 1000 } })
    expect(wrapper.get('[role="status"]').text()).toContain(t('design.targets.progress.local', { completed: 500, total: 1000 }))
    await wrapper.setProps({ busyAction: null, resolutionProgress: null })
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
  })

  it('shares step names across the homepage, navigation, headings, and next actions', () => {
    const { t } = translations().global
    for (const step of ['experiment', 'targets', 'strategy', 'review']) {
      expect(t(`design.steps.${step}`)).toBe(t(`home.workflow.${step}.title`))
      expect(t(`design.${step}.title`)).toBe(t(`design.steps.${step}`))
    }
    const prefix = locale === 'zh-CN' ? '下一步：' : 'Next: '
    expect(t('design.actions.continueTargets')).toBe(prefix + t('design.steps.targets'))
    expect(t('design.actions.continueStrategy')).toBe(prefix + t('design.steps.strategy'))
    expect(t('design.actions.continueReview')).toBe(prefix + t('design.steps.review'))
    expect(t('design.actions.submitTask')).toBe(locale === 'zh-CN' ? '提交任务' : 'Submit task')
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

  it('keeps complete identification quiet while retaining unfinished and new-input notices', async () => {
    const resolution: GeneResolveResponse = {
      resolver: 'gencode_local', complete: true,
      results: [{ input_value: 'TEST_GENE', status: 'resolved', candidates: [candidate] }],
    }
    const { wrapper, t } = mountTargets(resolution, true)
    expect(wrapper.find('.input-meta').exists()).toBe(false)
    await wrapper.setProps({ hasUnsubmittedTargets: true })
    expect(wrapper.find('.header-metric').exists()).toBe(false)
    expect(wrapper.get('.input-meta').text()).toBe(t('design.targets.unsubmitted'))
    await wrapper.setProps({ hasUnsubmittedTargets: false, resolution: { ...resolution, complete: false } })
    expect(wrapper.get('.input-meta').text()).toBe(t('design.targets.partialHelp'))
    await wrapper.setProps({ resolution: { ...resolution, results: [
      ...resolution.results, { input_value: 'BAD', status: 'not_found', candidates: [] },
    ] } })
    expect(wrapper.get('.input-meta').text()).toBe(t('design.targets.excludedSummary', { count: 1 }))
  })

  it('shows only excluded entry counts with explicit partial continuation', async () => {
    const { wrapper, t } = mountTargets({ resolver: 'gencode_local', complete: false, results: [
      { input_value: 'TEST_GENE', status: 'resolved', candidates: [candidate] },
      { input_value: 'P12883', status: 'resolved', candidates: [candidate] },
      { input_value: 'BAD', status: 'not_found', candidates: [] },
      { input_value: 'P04637', status: 'error', candidates: [], lookup_error_code: 'IDENTIFICATION_CANCELLED' },
    ] })
    await wrapper.setProps({ ready: true, targetText: '' })
    expect(wrapper.get('.input-meta').text()).toContain(t('design.targets.excludedSummary', { count: 2 }))
    expect(wrapper.get('.input-meta').text()).toContain(t('design.targets.partialHelp'))
    const next = wrapper.findAllComponents(NButton).find(button => button.text() === t('design.targets.continuePartial'))!
    expect(next.props('disabled')).toBe(false)
    expect(wrapper.emitted('continue')).toBeUndefined()
    await next.trigger('click')
    expect(wrapper.emitted('continue')).toHaveLength(1)
    const resume = wrapper.findAllComponents(NButton).find(button => button.text().startsWith(t('design.targets.resume')))!
    expect(resume.element.closest('.target-resolution-controls')).not.toBeNull()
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

  it('shows accessible activity threshold descriptions without changing the parameter values', async () => {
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
    const descriptions = wrapper.findAll('.strategy-field-help')
    expect(descriptions.map(item => item.text())).toEqual([
      i18n.global.t('design.strategy.minimumCageActivityHelp'),
      i18n.global.t('design.strategy.detectionFractionHelp'),
    ])
    const inputs = wrapper.findAllComponents(NInputNumber)
    expect(inputs.map(input => input.props('value'))).toEqual([1, 0.5])
    for (const [index, description] of descriptions.entries()) {
      expect(inputs[index]!.get('input').attributes('aria-describedby')).toBe(description.attributes('id'))
    }
    expect(wrapper.emitted('update')).toBeUndefined()
    await wrapper.setProps({ mode: 'CRISPR-KO' })
    expect(wrapper.find('.strategy-field-help').exists()).toBe(false)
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
    expect(wrapper.text()).not.toContain(i18n.global.t('design.strategy.limitationsHelp'))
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
    expect(wrapper.text()).toContain(i18n.global.t('design.strategy.limitationsHelp'))
    expect(wrapper.emitted('acknowledge')).toBeUndefined()
    expect(wrapper.emitted('continue')).toBeUndefined()

    await wrapper.setProps({ warningsAcknowledged: true, ready: true })
    expect(wrapper.text()).not.toContain(i18n.global.t('design.strategy.limitationsHelp'))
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
