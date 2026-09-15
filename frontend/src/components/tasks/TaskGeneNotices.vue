<script setup lang="ts">
import { computed } from 'vue'
import { NAlert } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import type { GeneDesignResult } from '@/services/tasks'

const props = defineProps<{ gene: GeneDesignResult }>()
const { t, te } = useI18n()
const notices = computed(() => {
  const items: { code: string; title: string; description: string | undefined }[] = []
  const failure = props.gene.failure_code
  if (failure) {
    const titleKey = [`resultBrowser.reasons.${failure}`, `design.strategy.findings.${failure}.title`].find(key => te(key))
    const descriptionKey = `resultBrowser.noticeDescriptions.${failure}`
    items.push({
      code: failure,
      title: titleKey ? t(titleKey) : t('resultBrowser.reviewRequired'),
      description: te(descriptionKey) ? t(descriptionKey) : t('resultBrowser.reviewHelp'),
    })
  }
  const evidence = props.gene.target_evidence
  if (evidence.kind === 'tss' && evidence.fallback_reason) {
    const code = evidence.fallback_reason
    const key = `design.strategy.fallbackReasons.${code}`
    const hasFallback = evidence.selected_peaks.length > 0
    items.push({
      code,
      title: t(hasFallback ? 'tss.fallbackUsed' : 'tss.fallbackFailed', {
        reason: te(key) ? t(key) : t('resultBrowser.fantomUnavailable'),
      }),
      description: hasFallback ? t('tss.genericWarning') : undefined,
    })
  }
  return items
})
</script>

<template>
  <NAlert
    v-if="notices.length"
    type="warning"
    :bordered="false"
    :title="t('resultBrowser.noticesTitle')"
    class="gene-notices"
  >
    <ul class="notice-list">
      <li
        v-for="notice in notices"
        :key="notice.code"
      >
        <div class="notice-heading">
          <span class="notice-title">{{ notice.title }}</span>
          <code class="notice-code">{{ notice.code }}</code>
        </div>
        <p v-if="notice.description">
          {{ notice.description }}
        </p>
      </li>
    </ul>
  </NAlert>
</template>

<style scoped>
.gene-notices { font-size: 0.78rem; }
.gene-notices :deep(.n-alert__title) { font-size: 0.85rem; font-weight: 600; }
.notice-list { display: grid; gap: 0.7rem; list-style: none; margin: 0; padding: 0; }
.notice-heading { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.25rem 0.6rem; }
.notice-title { color: var(--text-strong); font-weight: 550; line-height: 1.6; overflow-wrap: anywhere; }
.notice-code { max-width: 100%; padding: 0.1rem 0.35rem; border-radius: var(--radius-control-small); background: color-mix(in srgb, var(--text-muted) 7%, transparent); color: var(--text-muted); font-size: 0.66rem; line-height: 1.5; overflow-wrap: anywhere; white-space: normal; }
.notice-list p { margin: 0.2rem 0 0; color: var(--text-muted); font-size: 0.75rem; line-height: 1.65; overflow-wrap: anywhere; }
</style>
