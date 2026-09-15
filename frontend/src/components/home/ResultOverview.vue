<script setup lang="ts">
import { Archive, FileText, Search } from '@vicons/tabler'
import { NIcon } from 'naive-ui'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const outputs = [
  { key: 'library', icon: FileText },
  { key: 'evidence', icon: Search },
  { key: 'files', icon: Archive },
] as const
</script>

<template>
  <section
    class="results-overview page-width"
    aria-labelledby="home-results-title"
  >
    <div class="results-overview__heading">
      <h2 id="home-results-title">
        {{ t('home.resultsTitle') }}
      </h2>
      <p>{{ t('home.resultsDescription') }}</p>
    </div>
    <ul class="result-deliverables">
      <li
        v-for="output in outputs"
        :key="output.key"
      >
        <NIcon
          class="result-deliverables__icon"
          :size="22"
          aria-hidden="true"
        >
          <component :is="output.icon" />
        </NIcon>
        <h3>{{ t(`home.outputs.${output.key}.title`) }}</h3>
        <p>{{ t(`home.outputs.${output.key}.description`) }}</p>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.results-overview { margin-block-start: 2rem; padding: 1.75rem 0 0; border-block-start: 1px solid var(--border-subtle); }
.results-overview__heading { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 0.5rem 2rem; }
h2 { margin: 0; color: var(--text-strong); font-size: 1rem; font-weight: 600; }
.results-overview__heading > p { margin: 0; color: var(--text-muted); font-size: 0.82rem; line-height: 1.75; }
.result-deliverables { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 2rem; margin: 1.25rem 0 0; padding: 0; list-style: none; }
.result-deliverables > li { display: grid; grid-template-columns: auto minmax(0, 1fr); align-content: start; gap: 0.65rem 0.85rem; }
.result-deliverables__icon { color: var(--accent); }
h3 { align-self: center; margin: 0; color: var(--text-strong); font-size: 0.92rem; font-weight: 600; }
.result-deliverables p { grid-column: 2; margin: 0; color: var(--text-muted); font-size: 0.82rem; line-height: 1.8; }
@media (max-width: 900px) {
  .result-deliverables { gap: 1.25rem; }
  .result-deliverables p { grid-column: 1 / -1; }
}
@media (max-width: 600px) {
  .results-overview { padding-block-start: 1.5rem; }
  .result-deliverables { grid-template-columns: 1fr; gap: 1.25rem; }
  .result-deliverables p { grid-column: 2; }
}
</style>
