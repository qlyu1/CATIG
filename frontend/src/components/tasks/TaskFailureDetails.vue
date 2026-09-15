<script setup lang="ts">
import { computed, ref } from 'vue'
import { NButton, NSpin } from 'naive-ui'

import type { TaskDiagnostic } from '@/services/tasks'
import { copyText } from '@/utils/clipboard'

const props = defineProps<{
  diagnostic: TaskDiagnostic | null
  loading?: boolean
  errorCode?: string | null
}>()

const copied = ref(false)
const hasSummary = computed(() => Boolean(props.diagnostic?.error_code || props.diagnostic?.error_message))
const diagnosticText = computed(() => {
  const diagnostic = props.diagnostic
  if (!diagnostic) return ''
  return [
    diagnostic.error_code ? `error_code: ${diagnostic.error_code}` : '',
    diagnostic.error_message ? `message: ${diagnostic.error_message}` : '',
    diagnostic.stage ? `stage: ${diagnostic.stage}` : '',
    diagnostic.log ?? '',
  ]
    .filter(Boolean)
    .join('\n')
})

async function copyDiagnostic(): Promise<void> {
  if (!diagnosticText.value || !(await copyText(diagnosticText.value))) return
  copied.value = true
  window.setTimeout(() => {
    copied.value = false
  }, 2_500)
}
</script>

<template>
  <section
    class="task-failure-details"
    data-testid="task-failure-details"
    role="alert"
  >
    <header class="task-failure-details__heading">
      <div>
        <span class="task-failure-details__eyebrow">{{ $t('task.failure.eyebrow') }}</span>
        <h2>{{ $t('task.failure.title') }}</h2>
      </div>
      <NButton
        v-if="diagnosticText"
        text
        size="small"
        type="error"
        data-testid="copy-task-diagnostic"
        @click="copyDiagnostic"
      >
        {{ copied ? $t('task.failure.copied') : $t('task.failure.copy') }}
      </NButton>
    </header>

    <NSpin
      v-if="props.loading"
      size="small"
      class="task-failure-details__loading"
    />
    <template v-else>
      <p
        v-if="props.errorCode"
        class="task-failure-details__muted"
      >
        {{ $t('task.failure.loadError', { code: props.errorCode }) }}
      </p>
      <template v-if="props.diagnostic">
        <dl
          v-if="hasSummary"
          class="task-failure-details__summary"
        >
          <div v-if="props.diagnostic.stage">
            <dt>{{ $t('task.failure.stage') }}</dt>
            <dd>{{ $t(`task.stage.${props.diagnostic.stage}`) }}</dd>
          </div>
          <div v-if="props.diagnostic.error_code">
            <dt>{{ $t('task.failure.code') }}</dt>
            <dd><code>{{ props.diagnostic.error_code }}</code></dd>
          </div>
          <div>
            <dt>{{ $t('task.failure.message') }}</dt>
            <dd>{{ props.diagnostic.error_message || $t('task.failure.noDetails') }}</dd>
          </div>
        </dl>
        <p
          v-else
          class="task-failure-details__muted"
        >
          {{ $t('task.failure.noDetails') }}
        </p>

        <details
          v-if="props.diagnostic.log"
          class="task-failure-details__log"
        >
          <summary>{{ $t('task.failure.technicalDetails') }}</summary>
          <pre tabindex="0">{{ props.diagnostic.log }}</pre>
          <small v-if="props.diagnostic.log_truncated">{{ $t('task.failure.truncated') }}</small>
        </details>
        <p
          v-if="props.diagnostic.diagnostic_id"
          class="task-failure-details__reference"
        >
          {{ $t('task.failure.reference', { id: props.diagnostic.diagnostic_id }) }}
        </p>
      </template>
      <p
        v-else
        class="task-failure-details__muted"
      >
        {{ $t('task.failure.noDetails') }}
      </p>
    </template>
  </section>
</template>

<style scoped>
.task-failure-details { margin-top: 1rem; padding: 1.1rem 1.2rem; border: 1px solid color-mix(in srgb, #d94b4b 32%, var(--border-subtle)); border-radius: var(--radius-card); background: color-mix(in srgb, #d94b4b 6%, var(--surface-canvas)); }
.task-failure-details__heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 1rem; }
.task-failure-details__eyebrow { color: #b53b3b; font-family: var(--font-mono); font-size: 0.62rem; letter-spacing: 0.12em; text-transform: uppercase; }
.task-failure-details h2 { margin: 0.2rem 0 0; color: var(--text-strong); font-size: 0.9rem; }
.task-failure-details__summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.8rem 1rem; margin: 1rem 0 0; }
.task-failure-details__summary > div { display: grid; gap: 0.2rem; min-width: 0; }
.task-failure-details dt { color: var(--text-soft); font-size: 0.66rem; }
.task-failure-details dd { margin: 0; color: var(--text-strong); font-size: 0.76rem; overflow-wrap: anywhere; }
.task-failure-details code { color: #a73535; font-family: var(--font-mono); font-size: 0.68rem; }
.task-failure-details__log { margin-top: 1rem; border-top: 1px solid color-mix(in srgb, #d94b4b 18%, var(--border-subtle)); padding-top: 0.75rem; }
.task-failure-details__log summary { color: var(--text-strong); font-size: 0.72rem; font-weight: 600; cursor: pointer; }
.task-failure-details__log pre { max-height: 18rem; margin: 0.7rem 0 0; padding: 0.8rem; overflow: auto; border-radius: 0.55rem; background: color-mix(in srgb, var(--surface-canvas) 82%, #000); color: var(--text-muted); font-family: var(--font-mono); font-size: 0.66rem; line-height: 1.55; white-space: pre-wrap; overflow-wrap: anywhere; }
.task-failure-details__log small, .task-failure-details__reference, .task-failure-details__muted { color: var(--text-soft); font-size: 0.68rem; line-height: 1.5; }
.task-failure-details__log small { display: block; margin-top: 0.45rem; }
.task-failure-details__reference { margin: 0.8rem 0 0; }
.task-failure-details__loading { margin-top: 1rem; }
.task-failure-details__muted { margin: 1rem 0 0; }

@media (max-width: 640px) {
  .task-failure-details__summary { grid-template-columns: 1fr; }
}
</style>
