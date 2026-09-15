import { watchDebounced } from '@vueuse/core'
import { computed, markRaw, onScopeDispose, reactive, readonly, ref, shallowRef, toRaw } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import type { components } from '@/api/generated/contract'
import { getApiErrorCode } from '@/api/http'
import { readDesignDraft, saveDesignDraft, saveTaskAccess } from '@/services/browserStorage'
import { getCapabilities, type Capabilities } from '@/services/capabilities'
import { GeneIdentificationError, resolveGenes, type GeneInput, type GeneResolveResponse, type GeneResolveProgress } from '@/services/genes'
import { runDesignPreflight } from '@/services/preflights'
import { submitDesignTask } from '@/services/tasks'
import { DESIGN_EXAMPLES, EXAMPLE_GENES } from '@/constants/designExamples'
import type {
  BusyAction,
  DesignSpecification,
  DesignStep,
  ExperimentDraft,
  PersistedDesignDraft,
  SaveStatus,
  StrategyDraft,
} from '@/types/design'
import { createUuid } from '@/utils/ids'
import { isProteinQueryFailure, isUnfinishedGene } from '@/utils/geneResolution'

const DESIGN_STEPS: readonly DesignStep[] = ['experiment', 'targets', 'strategy', 'review']

function defaultExperiment(): ExperimentDraft {
  return {
    projectName: `Design ${new Date().toISOString().slice(0, 10)}`,
    species: 'human',
    assembly: 'hg38',
    mode: 'CRISPRi',
    guidesPerGene: 6,
  }
}

