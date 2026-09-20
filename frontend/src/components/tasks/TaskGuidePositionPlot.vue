<script setup lang="ts">
import { computed, ref } from 'vue'
import { useElementSize } from '@vueuse/core'
import { useI18n } from 'vue-i18n'
import { guideState, positionLayout, type EvidenceGuide, type GuideState } from '@/utils/guideEvidence'

const props = defineProps<{
  guides: EvidenceGuide[]
  windows: Record<string, [number, number]>
  focusedId: string | null
  filter?: 'all' | GuideState
}>()
const emit = defineEmits<{ select: [guide: EvidenceGuide] }>()
const { t } = useI18n()
const container = ref<HTMLElement | null>(null)
const { width } = useElementSize(container)
const plotWidth = computed(() => Math.max(240, Math.round(width.value || 800)))
const domain = computed<[number, number]>(() => {
  const values = [0, ...Object.values(props.windows).flat(), ...props.guides.flatMap(g =>
    g.targeting_context.kind === 'tss' ? [g.targeting_context.relative_to_tss_bp] : [])]
  return [Math.min(...values) - 20, Math.max(...values) + 20]
})
const layout = computed(() => positionLayout(props.guides, plotWidth.value, domain.value))
// Filtering changes visibility only: coordinates, lanes and chart height remain stable.
const visiblePoints = computed(() => layout.value.points.filter(point =>
  !props.filter || props.filter === 'all' || guideState(point.guide) === props.filter))
const hasExact = computed(() => props.guides.some(guide => (guide.specificity?.exact_additional_loci ?? 0) > 0))
const ticks = computed(() => {
  // Keep upstream and downstream extents legible on narrow screens, including TSS=0.
  if (plotWidth.value < 480) return [...new Set([domain.value[0] + 20, 0, domain.value[1] - 20])]
  const step = Math.max(20, Math.ceil((domain.value[1] - domain.value[0]) / 6 / 20) * 20)
  const values: number[] = []
  for (let value = Math.ceil(domain.value[0] / step) * step; value <= domain.value[1]; value += step) values.push(value)
  return values
})
const bands = computed(() => ['rescue', 'standard', 'ideal'].flatMap(key => {
  const bounds = props.windows[key]
  return bounds ? [{ key, left: layout.value.x(bounds[0]), width: layout.value.x(bounds[1]) - layout.value.x(bounds[0]) }] : []
}))
function label(guide: EvidenceGuide) {
  const relative = guide.targeting_context.kind === 'tss' ? guide.targeting_context.relative_to_tss_bp : ''
  return `${guide.sequence}, ${relative} bp, ${t(`guideEvidence.states.${guideState(guide)}`)}`
}
</script>

<template>
  <figure
    ref="container"
    class="position-plot"
  >
    <figcaption>
      <span>{{ t('guideEvidence.positionTitle') }}</span>
      <span class="plot-count">{{ t('guideEvidence.visibleCandidates', { count: visiblePoints.length, total: layout.points.length }) }}</span>
    </figcaption>
    <!-- Trim 8 px of empty space above the TSS label without scaling the plot. -->
    <svg
      :viewBox="`0 8 ${plotWidth} ${layout.axisY + 30}`"
      :height="layout.axisY + 30"
      role="group"
      :aria-label="t('guideEvidence.positionTitle')"
    >
      <g
        v-for="band in bands"
        :key="band.key"
        :class="['window-band', `window-band--${band.key}`]"
        aria-hidden="true"
      >
        <rect
          :x="band.left"
          y="34"
          :width="band.width"
          :height="layout.axisY - 34"
        />
      </g>
      <line
        :x1="layout.x(0)"
        :x2="layout.x(0)"
        y1="28"
        :y2="layout.axisY"
        class="tss-line"
      />
      <text
        :x="layout.x(0)"
        y="20"
        text-anchor="middle"
      >TSS · 0</text>
      <g
        v-for="tick in ticks"
        :key="tick"
        aria-hidden="true"
      >
        <line
          v-if="tick !== 0"
          :x1="layout.x(tick)"
          :x2="layout.x(tick)"
          y1="34"
          :y2="layout.axisY"
          class="grid-line"
        />
        <line
          :x1="layout.x(tick)"
          :x2="layout.x(tick)"
          :y1="layout.axisY"
          :y2="layout.axisY + 5"
          class="tick"
        />
        <text
          :x="layout.x(tick)"
          :y="layout.axisY + 22"
          text-anchor="middle"
        >{{ tick > 0 ? `+${tick}` : tick }}</text>
      </g>
      <g
        v-for="point in visiblePoints"
        :key="point.guide.id"
        :class="['guide-mark', `guide-mark--${guideState(point.guide)}`, { 'is-focused': focusedId === point.guide.id }]"
        :transform="`translate(${point.x}, ${point.y})`"
        :data-guide-id="point.guide.id"
      >
        <title>{{ label(point.guide) }}</title>
        <circle
          v-if="focusedId === point.guide.id"
          r="10"
          class="focus-ring"
        />
        <path
          v-if="guideState(point.guide) === 'selected'"
          d="M0,-6 L6,0 L0,6 L-6,0 Z"
        />
        <path
          v-else-if="(point.guide.specificity?.exact_additional_loci ?? 0) > 0"
          d="M-5,-5 L5,5 M-5,5 L5,-5"
          class="exact-mark"
        />
        <circle
          v-else
          r="5"
        />
        <foreignObject
          x="-12"
          y="-12"
          width="24"
          height="24"
        >
          <button
            class="mark-hit"
            :aria-label="label(point.guide)"
            :aria-pressed="focusedId === point.guide.id"
            @click="emit('select', point.guide)"
          />
        </foreignObject>
      </g>
      <text
        v-if="!visiblePoints.length"
        :x="plotWidth / 2"
        :y="layout.axisY / 2"
        text-anchor="middle"
        class="plot-empty"
      >{{ t('guideEvidence.empty') }}</text>
    </svg>
    <div class="plot-key">
      <div class="plot-legend">
        <div
          v-if="bands.length"
          class="window-legend"
        >
          <span
            v-for="band in [...bands].reverse()"
            :key="band.key"
            :class="`window-band--${band.key}`"
          >
            <i aria-hidden="true" />{{ t(`guideEvidence.windows.${band.key}`) }} <code>{{ windows[band.key]?.join(' … ') }}</code>
          </span>
        </div>
        <span
          v-if="hasExact"
          class="exact-legend"
        ><b aria-hidden="true">×</b>{{ t('guideEvidence.extraExact') }}</span>
      </div>
      <p class="axis-note">
        {{ t('guideEvidence.axisNote') }}
      </p>
    </div>
  </figure>
