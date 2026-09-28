<script setup lang="ts">
import { NButton } from 'naive-ui'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { copyText } from '@/utils/clipboard'

const props = defineProps<{ log: string | null; truncated: boolean }>()
const { t } = useI18n()
const copied = ref(false)
const copyFailed = ref(false)
watch(() => props.log, () => { copied.value = false; copyFailed.value = false })
async function copy() {
  const log = props.log
  if (!log) return
  const success = await copyText(log).catch(() => false)
  if (props.log !== log) return
  copied.value = success
  copyFailed.value = !success
}
</script>

<template>
  <article class="admin-panel diagnostic-panel">
    <header class="admin-panel__heading">
      <h2>{{ t('admin.taskDetail.errorLog') }}</h2>
      <NButton
        size="small"
        :disabled="!log"
        @click="copy"
      >
        {{ t(copied ? 'publicPages.copied' : 'admin.taskDetail.copyLog') }}
      </NButton>
    </header>
    <p
      v-if="!log"
      class="diagnostic-note"
      role="status"
    >
      {{ t('admin.taskDetail.logUnavailable') }}
    </p>
    <template v-else>
      <pre
        class="diagnostic-log"
        tabindex="0"
        role="region"
        :aria-label="t('admin.taskDetail.errorLog')"
      >{{ log }}</pre>
      <p
        v-if="truncated || copyFailed"
        class="diagnostic-note"
        role="status"
      >
        {{ t(copyFailed ? 'admin.taskDetail.copyLogFailed' : 'admin.taskDetail.logTruncated') }}
      </p>
    </template>
  </article>
</template>

<style scoped>
.diagnostic-panel { min-width: 0; }
.admin-panel__heading { align-items: center; }
.diagnostic-log { max-height: 28rem; margin: 0; padding: 1rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--text-strong); background: var(--surface-canvas); font: 0.75rem/1.7 var(--font-mono); border-radius: 0 0 var(--radius-card) var(--radius-card); }
.diagnostic-log:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.diagnostic-note { margin: 0; padding: 1rem; color: var(--text-muted); font-size: var(--font-size-caption); line-height: 1.7; }
</style>
