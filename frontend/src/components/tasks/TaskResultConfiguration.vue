<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DesignTaskSnapshot, ResultOverview } from '@/services/tasks'
import { algorithmLabel, referenceLabel } from '@/utils/versionLabels'

const props = defineProps<{ task: DesignTaskSnapshot; result: ResultOverview }>()
const { locale } = useI18n()
const createdAt = computed(() => new Intl.DateTimeFormat(locale.value, {
  dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(props.task.created_at)))
</script>

<template>
  <div class="result-configuration">
    <section>
      <h2>{{ $t('task.snapshotTitle') }}</h2>
      <dl>
        <div><dt>{{ $t('task.organism') }}</dt><dd>{{ $t(`task.species.${task.species}`) }} · {{ task.assembly }}</dd></div>
        <div><dt>{{ $t('task.mode') }}</dt><dd>{{ task.mode }}</dd></div>
        <div><dt>{{ $t('task.targets') }}</dt><dd>{{ task.target_count.toLocaleString() }}</dd></div>
        <div><dt>{{ $t('task.created') }}</dt><dd>{{ createdAt }}</dd></div>
      </dl>
    </section>
    <section>
      <h2>{{ $t('resultBrowser.methods') }}</h2>
      <dl>
        <div><dt>{{ $t('task.algorithm') }}</dt><dd><code>{{ algorithmLabel(task.algorithm_profile_id) }} · {{ task.algorithm_profile_version }}</code></dd></div>
        <div><dt>{{ $t('task.reference') }}</dt><dd><code>{{ referenceLabel(task.reference_release_id) }}</code></dd></div>
        <div><dt>{{ $t('task.results.offTargetEngine') }}</dt><dd>{{ result.off_target.engine }} {{ result.off_target.engine_version }} · {{ result.off_target.score_model }}</dd></div>
        <div><dt>{{ $t('task.results.mismatchScope') }}</dt><dd>0–{{ result.off_target.maximum_mismatches }}</dd></div>
        <div><dt>{{ $t('task.results.guidesSearched') }}</dt><dd>{{ result.off_target.status === 'not_run' ? $t('task.results.qc.checkStatus.not_run') : result.off_target.searched_guide_count.toLocaleString() }}</dd></div>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.result-configuration { display: grid; gap: 1.75rem; padding-block: 1rem; }
section { min-width: 0; }
h2 { margin: 0 0 1rem; font-size: 0.88rem; font-weight: 600; color: var(--text-strong); }
section + section { border-top: 1px solid var(--border-subtle); padding-top: 1.5rem; }
dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1.25rem 2rem; margin: 0; }
dl > div { min-width: 0; }
dt { color: var(--text-soft); font-size: 0.73rem; }
dd { margin: 0.3rem 0 0; color: var(--text-strong); font-size: 0.82rem; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
code { font-size: 0.75rem; }
@media (max-width: 900px) { dl { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 540px) { dl { grid-template-columns: minmax(0, 1fr); gap: 1rem; } }
</style>
