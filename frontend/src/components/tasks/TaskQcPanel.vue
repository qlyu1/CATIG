<script setup lang="ts">
import { NTag } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import type { QcDocument } from '@/services/tasks'
import { resultLimitationKeys } from '@/constants/resultLimitations'

const props = defineProps<{
  qc: QcDocument
}>()

const { t, te } = useI18n()

function statusType(status: QcDocument['checks'][number]['status']) {
  if (status === 'not_run') return 'default'
  if (status === 'pass') return 'success'
  if (status === 'warning') return 'warning'
  return 'error'
}

function checkTitle(code: string, fallback: string): string {
  const key = `task.results.qc.codes.${code}`
  return te(key) ? t(key) : fallback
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
      >
        <div class="qc-status">
          <NTag
            :type="statusType(check.status)"
            :bordered="false"
            size="small"
          >
            {{ $t(`task.results.qc.checkStatus.${check.status}`) }}
          </NTag>
        </div>
        <div>
          <span>{{ $t(`task.results.qc.category.${check.category}`) }}</span>
          <strong>{{ checkTitle(check.code, check.title) }}</strong>
          <code>{{ check.code }}</code>
        </div>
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
.qc-list li { display: grid; grid-template-columns: 6rem minmax(0, 1fr); gap: 1rem; align-items: start; padding-block: 1rem; border-block-end: 1px solid var(--border-subtle); }
.qc-list li:first-child { padding-block-start: 0; }
.qc-list li:last-child { border-block-end: 0; }
.qc-list li > div:last-child { display: grid; gap: 0.25rem; }
.qc-list span { color: var(--text-soft); font-size: 0.68rem; }
.qc-list strong { color: var(--text-strong); font-size: 0.86rem; }
.qc-list code { color: var(--text-muted); font-size: 0.65rem; }
.qc-limitations { padding: 1.1rem; border-radius: var(--radius-card); background: color-mix(in srgb, #e7a23b 9%, transparent); }
.qc-limitations h4 { margin: 0 0 0.55rem; color: var(--text-strong); font-size: 0.82rem; }
.qc-limitations ul { display: grid; gap: 0.35rem; margin: 0; padding-inline-start: 1.1rem; color: var(--text-muted); font-size: 0.76rem; line-height: 1.5; }

@media (max-width: 640px) {
  .qc-panel > header { align-items: start; flex-direction: column; }
  .qc-list li { grid-template-columns: 1fr; gap: 0.55rem; }
}
</style>
