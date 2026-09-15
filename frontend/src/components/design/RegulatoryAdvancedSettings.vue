<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import { computed, useId } from 'vue'
import { NAlert, NCollapse, NCollapseItem, NFormItem, NInput, NSelect, NSwitch } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import type { ExpressionDataSource, StrategyDraft } from '@/types/design'

const props = defineProps<{
  model: DeepReadonly<StrategyDraft>
}>()

const emit = defineEmits<{
  update: [patch: Partial<StrategyDraft>]
}>()

const { t } = useI18n()
const fallbackHelpId = useId()
const dataSourceOptions = computed<Array<{ label: string; value: ExpressionDataSource }>>(() => [
  { label: t('design.strategy.dataSources.FANTOM5'), value: 'FANTOM5' },
  { label: t('design.strategy.dataSources.custom'), value: 'custom' },
])
</script>

<template>
  <NCollapse class="advanced-settings strategy-advanced-settings">
    <NCollapseItem
      :title="$t('design.strategy.advancedTitle')"
      name="expression-advanced"
    >
      <div class="advanced-settings__intro">
        <span>{{ $t('design.strategy.advancedDescription') }}</span>
      </div>

      <div class="advanced-grid strategy-advanced-grid">
        <NFormItem :label="$t('design.strategy.dataSource')">
          <NSelect
            :value="props.model.dataSource"
            :options="dataSourceOptions"
            @update:value="emit('update', { dataSource: $event as ExpressionDataSource })"
          />
        </NFormItem>

        <div
          v-if="props.model.tssPolicy !== 'user_defined_tss'"
          class="switch-field"
        >
          <div>
            <strong>{{ t('tss.allowFallback') }}</strong>
            <span :id="fallbackHelpId">{{ t('tss.fallbackHelp') }}</span>
          </div>
          <NSwitch
            :value="props.model.allowTssFallback"
            :aria-label="t('tss.allowFallback')"
            :aria-describedby="fallbackHelpId"
            @update:value="emit('update', { allowTssFallback: $event })"
          />
        </div>

        <div class="switch-field">
          <div>
            <strong>{{ $t('design.strategy.includeAlternativeTss') }}</strong>
            <span>{{ $t('design.strategy.includeAlternativeTssHelp') }}</span>
          </div>
          <NSwitch
            :value="props.model.includeAlternativeTss"
            @update:value="emit('update', { includeAlternativeTss: $event })"
          />
        </div>

        <NFormItem
          :label="$t('design.strategy.matchedSampleIds')"
          class="form-grid__wide"
        >
          <NInput
            :value="props.model.matchedSampleIds"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 5 }"
            :placeholder="$t('design.strategy.matchedSampleIdsPlaceholder')"
            @update:value="emit('update', { matchedSampleIds: $event })"
          />
          <small class="advanced-field-help">{{ $t('design.strategy.matchedSampleIdsHelp') }}</small>
        </NFormItem>

        <NFormItem
          v-if="props.model.tssPolicy === 'user_defined_tss'"
          :label="$t('design.strategy.customTssBed')"
          class="form-grid__wide"
        >
          <NInput
            :value="props.model.customTssBed"
            type="textarea"
            :autosize="{ minRows: 3, maxRows: 8 }"
            :placeholder="$t('design.strategy.customTssBedPlaceholder')"
            @update:value="emit('update', { customTssBed: $event })"
          />
          <small class="advanced-field-help">{{ $t('design.strategy.customTssBedHelp') }}</small>
        </NFormItem>
      </div>

      <NAlert
        v-if="props.model.tssPolicy === 'user_defined_tss'"
        type="warning"
        :bordered="false"
        class="advanced-warning"
      >
        {{ $t('design.strategy.customTssBedWarning') }}
      </NAlert>
    </NCollapseItem>
  </NCollapse>
</template>

<style scoped src="./step-panel.css" />

<style scoped>
.form-grid__wide {
  grid-column: 1 / -1;
}

.strategy-advanced-settings {
  margin-top: 0.9rem;
}

.advanced-settings__intro {
  margin: -0.1rem 0 1rem;
  color: var(--text-soft);
  font-size: 0.72rem;
  line-height: 1.5;
}

.strategy-advanced-grid {
  align-items: start;
}

/* NFormItem renders its default slot as a flex row. Keep the field help
 * beneath the control so long BED/sample guidance never competes for width. */
.strategy-advanced-grid :deep(.n-form-item-blank) {
  display: block;
}

.strategy-advanced-grid :deep(.n-input),
.strategy-advanced-grid :deep(.n-base-selection) {
  width: 100%;
}

.advanced-field-help {
  display: block;
  margin-top: 0.4rem;
  color: var(--text-soft);
  font-size: 0.68rem;
  line-height: 1.45;
}

.advanced-warning {
  margin-top: 0.75rem;
}
</style>
