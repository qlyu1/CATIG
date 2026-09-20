<script setup lang="ts">
import { computed, ref } from 'vue'
import { useDocumentVisibility, useElementVisibility, usePreferredReducedMotion } from '@vueuse/core'
import { NIcon } from 'naive-ui'
import { Check, Circle, CircleDot, LoaderQuarter, PlayerPause } from '@vicons/tabler'

import { useTaskProgress } from '@/composables/useTaskProgress'
import type { DesignTaskSnapshot } from '@/services/tasks'

const props = defineProps<{ task: DesignTaskSnapshot; locale: string; refreshFailed?: boolean }>()
const { details, lastGene, currentGene, scope, scopeTitleKey, steps, searchElapsedSeconds } = useTaskProgress(() => props.task)
const formatter = computed(() => new Intl.NumberFormat(props.locale))
const progressElement = ref<HTMLElement | null>(null)
const visible = useElementVisibility(progressElement)
const documentVisibility = useDocumentVisibility()
const reducedMotion = usePreferredReducedMotion()
const motionEnabled = computed(() => props.task.status === 'running' && !props.refreshFailed
  && visible.value && documentVisibility.value === 'visible' && reducedMotion.value !== 'reduce')
</script>

<template>
  <section
    v-if="details"
    ref="progressElement"
    class="work-progress"
    :class="{ 'work-progress--motion': motionEnabled }"
    :aria-label="$t(scopeTitleKey)"
  >
    <header class="work-heading">
      <div>
        <span class="work-eyebrow">{{ $t(scopeTitleKey) }}</span>
        <h2 v-if="scope === 'gene'">
          <span class="work-value">
            <Transition
              name="work-value"
              :css="motionEnabled"
            >
              <span :key="currentGene || lastGene || ''">{{ currentGene || lastGene }}</span>
            </Transition>
          </span>
        </h2>
        <h2 v-else-if="scope === 'batch' && details.round_number > 0">
          {{ $t(details.total_rounds ? 'task.work.batchRoundTotal' : 'task.work.batchRound', { round: formatter.format(details.round_number), total: formatter.format(details.total_rounds ?? 0) }) }}
        </h2>
        <h2 v-else>
          {{ $t(`task.work.phase.${details.phase}`) }}
        </h2>
      </div>
      <span
        v-if="scope === 'gene'"
        class="work-position"
      >
        {{ $t('task.work.position', {
          index: formatter.format(Math.min(details.genes_total, details.genes_processed + (currentGene ? 1 : 0))),
          total: formatter.format(details.genes_total),
        }) }}
      </span>
      <span
        v-else-if="scope === 'batch' && details.round_number > 0"
        class="work-position"
      >
        {{ $t('task.work.batchSize', { count: formatter.format(details.round_sequences) }) }}
      </span>
    </header>
    <div
      v-if="scope === 'batch'"
      class="batch-counts"
    >
      <span v-if="details.round_genes != null">
        {{ $t('task.work.batchGenes', { count: formatter.format(details.round_genes) }) }}
      </span>
      <span>{{ $t(details.total_sequences ? 'task.work.scoredSequencesTotal' : 'task.work.scoredSequences', { count: formatter.format(details.assessed_sequences), total: formatter.format(details.total_sequences ?? 0) }) }}</span>
    </div>
    <ol
      v-if="steps.length"
      class="work-steps"
      :aria-label="$t('task.work.internalSteps')"
    >
      <li
        v-for="step in steps"
        :key="step.key"
        :class="['work-step', `work-step--${step.state}`]"
        :data-step="step.key"
        :aria-current="step.state === 'active' ? 'step' : undefined"
      >
        <span
          class="work-step-icon"
          aria-hidden="true"
        >
          <NIcon
            :size="18"
            :class="{ 'work-step-spinner': step.state === 'active' && motionEnabled }"
            :component="step.state === 'done' ? Check : step.state === 'active' ? (motionEnabled ? LoaderQuarter : CircleDot) : step.state === 'pending' ? Circle : PlayerPause"
          />
        </span>
        <span>{{ $t(`task.work.step.${step.key}`) }}</span>
        <small>{{ $t(`task.work.stepState.${step.state}`) }}</small>
        <div
          v-if="step.key === 'searching' && details.phase === 'searching' && (details.search_reference || searchElapsedSeconds !== null)"
          class="search-detail"
        >
          <span
            v-if="details.search_reference"
            class="work-value"
          >
            <Transition
              name="work-value"
              :css="motionEnabled"
            >
              <span :key="details.search_reference">
                {{ $t(['running', 'cancelling'].includes(props.task.status) ? 'task.work.searchReference' : 'task.work.stoppedSearchReference', { reference: details.search_reference }) }}
              </span>
            </Transition>
          </span>
          <span v-if="searchElapsedSeconds !== null">
            {{ $t('task.work.searchElapsed', {
              minutes: formatter.format(Math.floor(searchElapsedSeconds / 60)),
              seconds: formatter.format(searchElapsedSeconds % 60),
            }) }}
          </span>
        </div>
      </li>
    </ol>
    <p v-if="scope === 'batch' && props.task.status === 'running'">
      {{ $t('task.work.searchNote') }}
    </p>
  </section>
