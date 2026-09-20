<script setup lang="ts">
import { NTable, NTag } from 'naive-ui'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { DesignTaskSnapshot } from '@/services/tasks'

defineProps<{ tasks: DesignTaskSnapshot[], view: 'table' | 'cards' }>()
const { t, locale } = useI18n()
const dateFormatter = computed(() => new Intl.DateTimeFormat(locale.value, {
  year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
}))
const numberFormatter = computed(() => new Intl.NumberFormat(locale.value))

function formatDate(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : dateFormatter.value.format(date)
}

function statusType(status: DesignTaskSnapshot['status']): 'default' | 'info' | 'success' | 'warning' | 'error' {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'error'
  if (status === 'cancelling' || status === 'interrupted') return 'warning'
  if (status === 'running') return 'info'
  return 'default'
}

function showStage(task: DesignTaskSnapshot) {
  return task.stage && ['running', 'cancelling', 'failed', 'interrupted'].includes(task.status)
}
</script>

<template>
  <div
    v-if="view === 'table'"
    class="history-table-scroll"
    role="region"
    :aria-label="t('history.tableView')"
    tabindex="0"
  >
    <NTable
      class="history-table"
      :bordered="false"
      :single-line="true"
      size="small"
    >
      <thead>
        <tr>
          <th class="history-table__name">
            {{ t('history.columns.name') }}
          </th>
          <th class="history-table__status">
            {{ t('history.columns.status') }}
          </th>
          <th class="history-table__scope">
            {{ t('history.columns.scope') }}
          </th>
          <th class="history-table__count">
            {{ t('history.columns.genes') }}
          </th>
          <th class="history-table__date">
            {{ t('history.columns.updated') }}
          </th>
          <th class="history-table__actions">
            {{ t('history.columns.actions') }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="task in tasks"
          :key="task.id"
        >
          <td>
            <RouterLink
              class="task-name"
              :to="{ name: 'task-workspace', params: { taskId: task.id } }"
            >
              {{ task.project_name }}
            </RouterLink>
            <code class="task-identifier">{{ task.id }}</code>
          </td>
          <td>
            <NTag
              size="small"
              :bordered="false"
              :type="statusType(task.status)"
            >
              {{ t(`task.status.${task.status}`) }}
            </NTag>
            <span
              v-if="showStage(task)"
              class="task-stage"
            >{{ t(`task.stage.${task.stage}`) }}</span>
          </td>
          <td>
            <span class="task-mode">{{ task.mode }}</span>
            <span class="task-scope">{{ t(`task.species.${task.species}`) }} · {{ task.assembly }}</span>
          </td>
          <td class="history-table__count">
            {{ numberFormatter.format(task.target_count) }}
          </td>
          <td><time :datetime="task.updated_at">{{ formatDate(task.updated_at) }}</time></td>
          <td>
            <slot
              name="actions"
              :task="task"
            />
          </td>
        </tr>
      </tbody>
    </NTable>
  </div>

  <ul
    v-else
    class="task-grid"
  >
    <li
      v-for="task in tasks"
      :key="task.id"
    >
      <article class="task-card">
        <header class="task-card__header">
          <span class="task-mode">{{ task.mode }}</span>
          <NTag
            size="small"
            :bordered="false"
            :type="statusType(task.status)"
          >
            {{ t(`task.status.${task.status}`) }}
          </NTag>
        </header>
        <div class="task-card__identity">
          <h2>
            <RouterLink
              class="task-name"
              :to="{ name: 'task-workspace', params: { taskId: task.id } }"
            >
              {{ task.project_name }}
            </RouterLink>
          </h2>
          <code class="task-identifier">{{ task.id }}</code>
        </div>
        <dl class="task-card__metadata">
          <div>
            <dt>{{ t('history.columns.scope') }}</dt>
            <dd>{{ t(`task.species.${task.species}`) }} · {{ task.assembly }}</dd>
          </div>
          <div>
            <dt>{{ t('history.columns.genes') }}</dt>
            <dd>{{ numberFormatter.format(task.target_count) }}</dd>
          </div>
        </dl>
        <span
          v-if="showStage(task)"
          class="task-stage"
        >{{ t(`task.stage.${task.stage}`) }}</span>
        <footer class="task-card__footer">
          <div class="task-card__date">
            <time
              :datetime="task.updated_at"
              :title="`${t('history.columns.updated')} · ${formatDate(task.updated_at)}`"
            >{{ formatDate(task.updated_at) }}</time>
          </div>
          <slot
            name="actions"
            :task="task"
          />
        </footer>
      </article>
    </li>
  </ul>
</template>

<style scoped>
.history-table-scroll { overflow-x: auto; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); }
.history-table { width: 100%; min-width: 960px; table-layout: fixed; font-size: 0.8125rem; }
.history-table :deep(th), .history-table :deep(td) { padding: 1rem; }
.history-table :deep(th) { color: var(--text-muted); font-size: 0.75rem; font-weight: 600; }
.history-table :deep(td) { vertical-align: middle; color: var(--text-strong); }
.history-table :deep(tbody tr:last-child td) { border-bottom: 0; }
.history-table__name { width: 27%; }
.history-table__status { width: 14%; }
.history-table__scope { width: 15%; }
.history-table__count { width: 8%; text-align: end; font-variant-numeric: tabular-nums; }
.history-table__date { width: 19%; }
.history-table__actions { width: 17%; text-align: end; }
.task-name { color: var(--text-strong); font-size: 0.9375rem; font-weight: 600; line-height: 1.6; text-decoration: none; overflow-wrap: anywhere; }
.task-name:hover { color: var(--accent); }
.task-identifier { display: block; margin-top: 0.3rem; color: var(--text-muted); font-family: var(--font-mono); font-size: 0.6875rem; line-height: 1.6; overflow-wrap: anywhere; }
.task-mode { color: var(--text-strong); font-size: 0.8125rem; font-weight: 600; }
.task-scope, .task-stage { display: block; margin-top: 0.35rem; color: var(--text-muted); font-size: 0.75rem; line-height: 1.6; }
time { color: var(--text-muted); font-size: 0.75rem; line-height: 1.6; font-variant-numeric: tabular-nums; }
.task-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin: 0; padding: 0; list-style: none; }
.task-grid > li { min-width: 0; }
.task-card { display: flex; flex-direction: column; height: 100%; padding: 1.25rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); }
.task-card__header { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; }
.task-card__identity { margin-top: 1rem; }
.task-card h2 { margin: 0; font-size: 1rem; line-height: 1.6; }
.task-card h2 .task-name { font-size: inherit; }
.task-card__metadata { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 1rem; margin: 1.25rem 0 0.75rem; }
.task-card__metadata dt { color: var(--text-muted); font-size: 0.75rem; }
.task-card__metadata dd { margin: 0.35rem 0 0; color: var(--text-strong); font-size: 0.8125rem; font-variant-numeric: tabular-nums; }
.task-card > .task-stage { margin-bottom: 0.75rem; }
.task-card__footer { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; margin-top: auto; padding-top: 0.85rem; border-top: 1px solid var(--border-subtle); }
.task-card__date { flex: 1; min-width: 0; }
.task-card__footer :slotted(.task-actions) { flex: none; }
@media (max-width: 1100px) { .task-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 680px) { .task-grid { grid-template-columns: minmax(0, 1fr); } }
</style>
