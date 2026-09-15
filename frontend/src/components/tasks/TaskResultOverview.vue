<script setup lang="ts">
import type { ResultOverview } from '@/services/tasks'
defineProps<{ result: ResultOverview }>()
</script>

<template>
  <section
    class="result-summary"
    :aria-label="$t('task.results.summaryTitle')"
  >
    <div class="summary-metrics">
      <article><span>{{ $t('resultBrowser.checked') }}</span><strong>{{ result.checked_target_count.toLocaleString() }}</strong></article>
      <article class="covered">
        <span>{{ $t('resultBrowser.covered') }}</span><strong>{{ (result.summary.designed_target_count + result.summary.partial_target_count).toLocaleString() }}</strong><small>{{ $t('resultBrowser.coverage', { value: Math.round(result.summary.coverage_fraction * 100) }) }}</small>
      </article>
      <article><span>{{ $t('resultBrowser.skipped') }}</span><strong>{{ result.skipped_target_count.toLocaleString() }}</strong></article>
      <article><span>{{ $t('resultBrowser.selected') }}</span><strong>{{ result.summary.selected_guide_count.toLocaleString() }}</strong><small>{{ $t('resultBrowser.requested', { count: result.guides_per_gene }) }}</small></article>
    </div>
  </section>
</template>

<style scoped>
.result-summary { padding-block: 0.5rem 1rem; }
.summary-metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); padding-block: 0.5rem; border-bottom: 1px solid var(--border-subtle); }
article { min-width: 0; padding: 0.25rem 1.25rem 0.75rem; display: grid; grid-template-columns: auto 1fr; align-items: baseline; align-content: start; gap: 0.2rem 0.6rem; }
article:first-child { padding-left: 0; }
article + article { border-inline-start: 1px solid var(--border-subtle); }
article span { color: var(--text-muted); font-size: 0.76rem; }
article strong { color: var(--text-strong); font-size: 1.3rem; line-height: 1.2; font-variant-numeric: tabular-nums; font-weight: 600; }
article.covered strong { color: var(--accent); }
article small { grid-column: 1 / -1; color: var(--text-soft); font-size: 0.68rem; text-wrap: pretty; }
@media (max-width: 900px) {
  article { grid-template-columns: 1fr; }
}
@media (max-width: 540px) {
  .summary-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  article:nth-child(3) { border-inline-start: 0; }
  article:nth-child(n+3) { border-block-start: 1px solid var(--border-subtle); }
  article { grid-template-columns: auto 1fr; padding: 0.65rem 0.75rem; }
  article:nth-child(odd) { padding-left: 0; }
}
</style>
