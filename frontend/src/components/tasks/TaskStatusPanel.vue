<script setup lang="ts">
import { algorithmLabel, referenceLabel } from '@/utils/versionLabels'
import { computed, onUnmounted, ref } from 'vue'
import { NButton, NIcon, NPopconfirm, NTag, NTooltip } from 'naive-ui'
import { Link } from '@vicons/tabler'

import type { DesignTaskSnapshot, TaskDiagnostic } from '@/services/tasks'
import { useTaskProgress } from '@/composables/useTaskProgress'
import { copyText } from '@/utils/clipboard'

import TaskFailureDetails from './TaskFailureDetails.vue'
import TaskProgressDetails from './TaskProgressDetails.vue'

const props = defineProps<{
  task: DesignTaskSnapshot
  diagnostic?: TaskDiagnostic | null
  diagnosticLoading?: boolean
  diagnosticErrorCode?: string | null
  locale: string
  refreshing: boolean
  refreshFailed?: boolean
  cancellationRequesting: boolean
  retryRequesting?: boolean
  accessLinkCopyState: 'idle' | 'copying' | 'copied' | 'manual'
}>()

const emit = defineEmits<{
  refresh: []
  requestCancellation: []
  requestRetry: []
  copyAccessLink: []
}>()

const { metrics, activeMetricKey, skippedGenes } = useTaskProgress(() => props.task)
const numberFormatter = computed(() => new Intl.NumberFormat(props.locale))
const updatedAtLabel = computed(() => new Intl.DateTimeFormat(props.locale, {
  dateStyle: 'short', timeStyle: 'medium',
}).format(new Date(props.task.updated_at)))
const taskIdCopied = ref(false)
let taskIdCopyTimer: ReturnType<typeof setTimeout> | undefined
const canCancel = computed(() => ['queued', 'running'].includes(props.task.status))
const canRetry = computed(() => ['failed', 'interrupted'].includes(props.task.status))
const showProgress = computed(
  () =>
    ['queued', 'running', 'cancelling'].includes(props.task.status) ||
    (['failed', 'interrupted'].includes(props.task.status) && props.task.stage !== null),
)
const statusType = computed<'default' | 'info' | 'success' | 'warning' | 'error'>(() => {
  if (props.task.status === 'completed') return 'success'
  if (props.task.status === 'failed') return 'error'
  if (props.task.status === 'cancelling' || props.task.status === 'interrupted') return 'warning'
  if (props.task.status === 'running') return 'info'
  return 'default'
})
onUnmounted(() => {
  if (taskIdCopyTimer) clearTimeout(taskIdCopyTimer)
})

