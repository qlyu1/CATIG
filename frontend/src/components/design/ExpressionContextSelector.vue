<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import { computed, toRef } from 'vue'
import { NButton, NFormItem, NSelect, NTag } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import { useExpressionContexts, type ExpressionContextFilter } from '@/composables/useExpressionContexts'
import type { Species, StrategyDraft } from '@/types/design'

const props = defineProps<{
  model: DeepReadonly<Pick<StrategyDraft, 'contextId' | 'contextLabel'>>
  species: Species
}>()

const emit = defineEmits<{
  update: [patch: Pick<StrategyDraft, 'contextId' | 'contextLabel'>]
}>()

const { t } = useI18n()
const contextSearch = useExpressionContexts(toRef(props, 'species'))

const contextOptions = computed(() => {
  const options = contextSearch.options.value
  const selected = contextSearch.items.value.find((item) => item.id === props.model.contextId)
  const fallback = selected
    ? { label: `${selected.name} · n=${selected.replicate_count}`, value: selected.id }
    : props.model.contextId
      ? { label: props.model.contextLabel || props.model.contextId, value: props.model.contextId }
      : null

  if (fallback && !options.some((item) => item.value === fallback.value)) return [fallback, ...options]
  return options
})

const groupOptions = computed(() =>
  (['all', 'tissue', 'primary_cell', 'cell_line', 'other'] as const).map((value) => ({
    value,
    label: t(`design.strategy.contextGroups.${value}`),
    count: contextSearch.counts.value[value],
  })),
)

function updateContext(contextId: string | null): void {
  if (!contextId) {
    emit('update', { contextId: '', contextLabel: '' })
    return
  }
  const option = contextSearch.items.value.find((item) => item.id === contextId)
  emit('update', {
    contextId,
    contextLabel: option?.name ?? contextOptions.value.find((item) => item.value === contextId)?.label ?? '',
  })
}

function selectGroup(group: ExpressionContextFilter): void {
  contextSearch.setGroup(group)
}
</script>

<template>
  <NFormItem
    :label="$t('design.strategy.context')"
    class="form-grid__wide context-field"
  >
    <NSelect
      :value="props.model.contextId || null"
      :options="contextOptions"
      :loading="contextSearch.loading.value"
      :placeholder="$t('design.strategy.contextPlaceholder')"
      filterable
      remote
      virtual-scroll
      clearable
      clear-filter-after-select
      @search="contextSearch.search"
      @update:value="updateContext"
    >
      <template #header>
        <div
          class="context-select-header"
          role="group"
          :aria-label="$t('design.strategy.contextGroupLabel')"
          @mousedown.stop
          @click.stop
        >
          <div class="context-select-header__title">
            <span>{{ $t('design.strategy.contextGroupLabel') }}</span>
            <NTag
              size="tiny"
              :bordered="false"
              type="info"
            >
              {{ contextSearch.counts.value.all }}
            </NTag>
          </div>
          <div
            class="context-group-switch"
            role="tablist"
            :aria-label="$t('design.strategy.contextGroupLabel')"
          >
            <NButton
              v-for="group in groupOptions"
              :key="group.value"
              size="tiny"
              :type="contextSearch.activeGroup.value === group.value ? 'primary' : 'tertiary'"
              :aria-selected="contextSearch.activeGroup.value === group.value"
              role="tab"
              @click="selectGroup(group.value)"
            >
              {{ group.label }}
              <span class="context-group-switch__count">{{ group.count }}</span>
            </NButton>
          </div>
        </div>
      </template>
      <template #empty>
        <div class="context-select-empty">
          <strong>{{ $t('design.strategy.contextEmptyTitle') }}</strong>
          <span>{{ $t('design.strategy.contextEmptyDescription') }}</span>
        </div>
      </template>
    </NSelect>
    <template #feedback>
      <small
        v-if="contextSearch.errorCode.value"
        class="field-error"
      >{{ $t('design.strategy.contextError', { code: contextSearch.errorCode.value }) }}</small>
      <small
        v-else
        class="context-field__help"
      >{{ $t('design.strategy.contextHelp', { count: contextSearch.counts.value.all }) }}</small>
    </template>
  </NFormItem>
</template>

<style scoped>
.form-grid__wide {
  grid-column: 1 / -1;
}

.context-field :deep(.n-form-item-blank) {
  display: block;
}

.context-select-header {
  display: grid;
  gap: 0.55rem;
  padding: 0.65rem 0.75rem 0.55rem;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--surface-raised);
}

.context-select-header__title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  color: var(--text-soft);
  font-size: 0.68rem;
  font-weight: 650;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.context-group-switch {
  display: flex;
  flex-wrap: wrap;
  gap: 0.3rem;
}

.context-group-switch__count {
  margin-left: 0.25rem;
  opacity: 0.68;
  font-family: var(--font-mono);
  font-size: 0.62rem;
}

.context-field__help {
  display: block;
  color: var(--text-soft);
  font-size: 0.7rem;
  line-height: 1.45;
}

.context-select-empty {
  display: grid;
  gap: 0.25rem;
  padding: 0.7rem 0.25rem;
}

.context-select-empty strong {
  color: var(--text-strong);
  font-size: 0.78rem;
}

.context-select-empty span {
  color: var(--text-soft);
  font-size: 0.7rem;
}
</style>
