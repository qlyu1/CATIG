<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import { computed } from 'vue'
import { NButton, NCollapse, NCollapseItem, NFormItem, NInput, NInputNumber, NSelect, NTag } from 'naive-ui'

import DesignExamplePicker from '@/components/design/DesignExamplePicker.vue'
import type { Capabilities } from '@/services/capabilities'
import type { BusyAction, CrisprMode, ExperimentDraft, Species } from '@/types/design'

const props = defineProps<{
  model: DeepReadonly<ExperimentDraft>
  capabilities: DeepReadonly<Capabilities> | null
  ready: boolean
  busyAction: BusyAction
  hasDraftContent: boolean
}>()

const emit = defineEmits<{
  update: [patch: Partial<ExperimentDraft>]
  continue: []
  loadExample: [exampleId: string]
}>()

const speciesOptions = computed(() =>
  (props.capabilities?.organisms ?? []).map((organism) => ({
    label: organism.species === 'human' ? 'Human · Homo sapiens' : 'Mouse · Mus musculus',
    value: organism.species,
  })),
)
const selectedOrganism = computed(() =>
  props.capabilities?.organisms.find((organism) => organism.species === props.model.species),
)
const modeOptions = computed(() =>
  (selectedOrganism.value?.modes ?? []).map((mode) => ({ label: mode, value: mode })),
)
</script>

<template>
  <section class="step-panel">
    <header class="step-header step-header--with-action">
      <div>
        <div class="step-title-row">
          <span class="step-badge">{{ $t('design.stepLabel', { index: '01' }) }}</span>
          <h1>{{ $t('design.experiment.title') }}</h1>
        </div>
        <p>{{ $t('design.experiment.description') }}</p>
      </div>
    </header>

    <DesignExamplePicker
      :capabilities="props.capabilities"
      :busy-action="props.busyAction"
      :has-draft-content="props.hasDraftContent"
      @load="emit('loadExample', $event)"
    />

    <div class="form-grid">
      <NFormItem
        :label="$t('design.experiment.projectName')"
        class="form-grid__wide"
      >
        <NInput
          :value="props.model.projectName"
          :maxlength="120"
          :placeholder="$t('design.experiment.projectPlaceholder')"
          @update:value="emit('update', { projectName: $event })"
        />
      </NFormItem>

      <NFormItem :label="$t('design.experiment.species')">
        <NSelect
          :value="props.model.species"
          :options="speciesOptions"
          @update:value="emit('update', { species: $event as Species })"
        />
      </NFormItem>

      <NFormItem :label="$t('design.experiment.mode')">
        <NSelect
          :value="props.model.mode"
          :options="modeOptions"
          @update:value="emit('update', { mode: $event as CrisprMode })"
        />
      </NFormItem>
    </div>

    <div class="fixed-capability">
      <div>
        <span>{{ $t('design.experiment.fixedSystem') }}</span>
        <strong>SpCas9 · NGG</strong>
      </div>
      <NTag
        size="small"
        :bordered="false"
        type="success"
      >
        {{ props.model.assembly }}
      </NTag>
    </div>

    <NCollapse class="advanced-settings">
      <NCollapseItem
        :title="$t('design.experiment.advanced')"
        name="advanced"
      >
        <div class="advanced-grid">
          <NFormItem :label="$t('design.experiment.guidesPerGene')">
            <NInputNumber
              :value="props.model.guidesPerGene"
              :min="1"
              :max="props.capabilities?.limits.max_guides_per_gene ?? 20"
              @update:value="$event !== null && emit('update', { guidesPerGene: $event })"
            />
          </NFormItem>
          <div class="profile-readout">
            <span>{{ $t('design.experiment.algorithmProfile') }}</span>
            <code>vivo-sgrna-v2 · {{ props.capabilities?.algorithm_profiles[0]?.version ?? '—' }}</code>
          </div>
        </div>
      </NCollapseItem>
    </NCollapse>

    <footer class="step-actions">
      <span>{{ $t('design.experiment.requirement') }}</span>
      <NButton
        type="primary"
        size="large"
        :disabled="!props.ready"
        @click="emit('continue')"
      >
        {{ $t('design.actions.continueTargets') }}
      </NButton>
    </footer>
  </section>
</template>

<style scoped src="./step-panel.css" />