</template>

<style scoped>
.work-progress { min-width: 0; font-variant-numeric: tabular-nums; }
.work-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem; }
.work-eyebrow { color: var(--text-muted); font-size: 0.75rem; }
.work-heading h2 { margin: 0.35rem 0 0; color: var(--text-strong); font-size: 1.25rem; font-weight: 600; line-height: 1.4; overflow-wrap: anywhere; text-wrap: balance; }
.work-position { color: var(--text-muted); background: var(--surface-canvas); border-radius: var(--radius-control); padding: 0.35rem 0.6rem; font-size: 0.75rem; }
.batch-counts { display: flex; flex-wrap: wrap; gap: 0.5rem 1rem; margin-top: 0.75rem; color: var(--text-muted); font-size: 0.75rem; }
.work-steps { display: grid; gap: 0.4rem; list-style: none; margin: 1.1rem 0 0; padding: 0; }
.work-step { display: grid; grid-template-columns: 18px 1fr auto; align-items: center; gap: 0.75rem; padding: 0.6rem 0.75rem; border-radius: var(--radius-control); color: var(--text-soft); font-size: 0.82rem; }
.work-step small { font-size: 0.72rem; }
.search-detail { grid-column: 2 / -1; display: flex; flex-wrap: wrap; gap: 0.3rem 1rem; color: var(--text-muted); font-size: 0.72rem; font-weight: 400; overflow-wrap: anywhere; }
.work-step--done { color: var(--text-muted); }
.work-step--done :deep(.n-icon) { color: var(--accent); }
.work-step--active { background: var(--accent-soft); color: var(--accent); font-weight: 550; }
.work-step--stopped, .work-step--stopping { color: var(--text-strong); background: var(--surface-canvas); }
.work-progress--motion .work-step { transition: background-color 180ms ease-out, color 180ms ease-out; }
.work-step-icon { display: grid; width: 18px; height: 18px; }
.work-step-icon :deep(.n-icon) { grid-area: 1 / 1; }
.work-step-spinner { animation: work-spin 1.5s linear infinite; }
.work-value { display: inline-grid; }
.work-value > span { grid-area: 1 / 1; }
.work-value-enter-active { transition: opacity 180ms ease-out, transform 180ms ease-out; }
.work-value-leave-active { transition: opacity 100ms ease-in; }
.work-value-enter-from { opacity: 0; transform: translateY(2px); }
.work-value-leave-to { opacity: 0; }
.work-progress--motion .work-step--done :deep(.n-icon) { animation: work-done 180ms ease-out; }
@keyframes work-spin { to { transform: rotate(360deg); } }
@keyframes work-done { from { opacity: 0.5; transform: scale(0.85); } to { opacity: 1; transform: scale(1); } }
@media (prefers-reduced-motion: reduce) {
  .work-step-spinner, .work-step--done :deep(.n-icon) { animation: none !important; }
  .work-step, .work-value > span, .work-step-icon :deep(.n-icon) { transition: none !important; }
}
p { margin: 0.75rem 0 0; color: var(--text-soft); font-size: 0.72rem; line-height: 1.6; text-wrap: pretty; }
@media (max-width: 640px) {
  .work-heading h2 { font-size: 1.1rem; }
  .work-step { gap: 0.5rem; padding-inline: 0.5rem; }
}
</style>
