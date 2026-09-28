<script setup lang="ts">
import { algorithmLabel, referenceLabel } from '@/utils/versionLabels'
import { NAlert, NButton, NTag } from 'naive-ui'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminStatePanel from '@/components/admin/AdminStatePanel.vue'
import { useAdminApiError } from '@/composables/useAdminApiError'
import {
  getAdminAlgorithms,
  getAdminResources,
  type AdminAlgorithm,
  type AdminResource,
} from '@/services/admin'

const { t } = useI18n()
const { capture } = useAdminApiError()
const resource = ref<AdminResource | null>(null)
const algorithms = ref<AdminAlgorithm[]>([])
const loading = ref(true)
const errorCode = ref<string | null>(null)

async function load(): Promise<void> {
  loading.value = true
  errorCode.value = null
  try {
    const [resourceResult, algorithmResults] = await Promise.all([
      getAdminResources(),
      getAdminAlgorithms(),
    ])
    resource.value = resourceResult
    algorithms.value = algorithmResults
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
      :title="t('admin.system.title')"
      :description="t('admin.system.description')"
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
      <div class="system-grid">
        <article class="admin-panel">
          <header class="admin-panel__heading">
            <div>
              <h2>{{ t('admin.system.resources') }}</h2>
              <p>{{ t('admin.system.resourcesHelp') }}</p>
            </div>
            <NTag
              v-if="resource"
              :type="resource.ready ? 'success' : 'error'"
              :bordered="false"
              size="small"
            >
              {{ resource.ready ? t('admin.common.ready') : t('admin.common.unavailable') }}
            </NTag>
          </header>
          <template v-if="resource">
            <dl class="admin-definition-list resource-details">
              <div>
                <dt>{{ t('admin.system.release') }}</dt>
                <dd class="admin-code">
                  {{ referenceLabel(resource.release_id) }}
                </dd>
              </div>
              <div>
                <dt>{{ t('admin.system.validation') }}</dt>
                <dd>{{ resource.ready ? t('admin.system.validationPassed') : t('admin.system.validationFailed') }}</dd>
              </div>
            </dl>
            <NAlert
              v-if="resource.errors.length > 0"
              type="error"
              class="resource-errors"
              :title="t('admin.system.resourceErrors')"
            >
              <ul>
                <li
                  v-for="item in resource.errors"
                  :key="item"
                >
                  {{ item }}
                </li>
              </ul>
            </NAlert>
          </template>
        </article>

        <article class="admin-panel">
          <header class="admin-panel__heading">
            <div>
              <h2>{{ t('admin.system.algorithms') }}</h2>
              <p>{{ t('admin.system.algorithmsHelp') }}</p>
            </div>
          </header>
          <div class="algorithm-list">
            <article
              v-for="algorithm in algorithms"
              :key="`${algorithm.id}@${algorithm.version}`"
            >
              <div>
                <strong>{{ algorithmLabel(algorithm.id) }}</strong>
                <code>{{ algorithm.version }}</code>
              </div>
              <div class="algorithm-modes">
                <NTag
                  v-for="mode in algorithm.modes"
                  :key="mode"
                  size="small"
                  :bordered="false"
                >
                  {{ mode }}
                </NTag>
              </div>
              <div class="algorithm-state">
                <NTag
                  :type="algorithm.enabled ? 'success' : 'default'"
                  size="small"
                  :bordered="false"
                >
                  {{ algorithm.enabled ? t('admin.system.enabled') : t('admin.system.disabled') }}
                </NTag>
                <span v-if="algorithm.is_default">{{ t('admin.system.defaultProfile') }}</span>
              </div>
            </article>
          </div>
        </article>
      </div>
    </AdminStatePanel>
  </section>
</template>

<style scoped>
.system-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem; align-items: start; }
.resource-details > div { border-bottom: 0; }
.resource-errors { margin: 0 1rem 1rem; }
.resource-errors ul { margin: 0; padding-left: 1.2rem; }
.resource-errors li { font-family: var(--font-mono); font-size: 0.75rem; overflow-wrap: anywhere; }
.algorithm-list > article { display: grid; grid-template-columns: minmax(10rem, 1fr) auto auto; align-items: center; gap: 1rem; padding: 0.85rem 1rem; border-bottom: 1px solid var(--border-subtle); }
.algorithm-list > article:last-child { border-bottom: 0; }
.algorithm-list > article > div:first-child { display: grid; gap: 0.2rem; }
.algorithm-list strong { color: var(--text-strong); font-size: 0.8125rem; }
.algorithm-list code { color: var(--text-muted); font-size: 0.75rem; }
.algorithm-modes { display: flex; flex-wrap: wrap; gap: 0.25rem; }
.algorithm-state { display: grid; justify-items: end; gap: 0.2rem; }
.algorithm-state span { color: var(--text-muted); font-size: 0.75rem; }

@media (max-width: 1050px) {
  .system-grid { grid-template-columns: 1fr; }
}

@media (max-width: 560px) {
  .algorithm-list > article { grid-template-columns: 1fr; }
  .algorithm-state { justify-items: start; }
}

@media (min-width: 1680px) {
  .system-grid { grid-template-columns: minmax(24rem, 0.72fr) minmax(0, 1.28fr); gap: 1rem; }
  .algorithm-list > article { grid-template-columns: minmax(14rem, 1fr) minmax(16rem, auto) 8rem; padding: 1rem 1.25rem; }
}
</style>
