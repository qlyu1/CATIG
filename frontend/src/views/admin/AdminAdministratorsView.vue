<script setup lang="ts">
import { NButton, NTag } from 'naive-ui'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminStatePanel from '@/components/admin/AdminStatePanel.vue'
import { useAdminApiError } from '@/composables/useAdminApiError'
import { useAdminFormatters } from '@/composables/useAdminFormatters'
import { getAdministrators, type Administrator } from '@/services/admin'
import { useAdminStore } from '@/stores/admin'

const { t } = useI18n()
const admin = useAdminStore()
const { capture } = useAdminApiError()
const { formatDate } = useAdminFormatters()
const items = ref<Administrator[]>([])
const loading = ref(true)
const errorCode = ref<string | null>(null)

async function load(): Promise<void> {
  loading.value = true
  errorCode.value = null
  try {
    items.value = (await getAdministrators()).items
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
      :eyebrow="t('admin.administrators.eyebrow')"
      :title="t('admin.administrators.title')"
      :description="t('admin.administrators.description')"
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
        :empty="!loading && !errorCode && items.length === 0"
        :empty-description="t('admin.administrators.empty')"
        @retry="load"
      >
        <div class="admin-table-wrap">
          <table class="admin-table">
            <thead>
              <tr>
                <th>{{ t('admin.administrators.username') }}</th>
                <th>{{ t('admin.administrators.identifier') }}</th>
                <th>{{ t('admin.administrators.status') }}</th>
                <th>{{ t('admin.administrators.lastLogin') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in items"
                :key="item.id"
              >
                <td>
                  <strong>{{ item.username }}</strong>
                  <NTag
                    v-if="item.id === admin.session?.user.id"
                    size="small"
                    :bordered="false"
                  >
                    {{ t('admin.administrators.current') }}
                  </NTag>
                </td>
                <td><code class="admin-code">{{ item.id }}</code></td>
                <td>
                  <NTag
                    :type="item.is_active ? 'success' : 'default'"
                    size="small"
                    :bordered="false"
                  >
                    {{ item.is_active ? t('admin.administrators.active') : t('admin.administrators.inactive') }}
                  </NTag>
                </td>
                <td>{{ formatDate(item.last_login_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </AdminStatePanel>
    </div>

    <aside class="admin-cli-note">
      <div>
        <strong>{{ t('admin.administrators.cliTitle') }}</strong>
        <p>{{ t('admin.administrators.cliDescription') }}</p>
      </div>
      <code>vivo-sgrna-admin create &lt;username&gt;</code>
    </aside>
  </section>
</template>

<style scoped>
.admin-table td:first-child { display: flex; align-items: center; gap: 0.5rem; color: var(--text-strong); }
.admin-cli-note { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding: 1rem 1.1rem; border: 1px solid color-mix(in srgb, var(--accent) 18%, transparent); border-radius: var(--radius-card); background: color-mix(in srgb, var(--accent-soft) 38%, transparent); }
.admin-cli-note strong { color: var(--text-strong); font-size: 0.78rem; }
.admin-cli-note p { margin: 0.2rem 0 0; color: var(--text-muted); font-size: 0.7rem; }
.admin-cli-note code { flex: 0 0 auto; padding: 0.45rem 0.6rem; border-radius: var(--radius-control); background: var(--surface-raised); color: var(--accent); font-size: 0.66rem; }

@media (max-width: 680px) {
  .admin-cli-note { align-items: flex-start; flex-direction: column; }
}

@media (min-width: 1680px) {
  .admin-table { table-layout: fixed; }
  .admin-table th:nth-child(1) { width: 28%; }
  .admin-table th:nth-child(2) { width: auto; }
  .admin-table th:nth-child(3) { width: 10rem; }
  .admin-table th:nth-child(4) { width: 14rem; }
}
</style>
