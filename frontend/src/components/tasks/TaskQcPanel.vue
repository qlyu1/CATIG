<script setup lang="ts">
import { NButton, NTag } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import type { QcDocument, ResultOverview } from '@/services/tasks'
import { resultLimitationKeys } from '@/constants/resultLimitations'
import { algorithmLabel, referenceLabel } from '@/utils/versionLabels'

const props = defineProps<{
  qc: QcDocument
  result: ResultOverview
}>()
const emit = defineEmits<{ showGenes: [status: 'all' | 'partial' | 'failed'] }>()

const { t, te } = useI18n()

function statusType(status: QcDocument['checks'][number]['status']) {
  if (status === 'not_run') return 'default'
  if (status === 'pass') return 'success'
  if (status === 'warning') return 'warning'
  return 'error'
}

function checkTitle(code: string, fallback: string): string {
  const key = `task.results.qc.codes.${code}.title`
  return te(key) ? t(key) : fallback
}

function explanation(check: QcDocument['checks'][number]): string {
  const key = `task.results.qc.codes.${check.code}.${check.status}`
  return te(key) ? t(key) : ''
}

function evidence(code: string): string[] {
  const { summary, off_target: offTarget } = props.result
  let entries: [string, string | number | undefined][] = []
  if (code === 'SPECIFICATION_VALID') entries = [
    ['checked', props.result.checked_target_count], ['targets', summary.target_count], ['skipped', props.result.skipped_target_count],
  ]
  if (code === 'GUIDE_FILTERS_APPLIED') entries = [['candidates', summary.candidate_count]]
  if (['CRISPRITZ_CFD_COMPLETE', 'CRISPRITZ_CFD_MIT_COMPLETE', 'CRISPRITZ_CFD_NOT_RUN'].includes(code)) entries = [
    ['assessed', offTarget.searched_guide_count], ['mismatches', offTarget.maximum_mismatches],
  ]
  if (code === 'FINAL_SELECTION_COMPLETE') entries = [
    ['designed', summary.designed_target_count], ['partial', summary.partial_target_count],
    ['failed', summary.failed_target_count], ['selected', summary.selected_guide_count],
  ]
  if (code === 'VERSIONS_PINNED') entries = [
    ['algorithm', algorithmLabel(props.result.algorithm_profile_id)], ['version', props.result.algorithm_profile_version],
    ['reference', referenceLabel(props.result.reference_release_id)],
  ]
  return entries.filter(([, value]) => value != null).map(([key, value]) => t(`task.results.qc.evidence.${key}`, { value: value! }))
}

function needsTssReview(check: QcDocument['checks'][number]): boolean {
  return check.status === 'warning' && ['REGULATORY_CONTEXT_UNAVAILABLE', 'REGULATORY_WINDOW_OVERLAP'].includes(check.code)
}

function limitationText(value: string): string {
  const key = resultLimitationKeys[value]
  return key ? t(key) : value
}
</script>

