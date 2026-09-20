<script setup lang="ts">
import { NAlert, NButton, NInputNumber, NTag, NTimePicker } from 'naive-ui'
import { computed, reactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { RuntimeSetting } from '@/services/admin'

const props = defineProps<{
  items: RuntimeSetting[]
  saving: boolean
}>()

const emit = defineEmits<{
  save: [values: Record<string, number>]
}>()

const { t } = useI18n()
const draft = reactive<Record<string, number | null>>({})

watch(
  () => props.items,
  (items) => {
    for (const item of items) draft[item.key] = item.configured
  },
  { immediate: true },
)

const changes = computed(() => {
  const values: Record<string, number> = {}
  for (const item of props.items) {
    const value = draft[item.key]
    if (value !== null && value !== undefined && value !== item.configured) {
      values[item.key] = value
    }
  }
  return values
})
const hasChanges = computed(() => Object.keys(changes.value).length > 0)

function reset(): void {
  for (const item of props.items) draft[item.key] = item.configured
}

function displayValue(item: RuntimeSetting, value: number): string {
  if (item.key !== 'task_cleanup_minute_of_day') return String(value)
  return `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`
}

function updateCleanupTime(value: string | null): void {
  if (!value) return
  const [hour, minute] = value.split(':').map(Number)
  if (hour !== undefined && minute !== undefined) draft.task_cleanup_minute_of_day = hour * 60 + minute
}
</script>

<template>
  <form
    class="settings-form"
    @submit.prevent="emit('save', changes)"
  >
    <NAlert
      type="info"
      :title="t('admin.settings.restartTitle')"
    >
      {{ t('admin.settings.restartDescription') }}
    </NAlert>

    <div class="settings-list">
      <article
        v-for="item in items"
        :key="item.key"
      >
        <div class="setting-copy">
          <div>
            <h2>{{ t(`admin.settings.items.${item.key}.title`) }}</h2>
            <NTag
              size="small"
              :bordered="false"
            >
              {{ item.source === 'database' ? t('admin.settings.database') : t('admin.settings.environmentDefault') }}
            </NTag>
          </div>
          <p>{{ t(`admin.settings.items.${item.key}.description`) }}</p>
        </div>
        <label
          v-if="item.key === 'task_cleanup_minute_of_day'"
          class="cleanup-time"
        >
          <span class="input-label">{{ t(`admin.settings.items.${item.key}.title`) }}</span>
          <NTimePicker
            :formatted-value="displayValue(item, draft[item.key] ?? item.configured)"
            format="HH:mm"
            value-format="HH:mm"
            :clearable="false"
            :disabled="saving"
            @update:formatted-value="updateCleanupTime"
          />
        </label>
        <NInputNumber
          v-else
          :value="draft[item.key] ?? null"
          :min="item.minimum"
          :max="item.safe_limit"
          :step="1"
          :aria-label="t(`admin.settings.items.${item.key}.title`)"
          @update:value="draft[item.key] = $event"
        />
        <dl>
          <div><dt>{{ t('admin.settings.configured') }}</dt><dd>{{ displayValue(item, item.configured) }}</dd></div>
          <div><dt>{{ t('admin.settings.effective') }}</dt><dd>{{ displayValue(item, item.effective) }}</dd></div>
          <div><dt>{{ t('admin.settings.allowedRange') }}</dt><dd>{{ displayValue(item, item.minimum) }}–{{ displayValue(item, item.safe_limit) }}</dd></div>
        </dl>
      </article>
    </div>

    <footer>
      <span>{{ hasChanges ? t('admin.settings.unsavedChanges') : t('admin.settings.noChanges') }}</span>
      <div>
        <NButton
          :disabled="!hasChanges || saving"
          @click="reset"
        >
          {{ t('admin.common.reset') }}
        </NButton>
        <NButton
          attr-type="submit"
          type="primary"
          :loading="saving"
          :disabled="!hasChanges"
        >
          {{ t('admin.settings.save') }}
        </NButton>
      </div>
    </footer>
  </form>
</template>

<style scoped>
.settings-form { display: grid; gap: 0.8rem; }
.cleanup-time { min-width: 0; }
.input-label { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; border: 0; }
.settings-list { overflow: hidden; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); }
.settings-list article { display: grid; grid-template-columns: minmax(15rem, 1fr) 10rem minmax(15rem, 0.9fr); align-items: center; gap: 1.25rem; padding: 1rem 1.15rem; border-bottom: 1px solid var(--border-subtle); }
.settings-list article:last-child { border-bottom: 0; }
.setting-copy > div { display: flex; align-items: center; gap: 0.6rem; }
.setting-copy h2 { margin: 0; color: var(--text-strong); font-size: 0.8rem; font-weight: 650; }
.setting-copy p { margin: 0.3rem 0 0; color: var(--text-muted); font-size: 0.7rem; line-height: 1.5; }
.settings-list dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.5rem; margin: 0; }
.settings-list dl div { display: grid; gap: 0.2rem; }
.settings-list dt { color: var(--text-soft); font-size: 0.58rem; text-transform: uppercase; }
.settings-list dd { margin: 0; color: var(--text-strong); font-family: var(--font-mono); font-size: 0.7rem; }
.settings-form footer { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding-top: 0.3rem; }
.settings-form footer > span { color: var(--text-soft); font-size: 0.68rem; }
.settings-form footer > div { display: flex; gap: 0.55rem; }

@media (max-width: 980px) {
  .settings-list article { grid-template-columns: minmax(0, 1fr) 9rem; }
  .settings-list dl { grid-column: 1 / -1; }
}

@media (max-width: 560px) {
  .settings-list article { grid-template-columns: 1fr; }
  .settings-list dl { grid-column: auto; }
  .settings-form footer { align-items: stretch; flex-direction: column; }
  .settings-form footer > div { justify-content: flex-end; }
}

@media (min-width: 1680px) {
  .settings-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; overflow: visible; border: 0; background: transparent; }
  .settings-list article { grid-template-columns: 1fr; align-content: start; gap: 1rem; min-height: 15.5rem; padding: 1.15rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); }
  .settings-list article:last-child { border-bottom: 1px solid var(--border-subtle); }
  .settings-list :deep(.n-input-number) { width: 100%; }
  .settings-list dl { grid-column: auto; padding-top: 0.85rem; border-top: 1px solid var(--border-subtle); }
  .settings-form footer { padding-top: 0.45rem; }
}
</style>
