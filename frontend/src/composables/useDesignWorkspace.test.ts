import { enableAutoUnmount, mount } from '@vue/test-utils'
import { defineComponent, reactive } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { DESIGN_EXAMPLES, EXAMPLE_GENES } from '@/constants/designExamples'
import { designCapabilities } from '@/test/designCapabilities'
import type { PersistedDesignDraft } from '@/types/design'
import { useDesignWorkspace } from './useDesignWorkspace'

const mocks = vi.hoisted(() => ({
  route: { params: { draftId: 'draft-test' }, query: { step: 'experiment', mode: undefined as string | string[] | undefined } },
  replace: vi.fn(), push: vi.fn(), readDraft: vi.fn(), saveDraft: vi.fn(),
  capabilities: vi.fn(), resolve: vi.fn(), preflight: vi.fn(), submit: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRoute: () => mocks.route, useRouter: () => ({ replace: mocks.replace, push: mocks.push }) }))
vi.mock('@/services/browserStorage', () => ({ readDesignDraft: mocks.readDraft, saveDesignDraft: mocks.saveDraft, saveTaskAccess: vi.fn() }))
vi.mock('@/services/capabilities', () => ({ getCapabilities: mocks.capabilities }))
vi.mock('@/services/genes', async importOriginal => ({ ...await importOriginal<typeof import('@/services/genes')>(), resolveGenes: mocks.resolve }))
vi.mock('@/services/preflights', () => ({ runDesignPreflight: mocks.preflight }))
vi.mock('@/services/tasks', () => ({ submitDesignTask: mocks.submit }))
enableAutoUnmount(afterEach)

async function setup() {
  let workspace!: ReturnType<typeof useDesignWorkspace>
  mount(defineComponent({ setup() { workspace = useDesignWorkspace(); return () => null } }))
  await workspace.initialize()
  expect(workspace.initialized.value).toBe(true)
  return workspace
}