<template>
  <div class="qc-panel">
    <header>
      <div>
        <span>{{ $t('task.results.qc.overall') }}</span>
        <h3>{{ $t(`task.results.qcStatus.${props.qc.overall_status}`) }}</h3>
      </div>
      <p>{{ $t('task.results.qc.description') }}</p>
    </header>

    <ol class="qc-list">
      <li
        v-for="check in props.qc.checks"
        :key="check.code"
        class="qc-item"
      >
        <header class="qc-item-heading">
          <h4>{{ checkTitle(check.code, check.title) }}</h4>
          <NTag
            :type="statusType(check.status)"
            :bordered="false"
            size="small"
          >
            {{ $t(`task.results.qc.checkStatus.${check.status}`) }}
          </NTag>
        </header>
        <div class="qc-item-body">
          <p v-if="explanation(check)">
            {{ explanation(check) }}
          </p>
          <div
            v-if="evidence(check.code).length"
            class="qc-evidence"
          >
            <span
              v-for="item in evidence(check.code)"
              :key="item"
            >{{ item }}</span>
          </div>
          <div
            v-if="check.code === 'FINAL_SELECTION_COMPLETE' && (result.summary.partial_target_count > 0 || result.summary.failed_target_count > 0)"
            class="qc-actions"
          >
            <NButton
              v-if="result.summary.partial_target_count > 0"
              size="small"
              @click="emit('showGenes', 'partial')"
            >
              {{ t('task.results.qc.actions.partial') }}
            </NButton>
            <NButton
              v-if="result.summary.failed_target_count > 0"
              size="small"
              @click="emit('showGenes', 'failed')"
            >
              {{ t('task.results.qc.actions.failed') }}
            </NButton>
          </div>
          <template v-if="needsTssReview(check)">
            <p>{{ t('task.results.qc.actions.tssHelp') }}</p>
            <div class="qc-actions">
              <NButton
                size="small"
                @click="emit('showGenes', 'all')"
              >
                {{ t('task.results.qc.actions.genes') }}
              </NButton>
            </div>
          </template>
        </div>
        <footer class="qc-item-meta">
          <span>{{ $t(`task.results.qc.category.${check.category}`) }}</span>
          <code>{{ check.code }}</code>
        </footer>
      </li>
    </ol>

    <section class="qc-limitations">
      <h4>{{ $t('task.results.limitationsTitle') }}</h4>
      <ul>
        <li
          v-for="limitation in props.qc.limitations"
          :key="limitation"
        >
          {{ limitationText(limitation) }}
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.qc-panel { display: grid; gap: 2rem; }
.qc-panel > header { display: flex; align-items: end; justify-content: space-between; gap: 1.5rem; }
.qc-panel > header div { display: grid; gap: 0.25rem; }
.qc-panel > header span { color: var(--accent); font-size: 0.68rem; font-weight: 650; letter-spacing: 0.08em; text-transform: uppercase; }
.qc-panel h3 { margin: 0; color: var(--text-strong); font-size: 1.3rem; }
.qc-panel > header p { max-width: 34rem; margin: 0; color: var(--text-muted); font-size: 0.78rem; line-height: 1.55; }
.qc-list { display: grid; gap: 0; margin: 0; padding: 0; list-style: none; }
.qc-list li { display: grid; gap: 0.55rem; min-width: 0; padding-block: 1rem; border-block-end: 1px solid var(--border-subtle); }
.qc-list li:first-child { padding-block-start: 0; }
.qc-list li:last-child { border-block-end: 0; }
.qc-item-heading { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; min-width: 0; }
.qc-item-heading h4 { min-width: 0; margin: 0; color: var(--text-strong); font-size: 0.86rem; line-height: 1.5; text-wrap: balance; overflow-wrap: anywhere; }
.qc-item-heading :deep(.n-tag) { flex-shrink: 0; }
.qc-item-body { display: grid; gap: 0.35rem; min-width: 0; }
.qc-item-body:empty { display: none; }
.qc-list p { margin: 0; color: var(--text-muted); font-size: 0.78rem; line-height: 1.55; text-wrap: pretty; }
.qc-evidence { display: flex; flex-wrap: wrap; gap: 0.25rem 1rem; margin-block: 0.25rem; font-variant-numeric: tabular-nums; }
.qc-evidence span { color: var(--text-muted); font-size: 0.74rem; overflow-wrap: anywhere; }
.qc-actions { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-block: 0.35rem; }
.qc-actions :deep(.n-button) { height: auto; min-height: 28px; max-width: 100%; padding-block: 0.35rem; }
.qc-actions :deep(.n-button__content) { white-space: normal; text-align: start; }
.qc-item-meta { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 0.65rem; color: var(--text-soft); font-size: 0.68rem; }
.qc-item-meta code { min-width: 0; font-size: 0.65rem; overflow-wrap: anywhere; }
.qc-limitations { padding: 1.1rem; border-radius: var(--radius-card); background: color-mix(in srgb, #e7a23b 9%, transparent); }
.qc-limitations h4 { margin: 0 0 0.55rem; color: var(--text-strong); font-size: 0.82rem; }
.qc-limitations ul { display: grid; gap: 0.35rem; margin: 0; padding-inline-start: 1.1rem; color: var(--text-muted); font-size: 0.76rem; line-height: 1.5; }

@media (max-width: 640px) {
  .qc-panel > header { align-items: start; flex-direction: column; }
  .qc-item-heading { align-items: flex-start; }
}
</style>
