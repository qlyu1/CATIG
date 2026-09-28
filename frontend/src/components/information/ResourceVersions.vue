<script setup lang="ts">
import { NButton } from 'naive-ui'
import { onMounted, onScopeDispose, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { getCapabilities, type Capabilities } from '@/services/capabilities'
import { algorithmLabel, referenceLabel } from '@/utils/versionLabels'

const { t } = useI18n()
const capabilities = ref<Capabilities | null>(null)
const loading = ref(true)
const failed = ref(false)
let controller: AbortController | null = null

async function load() {
  controller?.abort()
  const request = new AbortController()
  controller = request
  loading.value = true
  failed.value = false
  try {
    const response = await getCapabilities(request.signal)
    if (!request.signal.aborted) capabilities.value = response
  } catch {
    if (!request.signal.aborted) failed.value = true
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

onMounted(load)
onScopeDispose(() => controller?.abort())
</script>

<template>
  <div
    class="resource-versions"
    :aria-busy="loading"
  >
    <h3>{{ t('publicPages.versions') }}</h3>
    <p
      v-if="loading"
      role="status"
    >
      {{ t('publicPages.versionLoading') }}
    </p>
    <div
      v-else-if="failed"
      role="status"
    >
      <p>{{ t('publicPages.versionError') }}</p>
      <NButton
        size="small"
        secondary
        @click="load"
      >
        {{ t('publicPages.retry') }}
      </NButton>
    </div>
    <dl v-else-if="capabilities">
      <div
        v-for="profile in capabilities.algorithm_profiles"
        :key="`${profile.id}:${profile.version}`"
      >
        <dt>{{ t('publicPages.profile') }}</dt>
        <dd>{{ algorithmLabel(profile.id) }} · {{ profile.version }}</dd>
      </div>
      <div>
        <dt>{{ t('publicPages.reference') }}</dt>
        <dd>{{ referenceLabel(capabilities.reference_release_id) }}</dd>
      </div>
    </dl>
  </div>
</template>

<style scoped>
.resource-versions { margin-block: 1.5rem 1rem; padding: 1.15rem 1.25rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-canvas); }
h3 { margin: 0 0 1rem; color: var(--text-strong); font-size: 0.82rem; font-weight: 600; }
p { margin: 0 0 0.75rem; color: var(--text-muted); font-size: 0.85rem; line-height: 1.7; }
dl { display: grid; gap: 0.75rem; margin: 0; }
dl > div { display: grid; grid-template-columns: 10rem minmax(0, 1fr); gap: 0.5rem 1rem; }
dl > div + div { padding-top: 0.75rem; border-top: 1px solid var(--border-subtle); }
dt { color: var(--text-muted); font-size: 0.8rem; }
dd { margin: 0; overflow-wrap: anywhere; font-family: var(--font-mono); font-size: 0.78rem; }
@media (max-width: 540px) { dl > div { grid-template-columns: minmax(0, 1fr); gap: 0.25rem; } }
</style>