async function copyTaskId(): Promise<void> {
  if (!(await copyText(props.task.id))) return
  taskIdCopied.value = true
  if (taskIdCopyTimer) clearTimeout(taskIdCopyTimer)
  taskIdCopyTimer = setTimeout(() => {
    taskIdCopied.value = false
  }, 2_500)
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat(props.locale, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}
</script>

<template>
  <section
    class="task-panel"
    :class="{ 'task-panel--completed': props.task.status === 'completed' }"
  >
    <header class="task-heading">
      <div>
        <span>{{ $t('task.eyebrow') }}</span>
        <h1>{{ props.task.project_name }}</h1>
        <div class="task-id">
          <code>{{ props.task.id }}</code>
          <NButton
            text
            type="primary"
            size="tiny"
            @click="copyTaskId"
          >
            {{ taskIdCopied ? $t('task.copiedTaskId') : $t('task.copyTaskId') }}
          </NButton>
        </div>
      </div>
      <div class="heading-actions">
        <NTag
          :type="statusType"
          :bordered="false"
          size="small"
        >
          {{ $t(`task.status.${props.task.status}`) }}
        </NTag>
        <NTooltip style="max-width: min(320px, calc(100vw - 32px));">
          <template #trigger>
            <NButton
              secondary
              :loading="props.accessLinkCopyState === 'copying'"
              data-testid="copy-task-access-link"
              @click="emit('copyAccessLink')"
            >
              <template #icon>
                <NIcon :component="Link" />
              </template>
              {{ props.accessLinkCopyState === 'copied' ? $t('task.accessLink.copied') : $t('task.accessLink.copy') }}
            </NButton>
          </template>
          {{ $t('task.accessLink.permissionHint') }}
        </NTooltip>
      </div>
    </header>

    <div
      v-if="!['running', 'completed'].includes(props.task.status)"
      :class="['status-summary', `status-summary--${props.task.status}`]"
    >
      <span
        class="status-summary__marker"
        aria-hidden="true"
      />
      <div>
        <h2>{{ $t(`task.statusHeadline.${props.task.status}`) }}</h2>
        <p>{{ $t(`task.statusDescription.${props.task.status}`) }}</p>
      </div>
    </div>

    <TaskFailureDetails
      v-if="['failed', 'interrupted'].includes(props.task.status)"
      :diagnostic="props.diagnostic ?? null"
      :loading="props.diagnosticLoading ?? false"
      :error-code="props.diagnosticErrorCode ?? null"
    />

    <div
      v-if="showProgress"
      class="progress-section"
      :class="{ 'progress-section--overview-only': !props.task.progress_details }"
    >
      <section
        class="overall-summary"
        :aria-label="$t('task.work.overview')"
      >
        <h2>{{ $t('task.work.overview') }}</h2>
        <div class="overall-status">
          <div
            class="overall-stage"
            :class="{ 'overall-stage--active': props.task.status === 'running' }"
          >
            <span>{{ $t('task.currentStage') }}</span>
            <strong>{{ props.task.stage ? $t(`task.stage.${props.task.stage}`) : $t('task.waiting') }}</strong>
          </div>
        </div>
        <dl
          v-if="metrics.length"
          class="overall-counts"
        >
          <div
            v-for="metric in metrics"
            :key="metric.key"
            :data-metric="metric.key"
            :class="{ 'overall-counts__active': metric.key === activeMetricKey }"
            :aria-current="metric.key === activeMetricKey ? 'step' : undefined"
          >
            <dt>
              <NTooltip
                trigger="hover"
                style="max-width: min(320px, calc(100vw - 32px));"
              >
                <template #trigger>
                  <span tabindex="0">{{ $t(`task.work.${metric.key}`) }}</span>
                </template>
                {{ $t(`task.work.${metric.hint}`) }}
              </NTooltip>
            </dt>
            <dd v-if="metric.unavailable">
              {{ $t('task.work.notApplicable') }}
            </dd>
            <dd v-else-if="metric.value !== null">
              <small>{{ $t(`task.work.metricCount.${metric.key}`) }}</small>
              <div class="metric-value">
                <strong>{{ numberFormatter.format(metric.value) }}</strong>
                <span>/ {{ numberFormatter.format(metric.total) }} {{ $t('task.work.geneUnit') }}</span>
              </div>
            </dd>
            <dd v-else>
              {{ $t(`task.work.${metric.pendingKey}`) }}
            </dd>
          </div>
        </dl>
        <p v-if="skippedGenes">
          {{ $t('task.work.skipped', { count: numberFormatter.format(skippedGenes) }) }}
        </p>
      </section>
      <TaskProgressDetails
        v-if="props.task.progress_details"
        class="progress-focus"
        :task="props.task"
        :locale="props.locale"
        :refresh-failed="props.refreshFailed"
      />
      <p
        v-if="props.task.status === 'cancelling'"
        class="cancellation-note"
        role="status"
      >
        {{ $t('task.cancel.pending') }}
      </p>
      <p class="task-update">
        {{ $t('task.work.statusUpdated') }}
        <time :datetime="props.task.updated_at">{{ updatedAtLabel }}</time>
      </p>
    </div>

    <p
      v-if="!showProgress"
      class="task-update"
    >
      {{ $t('task.work.statusUpdated') }}
      <time :datetime="props.task.updated_at">{{ updatedAtLabel }}</time>
    </p>

    <section
      v-if="props.task.status !== 'completed'"
      class="task-snapshot"
    >
      <header>
        <h2>{{ $t('task.snapshotTitle') }}</h2>
        <span>{{ $t('task.snapshotHelp') }}</span>
      </header>
      <dl>
        <div>
          <dt>{{ $t('task.organism') }}</dt>
          <dd>{{ $t(`task.species.${props.task.species}`) }} · {{ props.task.assembly }}</dd>
        </div>
        <div>
          <dt>{{ $t('task.mode') }}</dt>
          <dd>{{ props.task.mode }}</dd>
        </div>
        <div>
          <dt>{{ $t('task.targets') }}</dt>
          <dd>{{ props.task.target_count }}</dd>
        </div>
        <div>
          <dt>{{ $t('task.algorithm') }}</dt>
          <dd><code>{{ algorithmLabel(props.task.algorithm_profile_id) }} · {{ props.task.algorithm_profile_version }}</code></dd>
        </div>
        <div>
          <dt>{{ $t('task.reference') }}</dt>
          <dd><code>{{ referenceLabel(props.task.reference_release_id) }}</code></dd>
        </div>
        <div>
          <dt>{{ $t('task.created') }}</dt>
          <dd>{{ formatDate(props.task.created_at) }}</dd>
        </div>
      </dl>
    </section>

    <footer v-if="props.task.status !== 'completed'">
      <div class="task-actions">
        <NPopconfirm
          v-if="canCancel"
          :positive-text="$t('task.cancel.confirmAction')"
          :negative-text="$t('task.cancel.keepAction')"
          @positive-click="emit('requestCancellation')"
        >
          <template #trigger>
            <NButton
              secondary
              type="error"
              :loading="props.cancellationRequesting"
              :disabled="props.refreshing"
            >
              {{ $t('task.cancel.action') }}
            </NButton>
          </template>
          {{ $t('task.cancel.confirm') }}
        </NPopconfirm>
        <NPopconfirm
          v-if="canRetry"
          :positive-text="$t('task.retry.confirmAction')"
          :negative-text="$t('task.retry.keepAction')"
          @positive-click="emit('requestRetry')"
        >
          <template #trigger>
            <NButton
              secondary
              type="warning"
              :loading="props.retryRequesting"
              :disabled="props.refreshing"
            >
              {{ $t('task.retry.action') }}
            </NButton>
          </template>
          {{ $t('task.retry.confirm') }}
        </NPopconfirm>
        <NButton
          secondary
          :loading="props.refreshing"
          :disabled="props.cancellationRequesting"
          @click="emit('refresh')"
        >
          {{ $t('task.refresh') }}
        </NButton>
      </div>
    </footer>
  </section>
</template>

<style scoped>
.task-panel { padding: clamp(1.4rem, 4vw, 3rem); border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); box-shadow: var(--shadow-large); }
.task-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 1rem; }
.task-heading > div:first-child { display: grid; gap: 0.35rem; min-width: 0; }
.task-heading .heading-actions { display: flex; align-items: center; gap: 0.75rem; flex-shrink: 0; }
.task-heading > div:first-child > span { color: var(--accent); font-family: var(--font-mono); font-size: 0.68rem; letter-spacing: 0.12em; text-transform: uppercase; }
.task-heading h1 { margin: 0; color: var(--text-strong); font-size: 1.45rem; font-weight: 620; line-height: 1.3; overflow-wrap: anywhere; text-wrap: balance; }
.task-id { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
.task-id code { color: var(--text-soft); font-size: 0.72rem; }
.status-summary { display: grid; grid-template-columns: auto 1fr; gap: 0.8rem; margin-top: 1.5rem; padding: 1rem 1.1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-canvas); }
.status-summary__marker { width: 0.65rem; height: 0.65rem; margin-top: 0.3rem; border-radius: 999px; background: var(--text-soft); box-shadow: 0 0 0 5px color-mix(in srgb, var(--text-soft) 12%, transparent); }
.status-summary--running .status-summary__marker, .status-summary--completed .status-summary__marker { background: var(--accent); box-shadow: 0 0 0 5px color-mix(in srgb, var(--accent) 14%, transparent); }
.status-summary--cancelling .status-summary__marker, .status-summary--interrupted .status-summary__marker { background: #f0a020; box-shadow: 0 0 0 5px color-mix(in srgb, #f0a020 14%, transparent); }
.status-summary--failed .status-summary__marker { background: #d94b4b; box-shadow: 0 0 0 5px color-mix(in srgb, #d94b4b 13%, transparent); }
.status-summary h2 { margin: 0; color: var(--text-strong); font-size: 0.95rem; }
.status-summary p { max-width: 48rem; margin: 0.3rem 0 0; color: var(--text-muted); font-size: 0.78rem; line-height: 1.55; }
.progress-section { display: grid; grid-template-columns: minmax(230px, 0.85fr) minmax(0, 1.6fr); gap: 1.75rem; margin-block: 1.5rem; padding: 1.5rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); }
.overall-summary { min-width: 0; }
.progress-section--overview-only { grid-template-columns: minmax(0, 1fr); }
.overall-summary h2 { margin: 0 0 1rem; color: var(--text-strong); font-size: 0.85rem; font-weight: 600; }
.overall-status { display: flex; align-items: center; gap: 1.1rem; }
.overall-stage { display: grid; gap: 0.35rem; }
.overall-stage span { color: var(--text-soft); font-size: 0.72rem; }
.overall-stage strong { color: var(--text-strong); font-size: 1.1rem; font-weight: 600; }
.overall-stage--active strong { color: var(--accent); display: flex; align-items: center; gap: 0.5rem; }
.overall-stage--active strong::before { content: ''; width: 0.45rem; height: 0.45rem; flex-shrink: 0; border-radius: 50%; background: var(--accent); }
.overall-counts { display: grid; gap: 0; margin: 1.1rem 0 0; }
.overall-counts > div { padding: 0.75rem; border-top: 1px solid var(--border-subtle); }
.overall-counts dd strong { font-size: 1rem; font-weight: 550; margin-right: 0.4rem; }
.overall-counts dt > span { text-decoration: underline dotted var(--border-strong); text-underline-offset: 4px; }
.overall-counts > div { display: flex; align-items: center; flex-wrap: wrap; justify-content: space-between; gap: 0.5rem; font-size: 0.75rem; }
.overall-counts dt { display: flex; align-items: center; flex-wrap: wrap; gap: 0.4rem; color: var(--text-soft); }
.overall-counts dd { display: grid; gap: 0.1rem; margin: 0 0 0 auto; text-align: end; color: var(--text-strong); font-variant-numeric: tabular-nums; }
.overall-counts dd small { color: var(--text-muted); font-size: 0.68rem; }
.metric-value { white-space: nowrap; }
.overall-counts dd span { color: var(--text-muted); }
.overall-counts > .overall-counts__active { background: var(--accent-soft); border-radius: var(--radius-control); border-top-color: transparent; box-shadow: inset 3px 0 var(--accent); }
.overall-counts__active dt, .overall-counts__active dd strong { color: var(--accent); }
.overall-summary p { margin: 0.75rem 0 0; color: var(--text-soft); font-size: 0.72rem; }
.progress-focus { border-left: 1px solid var(--border-subtle); padding-left: 1.75rem; }
.cancellation-note { grid-column: 1 / -1; margin: 0; color: var(--text-muted); font-size: 0.75rem; }
.task-update { display: flex; flex-wrap: wrap; gap: 0.25rem 0.5rem; grid-column: 1 / -1; margin: 0; color: var(--text-soft); font-size: 0.72rem; font-variant-numeric: tabular-nums; }
@media (max-width: 760px) {
  .progress-section { grid-template-columns: minmax(0, 1fr); padding: 1rem; gap: 1.25rem; }
  .progress-focus { border-left: 0; border-top: 1px solid var(--border-subtle); padding: 1.25rem 0 0; }
}
.task-snapshot { margin-top: 1rem; padding: 1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); }
.task-snapshot > header { display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; margin-bottom: 0.9rem; }
.task-snapshot h2 { margin: 0; color: var(--text-strong); font-size: 0.9rem; }
.task-snapshot header span { color: var(--text-soft); font-size: 0.68rem; }
.task-snapshot dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.9rem 1.2rem; margin: 0; }
.task-snapshot dl > div { display: grid; gap: 0.2rem; min-width: 0; }
.task-snapshot dt { color: var(--text-soft); font-size: 0.67rem; }
.task-snapshot dd { margin: 0; color: var(--text-strong); font-size: 0.78rem; font-weight: 560; overflow-wrap: anywhere; }
.task-snapshot code { color: var(--text-muted); font-size: 0.66rem; font-weight: 400; }
footer { display: flex; align-items: flex-end; justify-content: flex-end; gap: 1.5rem; margin-top: 2rem; padding-top: 1.25rem; border-top: 1px solid var(--border-subtle); }
.task-actions { display: flex; gap: 0.5rem; }
.task-actions :deep(.n-button) { min-height: 2.5rem; }

@media (max-width: 640px) {
  .task-panel { padding: 1.25rem; }
  .task-heading { align-items: flex-start; flex-direction: column; }
  .task-heading h1 { font-size: 1.45rem; }
  .task-snapshot > header { align-items: flex-start; flex-direction: column; gap: 0.25rem; }
  .task-snapshot dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  footer, .task-actions { align-items: stretch; flex-direction: column; }
}
.task-panel--completed { padding: 0 0 1.25rem; border: 0; border-radius: 0; background: transparent; box-shadow: none; }
.task-panel--completed .task-heading h1 { font-size: clamp(1.15rem, 2vw, 1.4rem); text-wrap: pretty; }
.task-panel--completed .task-update { margin-top: 0.6rem; font-size: 0.68rem; }
</style>
