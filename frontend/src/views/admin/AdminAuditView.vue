<script setup lang="ts">
import { NButton, NEmpty, NPagination } from 'naive-ui'
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminStatePanel from '@/components/admin/AdminStatePanel.vue'
import { useAdminApiError } from '@/composables/useAdminApiError'
import { useAdminFormatters } from '@/composables/useAdminFormatters'
import { getAuditLogs, type AuditLogList } from '@/services/admin'

const { t } = useI18n()
const { capture } = useAdminApiError()
const { formatDate } = useAdminFormatters()
const result = ref<AuditLogList | null>(null)
const loading = ref(true)
const errorCode = ref<string | null>(null)
const page = ref(1)
const pageSize = ref(50)

async function load(): Promise<void> {
  loading.value = true
  errorCode.value = null
  try {
    result.value = await getAuditLogs(page.value, pageSize.value)
  } catch (error) {
    errorCode.value = await capture(error)
  } finally {
    loading.value = false
  }
}

watch([page, pageSize], load)
onMounted(load)
</script>

<template>
  <section class="admin-page">
    <AdminPageHeader
      :eyebrow="t('admin.audit.eyebrow')"
      :title="t('admin.audit.title')"
      :description="t('admin.audit.description')"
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

    <div class="admin-panel">
      <AdminStatePanel
        :loading="loading"
        :error-code="errorCode"
        @retry="load"
      >
        <template v-if="result">
          <NEmpty
            v-if="result.items.length === 0"
            class="admin-empty"
            :description="t('admin.audit.empty')"
          />
          <div
            v-else
            class="admin-table-wrap"
          >
            <table class="admin-table audit-table">
              <thead>
                <tr>
                  <th>{{ t('admin.audit.time') }}</th>
                  <th>{{ t('admin.audit.actor') }}</th>
                  <th>{{ t('admin.audit.action') }}</th>
                  <th>{{ t('admin.audit.target') }}</th>
                  <th>{{ t('admin.audit.request') }}</th>
                  <th>{{ t('admin.audit.details') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="item in result.items"
                  :key="item.id"
                >
                  <td class="date-cell">
                    {{ formatDate(item.created_at) }}
                  </td>
                  <td>{{ item.actor_username || t('admin.audit.systemActor') }}</td>
                  <td><code>{{ item.action }}</code></td>
                  <td>
                    <span>{{ item.target_type }}</span>
                    <code v-if="item.target_id">{{ item.target_id }}</code>
                  </td>
                  <td><code>{{ item.request_id || '—' }}</code></td>
                  <td>
                    <details>
                      <summary>{{ t('admin.audit.viewDetails') }}</summary>
                      <pre>{{ JSON.stringify(item.details, null, 2) }}</pre>
                    </details>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div
            v-if="result.total > 0"
            class="admin-pagination"
          >
            <NPagination
              v-model:page="page"
              v-model:page-size="pageSize"
              show-size-picker
              :page-sizes="[25, 50, 100]"
              :item-count="result.total"
            />
          </div>
        </template>
      </AdminStatePanel>
    </div>
  </section>
</template>

<style scoped>
.date-cell { min-width: 9rem; white-space: nowrap; }
.audit-table code { display: block; max-width: 14rem; overflow: hidden; color: var(--text-muted); font-family: var(--font-mono); font-size: 0.62rem; text-overflow: ellipsis; white-space: nowrap; }
.audit-table td > span { display: block; margin-bottom: 0.18rem; }
.audit-table details { position: relative; }
.audit-table summary { color: var(--accent); font-size: 0.68rem; cursor: pointer; white-space: nowrap; }
.audit-table pre { min-width: 16rem; max-width: 28rem; max-height: 14rem; margin: 0.5rem 0 0; padding: 0.65rem; overflow: auto; border-radius: var(--radius-control); background: var(--surface-canvas); color: var(--text-muted); font-family: var(--font-mono); font-size: 0.62rem; line-height: 1.5; white-space: pre-wrap; }

@media (min-width: 1680px) {
  .audit-table { table-layout: fixed; }
  .audit-table th:nth-child(1) { width: 11rem; }
  .audit-table th:nth-child(2) { width: 10rem; }
  .audit-table th:nth-child(3) { width: 13rem; }
  .audit-table th:nth-child(4) { width: auto; }
  .audit-table th:nth-child(5) { width: 15rem; }
  .audit-table th:nth-child(6) { width: 5rem; }
}
</style>
