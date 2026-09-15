<script setup lang="ts">
import { Book2 } from '@vicons/tabler'
import { NButton, NIcon, NPopconfirm, NSelect, NTag } from 'naive-ui'
import { computed, ref, useId, type DeepReadonly } from 'vue'
import { useI18n } from 'vue-i18n'

import { DESIGN_EXAMPLES } from '@/constants/designExamples'
import type { Capabilities } from '@/services/capabilities'
import type { BusyAction } from '@/types/design'

const props = defineProps<{
  capabilities: DeepReadonly<Capabilities> | null
  busyAction: BusyAction
  hasDraftContent: boolean
}>()
const emit = defineEmits<{ load: [exampleId: string] }>()
const { t } = useI18n()
const helpId = useId()
const titleId = useId()
const selectedId = ref(DESIGN_EXAMPLES[0]!.id)
const selected = computed(() => DESIGN_EXAMPLES.find(example => example.id === selectedId.value)!)
const available = (id: string) => {
  const example = DESIGN_EXAMPLES.find(item => item.id === id)!
  return props.capabilities?.organisms.some(organism =>
    organism.species === example.experiment.species &&
    organism.assemblies.includes(example.experiment.assembly) &&
    organism.modes.includes(example.experiment.mode),
  ) ?? false
}
const options = computed(() => (['workflow', 'boundary'] as const).map(group => ({
  type: 'group' as const,
  label: t(`design.examples.${group}`),
  key: group,
  children: DESIGN_EXAMPLES.filter(example => example.group === group).map(example => ({
    label: t(`design.examples.items.${example.id}.title`), value: example.id,
    disabled: !available(example.id),
  })),
})))
const disabled = computed(() => props.busyAction !== null || !available(selectedId.value))
function load() {
  if (!disabled.value) emit('load', selectedId.value)
}
</script>

<template>
  <section
    class="example-picker"
    :aria-labelledby="titleId"
  >
    <header class="example-heading">
      <div class="example-title">
        <NIcon
          :component="Book2"
          :size="18"
          aria-hidden="true"
        />
        <h2 :id="titleId">
          {{ t('design.examples.title') }}
        </h2>
      </div>
      <span class="example-count">{{ t('design.examples.count', { count: DESIGN_EXAMPLES.length }) }}</span>
    </header>
    <div class="example-controls">
      <NSelect
        v-model:value="selectedId"
        filterable
        :options="options"
        :disabled="props.busyAction !== null"
        :aria-label="t('design.examples.select')"
        :aria-describedby="helpId"
      />
      <NPopconfirm
        v-if="props.hasDraftContent"
        :positive-text="t('design.experiment.exampleConfirmAction')"
        :negative-text="t('design.experiment.exampleKeepAction')"
        @positive-click="load"
      >
        <template #trigger>
          <NButton
            type="primary"
            secondary
            :disabled="disabled"
            :loading="props.busyAction === 'example'"
          >
            {{ t('design.experiment.exampleAction') }}
          </NButton>
        </template>
        {{ t('design.experiment.exampleConfirm') }}
      </NPopconfirm>
      <NButton
        v-else
        type="primary"
        secondary
        :disabled="disabled"
        :loading="props.busyAction === 'example'"
        @click="load"
      >
        {{ t('design.experiment.exampleAction') }}
      </NButton>
    </div>
    <div
      :id="helpId"
      class="example-detail"
      aria-live="polite"
    >
      <div class="example-meta">
        <span>{{ selected.experiment.species === 'human' ? 'Human' : 'Mouse' }} · {{ selected.experiment.assembly }} · {{ selected.experiment.mode }}</span>
        <NTag
          v-if="selected.group === 'boundary'"
          size="small"
          type="warning"
          :bordered="false"
        >
          {{ t('design.examples.expectedBlock') }}
        </NTag>
      </div>
      <p>{{ t(`design.examples.items.${selected.id}.description`) }}</p>
      <p class="example-hint">
        {{ available(selectedId) ? t('design.examples.hint') : t('design.examples.unavailable') }}
      </p>
    </div>
  </section>
</template>

<style scoped>
.example-picker { margin-bottom: 1.5rem; padding: 1rem 1.125rem; border: 1px solid color-mix(in srgb, var(--accent) 24%, var(--border-subtle)); border-radius: var(--radius-card); background: color-mix(in srgb, var(--accent-soft) 32%, var(--surface-raised)); }
.example-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem; margin-bottom: 0.875rem; }
.example-title { display: flex; align-items: center; gap: 0.5rem; color: var(--accent); }
.example-title h2 { margin: 0; color: var(--text-strong); font-size: 0.9375rem; font-weight: 600; line-height: 1.5; text-wrap: balance; }
.example-count { color: var(--text-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.example-controls { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0.75rem; align-items: start; }
.example-detail { margin-top: 0.75rem; color: var(--text-muted); font-size: 0.8125rem; }
.example-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 0.625rem; }
.example-detail p { margin: 0.5rem 0 0; line-height: 1.6; text-wrap: pretty; }
.example-hint { font-size: 0.75rem; }
@media (max-width: 540px) {
  .example-controls { grid-template-columns: minmax(0, 1fr); }
}
</style>