function defaultStrategy(): StrategyDraft {
  return {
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
}

function newIdempotencyKey(): string {
  return `submission_${createUuid().replaceAll('-', '')}`
}

function createDraft(id = ''): PersistedDesignDraft {
  return {
    schemaVersion: 1,
    id,
    experiment: defaultExperiment(),
    targetText: '',
    resolution: null,
    strategy: defaultStrategy(),
    preflight: null,
    notificationEmail: '',
    acknowledgedWarnings: [],
    idempotencyKey: newIdempotencyKey(),
    updatedAt: new Date().toISOString(),
  }
}

function isPersistedDraft(value: unknown, draftId: string): value is PersistedDesignDraft {
  if (!value || typeof value !== 'object') return false
  const candidate = value as Partial<PersistedDesignDraft>
  return candidate.schemaVersion === 1 && candidate.id === draftId && typeof candidate.targetText === 'string'
}

export function useDesignWorkspace() {
  const route = useRoute()
  const router = useRouter()
  // Capture a launch preference before ensureDraftId replaces the entry URL.
  // Existing draft links always restore their own settings.
  const launchMode = !route.params.draftId || route.params.draftId === 'new'
    ? (['CRISPRi', 'CRISPRa', 'CRISPR-KO'] as const).find(mode => mode === route.query.mode)
    : undefined
  const draft = reactive(createDraft())
  const capabilities = ref<Capabilities | null>(null)
  const initialized = ref(false)
  const loading = ref(true)
  const saveStatus = ref<SaveStatus>('idle')
  const busyAction = ref<BusyAction>(null)
  const resolutionProgress = ref<GeneResolveProgress | null>(null)
  const liveResolution = shallowRef<GeneResolveResponse | null>(null)
  const resolution = computed(() => liveResolution.value ?? draft.resolution)
  const uploadedFile = ref<string | null>(null)
  const errorCode = ref<string | null>(null)
  let persistQueue: Promise<void> = Promise.resolve()
  let persistGeneration = 0
  let resolutionController: AbortController | null = null
  onScopeDispose(() => { cancelResolution(); void persistDraft() })

  const currentStep = computed<DesignStep>(() => {
    const step = typeof route.query.step === 'string' ? route.query.step : ''
    return DESIGN_STEPS.includes(step as DesignStep) ? (step as DesignStep) : 'experiment'
  })

  const organismCapability = computed(() =>
    capabilities.value?.organisms.find((item) => item.species === draft.experiment.species),
  )
  const defaultProfile = computed(() =>
    capabilities.value?.algorithm_profiles.find((profile) => profile.is_default),
  )
  const manualTargetInputs = computed(() => {
    const seen = new Set<string>()
    return draft.targetText
      .split(/\r?\n|,|\t/)
      .map((value) => value.trim())
      .filter((value) => {
        const key = value.toLocaleLowerCase()
        if (!value || seen.has(key)) return false
        seen.add(key)
        return true
      })
  })
  const normalizedTargetInputs = computed(() => [...new Map([
    ...(draft.resolution?.results.map(row => row.input_value) ?? []), ...manualTargetInputs.value,
  ].map(value => [value.toLowerCase(), value])).values()])
  const resolvedTargets = computed(() => {
    const targets = (draft.resolution?.results ?? []).flatMap((result) =>
      result.status === 'resolved' && result.candidates.length === 1 ? result.candidates : [],
    )
    const seen = new Set<string>()
    return targets.filter(target => {
      if (seen.has(target.gene_id)) return false
      seen.add(target.gene_id)
      return true
    })
  })
  const hasUnsubmittedTargets = computed(() => {
    const identifiedInputs = new Set(draft.resolution?.results.map(row => row.input_value.toLowerCase()))
    return manualTargetInputs.value.some(value => !identifiedInputs.has(value.toLowerCase()))
  })
  const targetsReady = computed(() => busyAction.value !== 'resolving'
    && resolvedTargets.value.length > 0 && !hasUnsubmittedTargets.value)
  const warningsAcknowledged = computed(() => {
    const required = draft.preflight?.required_warning_codes ?? []
    return required.every((code) => draft.acknowledgedWarnings.includes(code))
  })
  const executableTargets = computed(() => {
    const skipped = new Set(draft.preflight?.skipped_targets?.map(target => target.gene_id) ?? [])
    return resolvedTargets.value.filter(target => !skipped.has(target.gene_id))
  })
  const preflightReady = computed(
    () => Boolean(draft.preflight && draft.preflight.blocker_count === 0
      && executableTargets.value.length > 0 && warningsAcknowledged.value),
  )
  const experimentReady = computed(
    () =>
      Boolean(capabilities.value && organismCapability.value && defaultProfile.value) &&
      draft.experiment.projectName.trim().length > 0 &&
      organismCapability.value?.modes.includes(draft.experiment.mode) === true,
  )
  const maxUnlockedStep = computed(() => {
    if (!experimentReady.value) return 0
    if (!targetsReady.value) return 1
    if (!preflightReady.value) return 2
    return 3
  })
  const specification = computed<DesignSpecification | null>(() => buildSpecification())
  const canSubmit = computed(
    () => Boolean(specification.value && saveStatus.value === 'saved' && busyAction.value === null),
  )
  const initialExperiment = defaultExperiment()
  const initialStrategy = defaultStrategy()
  const hasDraftContent = computed(
    () =>
      draft.targetText.trim().length > 0 ||
      draft.resolution !== null ||
      draft.preflight !== null ||
      draft.notificationEmail.trim().length > 0 ||
      draft.acknowledgedWarnings.length > 0 ||
      Object.entries(initialExperiment).some(
        ([key, value]) => draft.experiment[key as keyof ExperimentDraft] !== value,
      ) ||
      Object.entries(initialStrategy).some(
        ([key, value]) => draft.strategy[key as keyof StrategyDraft] !== value,
      ),
  )

  watchDebounced(
    draft,
    () => {
      if (initialized.value) void persistDraft()
    },
    { deep: true, debounce: 500, maxWait: 1_000 },
  )

  async function initialize(): Promise<void> {
    if (initialized.value) return
    loading.value = true
    errorCode.value = null
    try {
      const draftId = await ensureDraftId()
      const [storedDraft, loadedCapabilities] = await Promise.all([
        readDesignDraft<unknown>(draftId).catch(() => undefined),
        getCapabilities(),
      ])
      if (isPersistedDraft(storedDraft, draftId)) {
        if (storedDraft.preflight) storedDraft.preflight = markRaw(storedDraft.preflight)
        Object.assign(draft, storedDraft)
      }
      else {
        Object.assign(draft, createDraft(draftId))
        if (launchMode) draft.experiment.mode = launchMode
      }
      if (typeof draft.strategy.contextLabel !== 'string') draft.strategy.contextLabel = ''
      normalizeStrategyDraft()
      if (typeof draft.notificationEmail !== 'string') draft.notificationEmail = ''
      if (!draft.strategy.cellType) draft.strategy.cellType = draft.strategy.contextLabel
      if (!draft.strategy.contextLabel) {
        draft.strategy.contextLabel = DESIGN_EXAMPLES.find(
          example => example.strategy.contextId === draft.strategy.contextId,
        )?.strategy.contextLabel ?? ''
      }
      capabilities.value = loadedCapabilities
      normalizeExperimentToCapabilities()
      initialized.value = true
      await persistDraft()
      await goToStep(currentStep.value)
    } catch (error) {
      errorCode.value = getApiErrorCode(error)
    } finally {
      loading.value = false
    }
  }

  async function ensureDraftId(): Promise<string> {
    const routeId = typeof route.params.draftId === 'string' ? route.params.draftId : ''
    if (routeId && routeId !== 'new') return routeId
    const draftId = createUuid()
    await router.replace({ name: 'design', params: { draftId }, query: { step: 'experiment' } })
    return draftId
  }

  function normalizeExperimentToCapabilities(): void {
    const selected = capabilities.value?.organisms.find(
      (item) => item.species === draft.experiment.species,
    )
    const fallback = selected ?? capabilities.value?.organisms[0]
    if (!fallback) throw new Error('No organism capability is available')
    const fallbackMode = fallback.modes[0]
    if (!fallbackMode) throw new Error('No design mode is available')
    draft.experiment.species = fallback.species
    draft.experiment.assembly = fallback.assemblies[0] as ExperimentDraft['assembly']
    if (!fallback.modes.includes(draft.experiment.mode)) draft.experiment.mode = fallbackMode
  }

  function normalizeStrategyDraft(): void {
    const defaults = defaultStrategy()
    for (const [key, value] of Object.entries(defaults)) {
      const draftKey = key as keyof StrategyDraft
      if (draft.strategy[draftKey] === undefined || draft.strategy[draftKey] === null) {
        ;(draft.strategy as Record<string, unknown>)[draftKey] = value
      }
    }
  }

  async function persistDraft(): Promise<void> {
    if (!draft.id) return
    const generation = ++persistGeneration
    saveStatus.value = 'saving'
    draft.updatedAt = new Date().toISOString()
    const snapshot = structuredClone(toRaw(draft))
    persistQueue = persistQueue
      .catch(() => undefined)
      .then(() => saveDesignDraft(draft.id, snapshot))
    try {
      await persistQueue
      if (generation === persistGeneration) saveStatus.value = 'saved'
    } catch {
      if (generation === persistGeneration) saveStatus.value = 'failed'
    }
  }

  function updateExperiment(patch: Partial<ExperimentDraft>): void {
    const speciesChanged = patch.species !== undefined && patch.species !== draft.experiment.species
    const modeChanged = patch.mode !== undefined && patch.mode !== draft.experiment.mode
    const guidesChanged =
      patch.guidesPerGene !== undefined && patch.guidesPerGene !== draft.experiment.guidesPerGene
    Object.assign(draft.experiment, patch)

    if (speciesChanged) {
      const organism = capabilities.value?.organisms.find(
        (item) => item.species === draft.experiment.species,
      )
      if (organism) {
        const fallbackMode = organism.modes[0]
        draft.experiment.assembly = organism.assemblies[0] as ExperimentDraft['assembly']
        if (!organism.modes.includes(draft.experiment.mode) && fallbackMode) {
          draft.experiment.mode = fallbackMode
        }
      }
      draft.strategy.contextId = ''
      draft.strategy.contextLabel = ''
      draft.strategy.cellType = ''
      draft.strategy.matchedSampleIds = ''
      draft.strategy.customTssBed = ''
      draft.strategy.tssPolicy = 'dominant_active_tss'
      invalidateResolution()
    } else if (modeChanged || guidesChanged) {
      invalidatePreflight()
    }
  }

  function updateTargetText(value: string): void {
    if (value === draft.targetText) return
    draft.targetText = value
    cancelResolution()
    invalidatePreflight()
  }

  function loadExampleGenes(): void {
    if (busyAction.value !== null) return
    updateTargetText(EXAMPLE_GENES[draft.experiment.species].join('\n'))
  }

  function updateStrategy(patch: Partial<StrategyDraft>): void {
    const normalizedPatch = { ...patch }
    if (normalizedPatch.contextLabel !== undefined && normalizedPatch.cellType === undefined) {
      normalizedPatch.cellType = normalizedPatch.contextLabel
    }
    if (
      normalizedPatch.contextId !== undefined &&
      normalizedPatch.contextId !== draft.strategy.contextId &&
      normalizedPatch.matchedSampleIds === undefined
    ) {
      normalizedPatch.matchedSampleIds = ''
    }
    if (
      normalizedPatch.tssPolicy !== undefined &&
      normalizedPatch.tssPolicy !== 'user_defined_tss' &&
      normalizedPatch.customTssBed === undefined
    ) {
      normalizedPatch.customTssBed = ''
    }
    Object.assign(draft.strategy, normalizedPatch)
    invalidatePreflight()
  }

  function updateNotificationEmail(value: string): void {
    draft.notificationEmail = value
  }

  function invalidateResolution(): void {
    cancelResolution()
    if (draft.resolution) draft.resolution = {
      ...draft.resolution, complete: false,
      results: draft.resolution.results.map(row => ({ ...row, status: 'error', candidates: [], protein_lookup_issue: null, lookup_error_code: 'ORGANISM_CHANGED' })),
    }
    invalidatePreflight()
  }

  function invalidatePreflight(): void {
    draft.preflight = null
    draft.acknowledgedWarnings = []
  }

  function cancelResolution(): void {
    resolutionController?.abort()
    resolutionController = null
    if (liveResolution.value) {
      draft.resolution = markRaw({ ...liveResolution.value, complete: false, results: liveResolution.value.results.map(row =>
        row.status === 'pending' || row.status === 'protein'
          ? { ...row, status: 'error' as const, lookup_error_code: 'IDENTIFICATION_CANCELLED' } : row,
      ) })
      liveResolution.value = null
    }
    if (busyAction.value === 'resolving') busyAction.value = null
    resolutionProgress.value = null
  }

  function clearTargets(): void {
    cancelResolution()
    draft.resolution = null
    draft.targetText = ''
    uploadedFile.value = null
    errorCode.value = null
    invalidatePreflight()
  }

  async function resolveTargets(file?: File, mode: 'input' | 'retry' | 'resume' = 'input'): Promise<void> {
    if (!experimentReady.value || busyAction.value !== null) return
    const previous = toRaw(draft.resolution)?.results ?? []
    const previousByInput = new Map(previous.map(row => [row.input_value.toLowerCase(), row]))
    const values: GeneInput[] = mode !== 'input'
      ? previous.filter(mode === 'retry' ? isProteinQueryFailure : isUnfinishedGene).map(row => ({ value: row.input_value, source: row.source ?? 'manual', source_row: row.source_row ?? null }))
      : normalizedTargetInputs.value.filter(value => {
        const row = previousByInput.get(value.toLowerCase())
        return !row || isUnfinishedGene(row)
      }).map((value, index) => {
        const row = previousByInput.get(value.toLowerCase())
        return { value, source: row?.source ?? 'manual', source_row: row?.source_row ?? index + 1 }
      })
    if (!file && values.length === 0) return
    if (file) uploadedFile.value = `${file.name} · ${Math.ceil(file.size / 1024)} KB`
    const controller = new AbortController()
    resolutionController = controller
    busyAction.value = 'resolving'
    errorCode.value = null
    const working = new Map(previous.map(row => [row.input_value.toLowerCase(), { ...row }]))
    let latest: GeneResolveResponse | null = null
    invalidatePreflight()
    const update = (response: GeneResolveResponse) => {
      if (controller.signal.aborted || resolutionController !== controller) return
      for (const row of response.results) working.set(row.input_value.toLowerCase(), row)
      const results = [...working.values()]
      latest = { ...response, results, complete: response.complete !== false && !results.some(isUnfinishedGene) }
      liveResolution.value = markRaw(latest)
    }
    try {
      const response = await resolveGenes({
        organism: {
          species: draft.experiment.species,
          assembly: draft.experiment.assembly,
        },
        items: values,
      }, controller.signal, progress => {
        if (!controller.signal.aborted && resolutionController === controller) resolutionProgress.value = progress
      }, update, file)
      if (!controller.signal.aborted && resolutionController === controller) {
        update(response)
        if (!file && mode === 'input') draft.targetText = ''
      }
    } catch (error) {
      if (!controller.signal.aborted) errorCode.value = error instanceof GeneIdentificationError ? error.code : getApiErrorCode(error)
    } finally {
      if (resolutionController === controller) {
        if (latest) draft.resolution = markRaw(latest)
        liveResolution.value = null
        resolutionController = null
        resolutionProgress.value = null
        busyAction.value = null
      }
    }
  }

  async function runPreflight(): Promise<void> {
    if (busyAction.value !== null) return
    const input = buildDesignInput()
    if (!input) return
    busyAction.value = 'preflight'
    errorCode.value = null
    const signature = JSON.stringify(input)
    try {
      const response = await runDesignPreflight(input)
      if (signature === JSON.stringify(buildDesignInput())) {
        draft.preflight = markRaw(response)
        draft.acknowledgedWarnings = []
      }
    } catch (error) {
      errorCode.value = getApiErrorCode(error)
    } finally {
      busyAction.value = null
    }
  }

  function acknowledgeWarnings(acknowledged: boolean): void {
    draft.acknowledgedWarnings = acknowledged
      ? [...(draft.preflight?.required_warning_codes ?? [])]
      : []
  }

  async function goToStep(step: DesignStep): Promise<void> {
    if (busyAction.value === 'resolving' && DESIGN_STEPS.indexOf(step) > 1) return
    if (step !== 'targets' && busyAction.value === 'resolving') cancelResolution()
    const requestedIndex = DESIGN_STEPS.indexOf(step)
    const allowedStep = DESIGN_STEPS[Math.min(requestedIndex, maxUnlockedStep.value)]
    await router.replace({ query: { ...route.query, step: allowedStep } })
  }

  async function submit(): Promise<void> {
    const immutableSpecification = specification.value
    if (!immutableSpecification || busyAction.value !== null) return
    await persistDraft()
    if (saveStatus.value !== 'saved') return

    busyAction.value = 'submitting'
    errorCode.value = null
    try {
      const accepted = await submitDesignTask(immutableSpecification, draft.idempotencyKey)
      await saveTaskAccess(
        {
          taskId: accepted.task.id,
          accessToken: accepted.task_access_token,
          savedAt: new Date().toISOString(),
        },
        accepted.task,
      )
      await router.push({ name: 'task-workspace', params: { taskId: accepted.task.id } })
    } catch (error) {
      errorCode.value = getApiErrorCode(error)
    } finally {
      busyAction.value = null
    }
  }

  async function loadExample(exampleId: string): Promise<void> {
    if (busyAction.value !== null) return
    const example = DESIGN_EXAMPLES.find(item => item.id === exampleId)
    if (!example || !capabilities.value?.organisms.some(organism =>
      organism.species === example.experiment.species &&
      organism.assemblies.includes(example.experiment.assembly) &&
      organism.modes.includes(example.experiment.mode),
    )) return
    busyAction.value = 'example'
    errorCode.value = null
    Object.assign(draft.experiment, example.experiment)
    draft.targetText = example.targetText
    uploadedFile.value = null
    Object.assign(draft.strategy, {
      ...defaultStrategy(),
      ...example.strategy,
      cellType: example.strategy.contextLabel ?? '',
    })
    draft.resolution = null
    draft.preflight = null
    draft.notificationEmail = ''
    draft.acknowledgedWarnings = []
    draft.idempotencyKey = newIdempotencyKey()
    try {
      await persistDraft()
      await goToStep('targets')
    } finally {
      busyAction.value = null
    }
  }

  function buildDesignInput(): components['schemas']['DesignPreflightRequest'] | null {
    const profile = defaultProfile.value
    if (!targetsReady.value || !profile) return null
    if (draft.experiment.mode !== 'CRISPR-KO' && !draft.strategy.contextId) return null
    return {
      organism: {
        species: draft.experiment.species,
        assembly: draft.experiment.assembly,
      },
      experiment: {
        mode: draft.experiment.mode,
        nuclease: 'SpCas9',
        pam: 'NGG',
        guides_per_gene: draft.experiment.guidesPerGene,
        algorithm_profile: { id: 'vivo-sgrna-v2', version: profile.version },
      },
      targets: resolvedTargets.value,
      strategy:
        draft.experiment.mode === 'CRISPR-KO'
          ? {
              kind: 'knockout',
              transcript_policy: draft.strategy.transcriptPolicy,
              target_region: 'coding_sequence',
              avoid_last_exon: draft.strategy.avoidLastExon,
            }
          : {
              kind: 'regulatory',
              context_id: draft.strategy.contextId,
              cell_type: draft.strategy.cellType || draft.strategy.contextLabel || null,
              data_source: draft.strategy.dataSource,
              matched_sample_ids: splitList(draft.strategy.matchedSampleIds),
              tss_policy: draft.strategy.tssPolicy,
              allow_tss_fallback: draft.strategy.tssPolicy !== 'user_defined_tss' && draft.strategy.allowTssFallback,
              include_alternative_tss: draft.strategy.includeAlternativeTss,
              minimum_tpm: draft.strategy.minimumTpm,
              minimum_detection_fraction: draft.strategy.minimumDetectionFraction,
              minimum_cage_activity: draft.strategy.minimumTpm,
              custom_tss_bed: draft.strategy.customTssBed.trim() || null,
            },
    }
  }

  function splitList(value: string): string[] {
    return [...new Set(value.split(/[\n,\t]+/).map((item) => item.trim()).filter(Boolean))]
  }

  function buildSpecification(): DesignSpecification | null {
    const input = buildDesignInput()
    if (!input || !draft.preflight || !preflightReady.value) return null
    return {
      schema_version: '1.0',
      project: { name: draft.experiment.projectName.trim() },
      notification_email: draft.notificationEmail.trim() || null,
      ...input,
      targets: executableTargets.value,
      skipped_targets: [...(draft.preflight.skipped_targets ?? [])],
      preflight: draft.preflight.preflight,
      acknowledged_warnings: [...draft.acknowledgedWarnings],
    }
  }

  return {
    draft: readonly(draft),
    capabilities: readonly(capabilities),
    initialized: readonly(initialized),
    loading: readonly(loading),
    saveStatus: readonly(saveStatus),
    busyAction: readonly(busyAction),
    resolutionProgress: readonly(resolutionProgress),
    resolution,
    uploadedFile: readonly(uploadedFile),
    errorCode: readonly(errorCode),
    currentStep,
    organismCapability,
    normalizedTargetInputs,
    resolvedTargets,
    experimentReady,
    targetsReady,
    hasUnsubmittedTargets,
    warningsAcknowledged,
    preflightReady,
    maxUnlockedStep,
    specification,
    canSubmit,
    hasDraftContent,
    initialize,
    updateExperiment,
    updateTargetText,
    loadExampleGenes,
    updateStrategy,
    updateNotificationEmail,
    resolveTargets,
    uploadTargets: (file: File) => resolveTargets(file),
    retryTargets: () => resolveTargets(undefined, 'retry'),
    resumeTargets: () => resolveTargets(undefined, 'resume'),
    cancelResolution,
    clearTargets,
    runPreflight,
    acknowledgeWarnings,
    goToStep,
    submit,
    loadExample,
  }
}