describe('Design workspace initialization and examples', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    mocks.route = reactive({ params: { draftId: 'draft-test' }, query: { step: 'experiment', mode: undefined } })
    mocks.capabilities.mockResolvedValue(designCapabilities)
    mocks.readDraft.mockResolvedValue(undefined)
    mocks.replace.mockImplementation(async ({ query }) => { mocks.route.query = query })
    mocks.saveDraft.mockResolvedValue(undefined)
  })

  it.each(['human', 'mouse'] as const)('loads only the %s gene list without resolving or changing configuration', async species => {
    const w = await setup()
    w.updateExperiment({ species, projectName: 'My project', mode: 'CRISPR-KO', guidesPerGene: 3 })
    w.updateTargetText('EXISTING_INPUT')
    const experiment = JSON.stringify(w.draft.experiment)
    const strategy = JSON.stringify(w.draft.strategy)
    const step = w.currentStep.value

    w.loadExampleGenes()

    expect(w.draft.targetText).toBe(EXAMPLE_GENES[species].join('\n'))
    expect(w.normalizedTargetInputs.value).toHaveLength(5)
    expect(JSON.stringify(w.draft.experiment)).toBe(experiment)
    expect(JSON.stringify(w.draft.strategy)).toBe(strategy)
    expect(w.currentStep.value).toBe(step)
    expect(mocks.resolve).not.toHaveBeenCalled()
    expect(mocks.preflight).not.toHaveBeenCalled()
  })

  it('uses the newly selected organism for subsequent example loads', async () => {
    const w = await setup()
    w.loadExampleGenes()
    expect(w.draft.targetText.split('\n')).toEqual([
      'TP53', 'P12883', 'ENSG00000012048', 'HGNC:3236', 'NM_001101',
    ])
    w.updateExperiment({ species: 'mouse' })
    w.loadExampleGenes()
    expect(w.draft.targetText.split('\n')).toEqual([
      'Trp53', 'Q91Z83', 'ENSMUSG00000017146', 'MGI:95294', 'NM_007393',
    ])
    expect(mocks.resolve).not.toHaveBeenCalled()
  })

  it('merges protein and gene inputs that resolve to the same gene before preflight', async () => {
    const profile = { ...designCapabilities.algorithm_profiles[0]!, id: 'contexttss-crispr-test-profile' }
    mocks.capabilities.mockResolvedValue({ ...designCapabilities, algorithm_profiles: [profile] })
    const w = await setup()
    w.updateTargetText('P12883\nMYH7')
    const candidate = { gene_id: 'ENSG00000092054', gene_symbol: 'MYH7', species: 'human', tax_id: 9606, source: 'manual' }
    mocks.resolve.mockResolvedValue({ resolver: 'gencode_local', limitation_codes: [], results: ['P12883', 'MYH7'].map((value, index) => ({
      input_value: value, status: 'resolved', candidates: [{ ...candidate, input_value: value, source_row: index + 1 }],
    })) })
    await w.resolveTargets()
    expect(w.targetsReady.value).toBe(true)
    expect(w.resolvedTargets.value).toHaveLength(1)
    expect(w.draft.resolution?.results).toHaveLength(2)
    w.updateExperiment({ mode: 'CRISPR-KO' })
    mocks.preflight.mockResolvedValue({ required_warning_codes: [], blocker_count: 0 })
    await w.runPreflight()
    expect(mocks.preflight.mock.calls[0]?.[0].targets).toHaveLength(1)
    expect(mocks.preflight.mock.calls[0]?.[0].experiment.algorithm_profile).toEqual({ id: profile.id, version: profile.version })
  })

  it('continues with eligible genes, keeps skipped input visible, and requires acknowledgement', async () => {
    const w = await setup()
    w.updateExperiment({ projectName: 'Checked subset', mode: 'CRISPR-KO' })
    w.updateTargetText('MYH7\nNO_CDS')
    mocks.resolve.mockResolvedValue({ results: ['MYH7', 'NO_CDS'].map((symbol, index) => ({
      input_value: symbol, status: 'resolved', candidates: [{ input_value: symbol,
        gene_id: `ENSG${index}`, gene_symbol: symbol, species: 'human', tax_id: 9606, source: 'manual' }],
    })) })
    await w.resolveTargets()
    const skipped = { gene_id: 'ENSG1', gene_symbol: 'NO_CDS', issue_code: 'NO_CODING_CDS' }
    mocks.preflight.mockResolvedValue({ blocker_count: 0, required_warning_codes: ['TARGETS_SKIPPED'],
      skipped_targets: [skipped], preflight: { id: 'check', input_checksum: 'filtered', reference_release_id: 'test' } })
    await w.runPreflight()
    expect(w.preflightReady.value).toBe(false)
    w.acknowledgeWarnings(true)
    expect(w.preflightReady.value).toBe(true)
    expect(w.resolvedTargets.value).toHaveLength(2)
    expect(w.specification.value?.targets.map(target => target.gene_symbol)).toEqual(['MYH7'])
    expect(w.specification.value?.skipped_targets).toEqual([skipped])
    await w.goToStep('review')
    expect(mocks.route.query.step).toBe('review')
    w.updateStrategy({ avoidLastExon: !w.draft.strategy.avoidLastExon })
    expect(w.preflightReady.value).toBe(false)
    expect(w.specification.value).toBeNull()
  })

  it('does not proceed when all genes are skipped even if a response reports zero blockers', async () => {
    const w = await setup()
    w.updateExperiment({ mode: 'CRISPR-KO' })
    w.updateTargetText('NO_CDS')
    mocks.resolve.mockResolvedValue({ results: [{ input_value: 'NO_CDS', status: 'resolved',
      candidates: [{ input_value: 'NO_CDS', gene_id: 'ENSG1', gene_symbol: 'NO_CDS', species: 'human', tax_id: 9606, source: 'manual' }] }] })
    await w.resolveTargets()
    mocks.preflight.mockResolvedValue({ blocker_count: 0, required_warning_codes: [],
      skipped_targets: [{ gene_id: 'ENSG1', gene_symbol: 'NO_CDS', issue_code: 'NO_CODING_CDS' }] })
    await w.runPreflight()
    expect(w.preflightReady.value).toBe(false)
    expect(w.specification.value).toBeNull()
  })

  it('cancels identification when the input changes and ignores late responses', async () => {
    const w = await setup()
    w.updateTargetText('P12883')
    let finish!: (value: unknown) => void
    mocks.resolve.mockImplementation(() => new Promise(resolve => { finish = resolve }))
    const pending = w.resolveTargets()
    const signal = mocks.resolve.mock.calls[0]?.[1] as AbortSignal
    const reportProgress = mocks.resolve.mock.calls[0]?.[2]
    reportProgress({ phase: 'local', completed: 0, total: 1 })
    expect(w.resolutionProgress.value).toEqual({ phase: 'local', completed: 0, total: 1 })
    w.updateTargetText('TP53')
    expect(signal.aborted).toBe(true)
    reportProgress({ phase: 'local', completed: 0, total: 1 })
    expect(w.resolutionProgress.value).toBeNull()
    finish({ results: [] })
    await pending
    expect(w.draft.resolution).toBeNull()
    expect(w.errorCode.value).toBeNull()
    expect(w.busyAction.value).toBeNull()
    expect(w.resolutionProgress.value).toBeNull()
  })

  it('shows streamed upload rows immediately and keeps successful results when cancelled', async () => {
    const w = await setup()
    const file = new File(['gene\nMYH7\nP12883'], 'genes.csv')
    let finish!: (value: unknown) => void
    mocks.resolve.mockImplementation(() => new Promise(resolve => { finish = resolve }))
    const pending = w.uploadTargets(file)
    const update = mocks.resolve.mock.calls[0]![3]
    expect(mocks.resolve.mock.calls[0]![4]).toBe(file)
    update({ resolver: 'gencode_local', complete: false, results: [
      { input_value: 'MYH7', status: 'resolved', candidates: [{ gene_id: 'ENSG00000092054', gene_symbol: 'MYH7' }], source: 'upload', source_row: 2 },
      { input_value: 'P12883', status: 'pending', candidates: [], source: 'upload', source_row: 3 },
    ] })
    expect(w.resolution.value?.results).toHaveLength(2)
    expect(w.draft.resolution).toBeNull()
    expect(w.draft.targetText).toBe('')
    expect(w.targetsReady.value).toBe(false)
    w.cancelResolution()
    expect(w.draft.resolution?.results.map(row => row.status)).toEqual(['resolved', 'error'])
    expect(w.draft.resolution?.complete).toBe(false)
    finish({ results: [] })
    await pending
    expect(w.draft.resolution?.results).toHaveLength(2)
    expect(w.targetsReady.value).toBe(true)
  })

  it('retries only failed entries, preserves successes, and retains unsubmitted manual inputs', async () => {
    const w = await setup()
    mocks.resolve.mockResolvedValueOnce({ resolver: 'gencode_local', complete: true, results: [
      { input_value: 'MYH7', status: 'resolved', candidates: [{ gene_id: 'ENSG00000092054', gene_symbol: 'MYH7' }], source: 'upload', source_row: 2 },
      { input_value: 'P12883', status: 'error', lookup_error_code: 'GENE_REFERENCE_INVALID', candidates: [], source: 'upload', source_row: 3 },
    ] })
    await w.uploadTargets(new File(['x'], 'genes.txt'))
    w.updateTargetText('NEW_GENE')
    mocks.resolve.mockResolvedValueOnce({ resolver: 'gencode_local', complete: true, results: [
      { input_value: 'P12883', status: 'resolved', candidates: [{ gene_id: 'ENSG00000092054', gene_symbol: 'MYH7' }], source: 'upload', source_row: 3 },
    ] })
    await w.retryTargets()
    expect(mocks.resolve.mock.calls[1]![0].items).toEqual([{ value: 'P12883', source: 'upload', source_row: 3 }])
    expect(w.draft.resolution?.results.map(row => row.input_value)).toEqual(['MYH7', 'P12883'])
    expect(w.draft.targetText).toBe('NEW_GENE')
    expect(w.targetsReady.value).toBe(false)
    w.updateTargetText('')
    expect(w.targetsReady.value).toBe(true)
    expect(w.resolvedTargets.value).toHaveLength(1)
  })

  it('skips invalid entries without deleting them and invalidates matches on species change', async () => {
    const w = await setup()
    mocks.resolve.mockResolvedValueOnce({ resolver: 'gencode_local', complete: true, results: [
      { input_value: 'MYH7', status: 'resolved', candidates: [{ gene_id: 'ENSG00000092054', gene_symbol: 'MYH7' }] },
      { input_value: 'BAD', status: 'invalid', candidates: [] },
    ] })
    await w.uploadTargets(new File(['x'], 'genes.txt'))
    expect(w.targetsReady.value).toBe(true)
    expect(w.draft.resolution?.results).toHaveLength(2)
    w.updateExperiment({ mode: 'CRISPR-KO' })
    mocks.preflight.mockResolvedValue({ required_warning_codes: [], blocker_count: 1 })
    await w.runPreflight()
    expect(mocks.preflight.mock.calls[0]?.[0].targets.map((target: { gene_symbol: string }) => target.gene_symbol)).toEqual(['MYH7'])
    expect(w.preflightReady.value).toBe(false)
    w.updateExperiment({ species: 'mouse' })
    expect(w.targetsReady.value).toBe(false)
    expect(w.draft.resolution?.results[0]).toMatchObject({ input_value: 'MYH7', status: 'error', candidates: [] })
    w.clearTargets()
    expect(w.draft.resolution).toBeNull()
    expect(w.normalizedTargetInputs.value).toEqual([])
  })

  it('resumes unfinished rows and retries errors without retrying unidentified inputs', async () => {
    const w = await setup()
    const gene = { gene_id: 'ENSG00000092054', gene_symbol: 'MYH7' }
    const results = [
      { input_value: 'MYH7', status: 'resolved', candidates: [gene] },
      { input_value: 'P12883', status: 'error', candidates: [], lookup_error_code: 'IDENTIFICATION_INCOMPLETE' },
      { input_value: 'P04637', status: 'error', candidates: [], lookup_error_code: 'GENE_REFERENCE_INVALID' },
      { input_value: 'H2afy2', status: 'not_found', candidates: [], mapping_issue: 'not_in_reference' },
      { input_value: 'BAD', status: 'invalid', candidates: [] },
      { input_value: 'REFERENCE', status: 'error', candidates: [], lookup_error_code: 'GENE_REFERENCE_INVALID' },
    ]
    mocks.resolve.mockResolvedValueOnce({ resolver: 'gencode_local', complete: false, results })
    await w.uploadTargets(new File(['x'], 'genes.txt'))
    expect(w.targetsReady.value).toBe(true)
    w.updateTargetText('NEW_GENE')
    mocks.resolve.mockResolvedValueOnce({ resolver: 'gencode_local', complete: true, results: [
      { input_value: 'P12883', status: 'resolved', candidates: [gene] },
    ] })
    await w.resumeTargets()
    expect(mocks.resolve.mock.calls[1]![0].items.map((item: { value: string }) => item.value)).toEqual(['P12883'])
    expect(w.draft.targetText).toBe('NEW_GENE')
    expect(w.targetsReady.value).toBe(false)
    mocks.resolve.mockResolvedValueOnce({ resolver: 'gencode_local', complete: true, results: [results[2]] })
    await w.retryTargets()
    expect(mocks.resolve.mock.calls[2]![0].items.map((item: { value: string }) => item.value)).toEqual(['P04637', 'REFERENCE'])
    expect(w.draft.resolution?.results).toHaveLength(6)
    w.updateTargetText('')
    expect(w.targetsReady.value).toBe(true)
    expect(w.resolvedTargets.value).toHaveLength(1)
  })

  it('blocks advancement during streaming even if some genes are already identified', async () => {
    const w = await setup()
    mocks.route.query.step = 'targets'
    let finish!: (value: unknown) => void
    mocks.resolve.mockImplementation(() => new Promise(resolve => { finish = resolve }))
    const pending = w.uploadTargets(new File(['MYH7'], 'genes.txt'))
    mocks.resolve.mock.calls[0]![3]({ resolver: 'gencode_local', complete: false, results: [
      { input_value: 'MYH7', status: 'resolved', candidates: [{ gene_id: 'ENSG00000092054', gene_symbol: 'MYH7' }] },
    ] })
    await w.goToStep('strategy')
    expect(w.currentStep.value).toBe('targets')
    expect(w.busyAction.value).toBe('resolving')
    w.cancelResolution()
    expect(w.targetsReady.value).toBe(true)
    finish({ results: [] })
    await pending
  })

  it('requires at least one uniquely matched gene', async () => {
    const w = await setup()
    mocks.resolve.mockResolvedValueOnce({ resolver: 'gencode_local', complete: true, results: [
      { input_value: 'BAD', status: 'invalid', candidates: [] },
      { input_value: 'AMBIGUOUS', status: 'ambiguous', candidates: [{ gene_id: 'a' }, { gene_id: 'b' }] },
    ] })
    await w.uploadTargets(new File(['x'], 'genes.txt'))
    expect(w.targetsReady.value).toBe(false)
    await w.runPreflight()
    expect(mocks.preflight).not.toHaveBeenCalled()
  })

  it.each(['CRISPRi', 'CRISPRa', 'CRISPR-KO'])('preselects %s for a fresh draft without starting analysis', async mode => {
    mocks.route.params.draftId = ''
    mocks.route.query.mode = mode
    const w = await setup()
    expect(w.draft.experiment.mode).toBe(mode)
    expect(w.currentStep.value).toBe('experiment')
    expect(w.saveStatus.value).toBe('saved')
    expect(mocks.route.query.mode).toBeUndefined()
    expect(mocks.submit).not.toHaveBeenCalled()
    expect(mocks.resolve).not.toHaveBeenCalled()
    expect(mocks.preflight).not.toHaveBeenCalled()
  })

  it.each(['unknown', ['CRISPRa', 'CRISPR-KO'], undefined])('ignores an invalid launch mode: %s', async mode => {
    mocks.route.params.draftId = 'new'
    mocks.route.query.mode = mode
    const w = await setup()
    expect(w.draft.experiment.mode).toBe('CRISPRi')
  })

  it('preserves a restored draft instead of applying a mode from its URL', async () => {
    const previous = await setup()
    const stored: PersistedDesignDraft = JSON.parse(JSON.stringify(previous.draft))
    stored.experiment.mode = 'CRISPRa'
    mocks.readDraft.mockResolvedValue(stored)
    mocks.route.query.mode = 'CRISPR-KO'
    const w = await setup()
    expect(w.draft.experiment.mode).toBe('CRISPRa')
  })

  it('normalizes a launch mode against the server capabilities', async () => {
    mocks.route.params.draftId = ''
    mocks.route.query.mode = 'CRISPR-KO'
    mocks.capabilities.mockResolvedValue({
      ...designCapabilities,
      organisms: designCapabilities.organisms.map(organism => ({ ...organism, modes: ['CRISPRi'] })),
    })
    const w = await setup()
    expect(w.draft.experiment.mode).toBe('CRISPRi')
  })

  it.each(DESIGN_EXAMPLES)('loads $id, clears stale state, and does not submit', async example => {
    mocks.readDraft.mockResolvedValue({
      schemaVersion: 1, id: 'draft-test', experiment: { ...DESIGN_EXAMPLES[0]!.experiment },
      targetText: 'old-gene', resolution: { resolver: 'gencode_local', results: [] },
      strategy: {
        contextId: 'old-context', contextLabel: 'Old context', cellType: 'Old context',
        dataSource: 'FANTOM5', matchedSampleIds: 'old-sample',
        tssPolicy: 'user_defined_tss', customTssBed: 'chr1\t0\t1\tOLD\t0\t+',
        allowTssFallback: false, includeAlternativeTss: true, minimumTpm: 999,
        minimumDetectionFraction: 0.9, transcriptPolicy: 'canonical_preferred', avoidLastExon: false,
      },
      preflight: {
        blocker_count: 0, findings: [], required_warning_codes: ['OLD_WARNING'], targets: [],
        preflight: { id: 'old', input_checksum: 'old', reference_release_id: 'old', expires_at: '' },
      },
      notificationEmail: 'old@example.org', acknowledgedWarnings: ['OLD_WARNING'],
      idempotencyKey: 'old-key', updatedAt: '',
    } satisfies PersistedDesignDraft)
    const w = await setup()
    expect(w.draft.preflight).not.toBeNull()
    const oldKey = w.draft.idempotencyKey
    await w.loadExample(example.id)
    expect(w.draft.experiment).toEqual(example.experiment)
    expect(w.draft.targetText).toBe(example.targetText)
    expect(w.draft.strategy).toMatchObject(example.strategy)
    expect(w.draft.strategy.cellType).toBe(example.strategy.contextLabel ?? '')
    expect(w.draft.strategy.matchedSampleIds).toBe('')
    expect(w.draft.strategy.minimumTpm).toBe(1)
    expect(w.draft.strategy.includeAlternativeTss).toBe(false)
    expect(w.draft.strategy.customTssBed).toBe(example.strategy.customTssBed ?? '')
    expect(w.draft.strategy.allowTssFallback).toBe(example.strategy.allowTssFallback ?? true)
    expect(w.draft.resolution).toBeNull()
    expect(w.draft.preflight).toBeNull()
    expect(w.draft.notificationEmail).toBe('')
    expect(w.draft.acknowledgedWarnings).toEqual([])
    expect(w.draft.idempotencyKey).not.toBe(oldKey)
    expect(w.saveStatus.value).toBe('saved')
    expect(w.currentStep.value).toBe('targets')
    expect(mocks.submit).not.toHaveBeenCalled()
    expect(mocks.resolve).not.toHaveBeenCalled()
    expect(mocks.preflight).not.toHaveBeenCalled()
  })

  it('ignores unknown or unsupported examples without changing the draft', async () => {
    mocks.capabilities.mockResolvedValue({ ...designCapabilities, organisms: designCapabilities.organisms.slice(0, 1) })
    const w = await setup()
    const before = JSON.stringify(w.draft)
    await w.loadExample('unknown')
    await w.loadExample('refseq')
    expect(JSON.stringify(w.draft)).toBe(before)
  })

  it('clears assembly-specific custom coordinates and sample filters on species change', async () => {
    const w = await setup()
    await w.loadExample('custom')
    w.updateStrategy({ matchedSampleIds: 'human-sample' })
    w.updateExperiment({ species: 'mouse' })
    expect(w.draft.experiment.assembly).toBe('mm10')
    expect(w.draft.strategy.contextId).toBe('')
    expect(w.draft.strategy.customTssBed).toBe('')
    expect(w.draft.strategy.matchedSampleIds).toBe('')
    expect(w.draft.strategy.tssPolicy).toBe('dominant_active_tss')
    expect(w.draft.preflight).toBeNull()
    expect(w.draft.resolution).toBeNull()
  })
})
