<script setup lang="ts">
import { NAlert, NButton, NEmpty, NSpin, NTag } from 'naive-ui'
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'

import { useLocalTaskHistory } from '@/composables/useLocalTaskHistory'
import type { DesignTaskSnapshot } from '@/services/tasks'

const { t, locale } = useI18n()
const history = useLocalTaskHistory()

const dateFormatter = computed(
  () =>
    new Intl.DateTimeFormat(locale.value, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }),
)

onMounted(() => history.load())

function formatDate(value: string): string {
  return dateFormatter.value.format(new Date(value))
}

function statusType(
  status: DesignTaskSnapshot['status'],
): 'default' | 'info' | 'success' | 'warning' | 'error' {
  if (status === 'completed') return 'success'
  if (status === 'failed' || status === 'cancelled') return 'error'
  if (status === 'cancelling' || status === 'interrupted') return 'warning'
  if (status === 'running') return 'info'
  return 'default'
}
</script>

<template>
  <div class="history-page page-width">
    <header class="history-heading">
      <div>
        <span>{{ t('history.eyebrow') }}</span>
        <h1>{{ t('history.title') }}</h1>
        <p>{{ t('history.description') }}</p>
      </div>
      <RouterLink :to="{ name: 'design' }">
        <NButton type="primary">
          {{ t('history.newDesign') }}
        </NButton>
      </RouterLink>
    </header>

    <NAlert
      v-if="history.errorCode.value"
      type="error"
      class="history-error"
    >
      <p>{{ t('history.loadError') }}</p>
      <NButton
        size="small"
        @click="history.load"
      >
        {{ t('history.retry') }}
      </NButton>
    </NAlert>

    <div
      v-else-if="history.loading.value"
      class="history-loading"
    >
      <NSpin size="large" />
      <p>{{ t('history.loading') }}</p>
    </div>

    <NEmpty
      v-else-if="history.items.value.length === 0"
      class="history-empty"
      :description="t('history.emptyDescription')"
    >
      <template #extra>
        <div class="empty-actions">
          <RouterLink :to="{ name: 'design' }">
            <NButton type="primary">
              {{ t('history.newDesign') }}
            </NButton>
          </RouterLink>
        </div>
      </template>
    </NEmpty>

    <ol
      v-else
      class="task-list"
    >
      <li
        v-for="item in history.items.value"
        :key="item.snapshot.id"
      >
        <article class="task-card">
          <div class="task-card__main">
            <div class="task-card__title">
              <div>
                <h2>{{ item.snapshot.project_name }}</h2>
                <code>{{ item.snapshot.id }}</code>
              </div>
              <NTag
                :type="statusType(item.snapshot.status)"
                :bordered="false"
              >
                {{ t(`task.status.${item.snapshot.status}`) }}
              </NTag>
            </div>

            <div class="task-card__metadata">
              <span>{{ item.snapshot.species }} · {{ item.snapshot.assembly }}</span>
              <span>{{ item.snapshot.mode }}</span>
              <span>{{ t('history.targetCount', { count: item.snapshot.target_count }) }}</span>
              <span>{{ formatDate(item.snapshot.updated_at) }}</span>
            </div>

            <span
              v-if="item.snapshot.stage && item.snapshot.status !== 'completed'"
              class="task-card__stage"
            >
              {{ t(`task.stage.${item.snapshot.stage}`) }}
            </span>
          </div>

          <RouterLink :to="{ name: 'task-workspace', params: { taskId: item.snapshot.id } }">
            <NButton secondary>
              {{ t('history.openTask') }}
            </NButton>
          </RouterLink>
        </article>
      </li>
    </ol>

    <aside class="local-note">
      <span aria-hidden="true">⌂</span>
      <div>
        <strong>{{ t('history.localNoteTitle') }}</strong>
        <p>{{ t('history.localNoteDescription') }}</p>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.history-page { max-width: 68rem; padding-block: clamp(2rem, 5vw, 4.5rem) 5rem; }
.history-heading { display: flex; align-items: end; justify-content: space-between; gap: 2rem; margin-bottom: 2rem; }
.history-heading > div { max-width: 42rem; }
.history-heading span { color: var(--accent); font-family: var(--font-mono); font-size: 0.68rem; font-weight: 700; letter-spacing: 0.13em; text-transform: uppercase; }
.history-heading h1 { margin: 0.45rem 0 0.6rem; color: var(--text-strong); font-size: var(--font-size-page-title); font-weight: 620; letter-spacing: -0.035em; line-height: 1.12; }
.history-heading p { margin: 0; color: var(--text-muted); line-height: 1.65; }
.history-heading a, .empty-actions a, .task-card > a { text-decoration: none; }
.history-error { margin-bottom: 1.25rem; }
.history-error p { margin: 0 0 0.75rem; }
.history-loading { display: grid; place-items: center; min-height: 22rem; color: var(--text-muted); }
.history-empty { min-height: 22rem; padding: 4rem 1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); }
.empty-actions { display: flex; gap: 0.6rem; }
.task-list { display: grid; gap: 0.75rem; margin: 0; padding: 0; list-style: none; }
.task-card { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 1.5rem; align-items: center; padding: 1.25rem 1.35rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); box-shadow: 0 8px 28px rgb(24 61 44 / 5%); }
.task-card__main { min-width: 0; }
.task-card__title { display: flex; align-items: start; justify-content: space-between; gap: 1rem; }
.task-card__title h2 { margin: 0; color: var(--text-strong); font-size: 1rem; font-weight: 650; overflow-wrap: anywhere; }
.task-card__title code { display: block; margin-top: 0.25rem; color: var(--text-soft); font-size: 0.68rem; overflow-wrap: anywhere; }
.task-card__metadata { display: flex; flex-wrap: wrap; gap: 0.35rem 1.1rem; margin: 0.9rem 0 0.75rem; color: var(--text-muted); font-size: 0.78rem; font-variant-numeric: tabular-nums; }
.local-note { display: grid; grid-template-columns: auto 1fr; gap: 0.75rem; margin-top: 1.5rem; padding: 1rem 1.1rem; border-radius: var(--radius-card); background: color-mix(in srgb, var(--accent-soft) 44%, transparent); }
.local-note > span { color: var(--accent); font-size: 1.1rem; }
.local-note div { display: grid; gap: 0.2rem; }
.local-note strong { color: var(--text-strong); font-size: 0.82rem; }
.local-note p { margin: 0; color: var(--text-muted); font-size: 0.76rem; line-height: 1.5; }

@media (max-width: 680px) {
  .history-heading, .task-card { align-items: stretch; grid-template-columns: 1fr; }
  .history-heading { align-items: flex-start; flex-direction: column; }
  .task-card > a :deep(.n-button), .history-heading > a :deep(.n-button) { width: 100%; }
}
</style>