</template>

<style scoped>
.position-plot { container-type: inline-size; min-width: 0; margin: 0; padding: 0.625rem 1rem 1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); }
figcaption { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 0.35rem 1rem; font-size: 0.8rem; font-weight: 600; color: var(--text-strong); text-wrap: balance; }
.plot-count { color: var(--text-muted); font-size: 0.72rem; font-weight: 400; font-variant-numeric: tabular-nums; }
svg { display: block; width: 100%; overflow: visible; }
text { font: 11px var(--font-mono); fill: var(--text-muted); font-variant-numeric: tabular-nums; }
.tss-line { stroke: var(--text-muted); stroke-width: 1; stroke-dasharray: 4 4; }
.grid-line { stroke: var(--border-subtle); stroke-width: 0.5; shape-rendering: crispEdges; }
.tick { stroke: var(--border-subtle); stroke-width: 1; shape-rendering: crispEdges; }
.window-band--rescue { --band: var(--surface-canvas); }
.window-band--standard { --band: color-mix(in srgb, var(--evidence-passed, var(--accent)) 9%, var(--surface-raised)); }
.window-band--ideal { --band: color-mix(in srgb, var(--accent) 12%, var(--surface-raised)); }
.window-band rect { fill: var(--band); }
.guide-mark { fill: var(--text-soft); stroke: var(--text-soft); stroke-width: 1.5; }
.guide-mark--selected { fill: var(--accent); stroke: var(--accent); }
.guide-mark--passed { fill: var(--surface-raised); stroke: var(--evidence-passed, var(--accent)); stroke-width: 2; }
.guide-mark--unassessed { fill: var(--surface-raised); stroke: var(--text-muted); stroke-dasharray: 2 2; }
.exact-mark { fill: none; stroke: var(--evidence-exact, var(--text-strong)); stroke-width: 2; stroke-linecap: round; }
.guide-mark .focus-ring { fill: none; stroke: var(--text-strong); stroke-width: 1.5; stroke-dasharray: none; }
.mark-hit { display: block; width: 24px; height: 24px; padding: 0; border: 0; background: transparent; cursor: pointer; border-radius: 50%; }
.mark-hit:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.plot-key, .plot-legend, .window-legend { display: flex; align-items: center; flex-wrap: wrap; gap: 0.4rem 1rem; color: var(--text-muted); font-size: 0.7rem; }
.plot-key { align-items: baseline; justify-content: space-between; padding-top: 0.65rem; border-top: 1px solid var(--border-subtle); }
.plot-legend { flex: 0 1 auto; min-width: 0; }
.window-legend span, .exact-legend { display: inline-flex; align-items: center; gap: 0.35rem; }
.window-legend i { width: 12px; height: 10px; background: var(--band); border: 1px solid var(--border-subtle); border-radius: 2px; }
.window-legend code { font: 0.68rem var(--font-mono); font-variant-numeric: tabular-nums; }
.exact-legend b { color: var(--evidence-exact, var(--text-strong)); font-size: 1rem; line-height: 1; }
.plot-empty { font-family: var(--font-sans); fill: var(--text-muted); }
.axis-note { flex: 1 1 24rem; margin: 0 0 0 auto; font-size: 0.7rem; line-height: 1.5; color: var(--text-muted); text-align: end; text-wrap: pretty; }
@container (max-width: 760px) {
  .axis-note { flex-basis: 100%; margin-inline-start: 0; text-align: start; }
}
@media (max-width: 640px) {
  .position-plot { padding: 0.5rem 0.75rem 0.75rem; }
}
</style>
