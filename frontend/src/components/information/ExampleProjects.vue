<script setup lang="ts">
import { onMounted, onScopeDispose, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ArrowRight } from '@vicons/tabler'
import { NButton, NIcon, NTag } from 'naive-ui'
import { getExamples, type PublicExampleList } from '@/services/examples'

const { t } = useI18n()
const examples = ref<PublicExampleList['items']>([])
const failed = ref(false)
const loading = ref(false)
let controller: AbortController | undefined
async function load() {
  controller?.abort()
  const request = controller = new AbortController()
  failed.value = false
  loading.value = true
  try {
    const result = await getExamples(request.signal)
    if (!request.signal.aborted) examples.value = result.items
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
  <section
    v-if="examples.length || failed"
    class="example-projects"
    :aria-label="t('examples.title')"
  >
    <h2>{{ t('examples.title') }}</h2>
    <p
      v-if="failed"
      class="example-projects__error"
      role="status"
    >
      {{ t('examples.loadError') }}
      <NButton
        text
        type="primary"
        :loading="loading"
        @click="load"
      >
        {{ t('resultBrowser.retry') }}
      </NButton>
    </p>
    <ul v-else>
      <li
        v-for="item in examples"
        :key="item.id"
      >
        <div class="example-projects__copy">
          <h3>{{ item.project_name }}</h3>
          <div class="example-projects__meta">
            <NTag
              size="small"
              :bordered="false"
            >
              {{ t(`task.species.${item.species}`) }} · {{ item.assembly }}
            </NTag>
            <span>{{ item.mode }}</span>
            <span>{{ t('examples.genes', { count: item.target_count + item.skipped_target_count }) }}</span>
          </div>
        </div>
        <RouterLink
          :to="{ name: 'public-example', params: { taskId: item.id } }"
          class="example-projects__link"
        >
          <span>{{ t('examples.view') }}</span><NIcon
            :component="ArrowRight"
            :size="16"
          />
        </RouterLink>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.example-projects { min-width: 0; padding: 1.25rem clamp(1.25rem, 3vw, 2.5rem); border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); }
h2 { margin: 0; padding-bottom: 0.75rem; border-bottom: 1px solid var(--border-subtle); font-size: 1rem; font-weight: 650; text-wrap: balance; }
ul { list-style: none; margin: 0; padding: 0; }
li { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding-block: 0.875rem; }
li:last-child { padding-bottom: 0; }
li + li { border-top: 1px solid var(--border-subtle); }
.example-projects__copy { min-width: 0; }
h3 { margin: 0 0 0.375rem; font-size: 0.875rem; font-weight: 600; overflow-wrap: anywhere; text-wrap: pretty; }
.example-projects__meta { display: flex; align-items: center; flex-wrap: wrap; gap: 0.6rem; color: var(--text-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.example-projects__link { display: inline-flex; flex-shrink: 0; align-items: center; gap: 0.4rem; min-height: 2.25rem; padding-inline: 0.65rem; border-radius: var(--radius-control-small); color: var(--accent); font-size: 0.8125rem; font-weight: 500; text-decoration: none; }
.example-projects__link:hover { background: var(--accent-soft); }
.example-projects__link:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.example-projects__error { display: flex; align-items: center; flex-wrap: wrap; gap: 0.75rem; color: var(--text-muted); font-size: 0.8125rem; }
@media (max-width: 540px) {
  .example-projects { border-radius: var(--radius-card); }
  li { flex-wrap: wrap; gap: 0.25rem 0.75rem; }
  .example-projects__copy { flex: 1 1 11rem; }
  .example-projects__link { margin-inline-start: auto; }
}
</style>
