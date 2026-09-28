<script setup lang="ts">
import { referenceLabel } from '@/utils/versionLabels'
import { NButton, NProgress, NTag } from 'naive-ui'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminStatePanel from '@/components/admin/AdminStatePanel.vue'
import { useAdminApiError } from '@/composables/useAdminApiError'
import { useAdminFormatters } from '@/composables/useAdminFormatters'
import { getAdminDashboard, type AdminDashboard } from '@/services/admin'

const { t } = useI18n()
const { capture } = useAdminApiError()
const { formatBytes } = useAdminFormatters()
const dashboard = ref<AdminDashboard | null>(null)
const loading = ref(true)
const errorCode = ref<string | null>(null)

const totalTasks = computed(() =>
  Object.values(dashboard.value?.task_counts ?? {}).reduce((total, value) => total + value, 0),
)
const completedTasks = computed(() => dashboard.value?.task_counts.completed ?? 0)
const completionRate = computed(() =>
  totalTasks.value > 0 ? Math.round((completedTasks.value / totalTasks.value) * 100) : 0,
)

async function load(): Promise<void> {
  loading.value = true
  errorCode.value = null
  try {
    dashboard.value = await getAdminDashboard()
  } catch (error) {
    errorCode.value = await capture(error)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="admin-page">
    <AdminPageHeader
      :title="t('admin.dashboard.title')"
      :description="t('admin.dashboard.description')"
    >
      <template #actions>
        <NButton
          size="small"
          :loading="loading"
          @click="load"
        >
          {{ t('admin.common.refresh') }}
        </NButton>
      </template>
    </AdminPageHeader>

    <AdminStatePanel
      :loading="loading"
      :error-code="errorCode"
      @retry="load"
    >
      <template v-if="dashboard">
        <div class="dashboard-metrics">
          <article>
            <span>{{ t('admin.dashboard.active') }}</span>
            <strong>{{ dashboard.active_tasks }}</strong>
            <small>{{ t('admin.dashboard.activeHelp') }}</small>
          </article>
          <article>
            <span>{{ t('admin.dashboard.queued') }}</span>
            <strong>{{ dashboard.queued_tasks }}</strong>
            <small>{{ t('admin.dashboard.queuedHelp') }}</small>
          </article>
          <article>
            <span>{{ t('admin.dashboard.failed24h') }}</span>
            <strong>{{ dashboard.failed_last_24_hours }}</strong>
            <small>{{ t('admin.dashboard.failed24hHelp') }}</small>
          </article>
          <article>
            <span>{{ t('admin.dashboard.total') }}</span>
            <strong>{{ totalTasks }}</strong>
            <small>{{ t('admin.dashboard.totalHelp') }}</small>
          </article>
        </div>

        <div class="dashboard-grid">
          <article class="admin-panel">
            <header class="admin-panel__heading">
              <div>
                <h2>{{ t('admin.dashboard.taskDistribution') }}</h2>
                <p>{{ t('admin.dashboard.taskDistributionHelp') }}</p>
              </div>
              <RouterLink :to="{ name: 'admin-tasks' }">
                <NButton
                  text
                  type="primary"
                  size="small"
                >
                  {{ t('admin.dashboard.viewTasks') }}
                </NButton>
              </RouterLink>
            </header>
            <div class="admin-panel__body task-distribution">
              <div class="task-distribution__summary">
                <strong>{{ completionRate }}%</strong>
                <span>{{ t('admin.dashboard.completionRate') }}</span>
              </div>
              <NProgress
                type="line"
                :percentage="completionRate"
                :height="7"
                :show-indicator="false"
              />
              <ul>
                <li
                  v-for="(count, status) in dashboard.task_counts"
                  :key="status"
                >
                  <span>{{ t(`task.status.${status}`) }}</span>
                  <strong>{{ count }}</strong>
                </li>
              </ul>
            </div>
          </article>

          <article class="admin-panel">
            <header class="admin-panel__heading">
              <div>
                <h2>{{ t('admin.dashboard.systemHealth') }}</h2>
                <p>{{ t('admin.dashboard.systemHealthHelp') }}</p>
              </div>
              <RouterLink :to="{ name: 'admin-system' }">
                <NButton
                  text
                  type="primary"
                  size="small"
                >
                  {{ t('admin.dashboard.viewSystem') }}
                </NButton>
              </RouterLink>
            </header>
            <dl class="health-list">
              <div>
                <dt>{{ t('admin.dashboard.database') }}</dt>
                <dd>
                  <NTag
                    type="success"
                    :bordered="false"
                    size="small"
                  >
                    {{ t('admin.common.ready') }}
                  </NTag>
                </dd>
              </div>
              <div>
                <dt>{{ t('admin.dashboard.references') }}</dt>
                <dd>
                  <NTag
                    :type="dashboard.reference_status === 'ready' ? 'success' : 'error'"
                    :bordered="false"
                    size="small"
                  >
                    {{ dashboard.reference_status === 'ready' ? t('admin.common.ready') : t('admin.common.unavailable') }}
                  </NTag>
                </dd>
              </div>
              <div>
                <dt>{{ t('admin.dashboard.release') }}</dt>
                <dd class="admin-code">
                  {{ referenceLabel(dashboard.reference_release_id) }}
                </dd>
              </div>
              <div>
                <dt>{{ t('admin.dashboard.diskFree') }}</dt>
                <dd>{{ formatBytes(dashboard.runtime_disk_free_bytes) }}</dd>
              </div>
            </dl>
          </article>
        </div>
      </template>
    </AdminStatePanel>
  </section>
</template>

<style scoped>
.dashboard-metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.75rem; }
.dashboard-metrics article { display: grid; gap: 0.25rem; padding: 1rem 1.1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); }
.dashboard-metrics span { color: var(--text-muted); font-size: 0.75rem; }
.dashboard-metrics strong { color: var(--text-strong); font-family: var(--font-mono); font-size: 1.55rem; font-weight: 600; font-variant-numeric: tabular-nums; }
.dashboard-metrics small { color: var(--text-muted); font-size: 0.75rem; }
.dashboard-grid { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(20rem, 0.8fr); gap: 0.75rem; }
.admin-panel__heading a { text-decoration: none; }
.task-distribution { display: grid; gap: 0.8rem; }
.task-distribution__summary { display: flex; align-items: baseline; gap: 0.55rem; }
.task-distribution__summary strong { color: var(--text-strong); font-family: var(--font-mono); font-size: 1.4rem; }
.task-distribution__summary span { color: var(--text-muted); font-size: 0.75rem; }
.task-distribution ul { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.35rem 1rem; margin: 0.3rem 0 0; padding: 0; list-style: none; }
.task-distribution li { display: flex; justify-content: space-between; gap: 1rem; color: var(--text-muted); font-size: 0.75rem; }
.task-distribution li strong { color: var(--text-strong); font-family: var(--font-mono); }
.health-list { margin: 0; }
.health-list > div { display: flex; align-items: center; justify-content: space-between; gap: 1rem; min-height: 3.1rem; padding: 0.65rem 1rem; border-bottom: 1px solid var(--border-subtle); }
.health-list > div:last-child { border-bottom: 0; }
.health-list dt { color: var(--text-muted); font-size: 0.75rem; }
.health-list dd { margin: 0; color: var(--text-strong); font-size: 0.75rem; text-align: right; }

@media (max-width: 960px) {
  .dashboard-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .dashboard-grid { grid-template-columns: 1fr; }
}

@media (max-width: 480px) {
  .dashboard-metrics { grid-template-columns: 1fr; }
}

@media (min-width: 1680px) {
  .dashboard-metrics { gap: 1rem; }
  .dashboard-metrics article { min-height: 7rem; align-content: center; padding-inline: 1.25rem; }
  .dashboard-grid { grid-template-columns: minmax(0, 1.55fr) minmax(22rem, 0.75fr); gap: 1rem; }
  .task-distribution ul { grid-template-columns: repeat(3, minmax(0, 1fr)); column-gap: 1.5rem; }
}
</style>
