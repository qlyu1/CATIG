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
    :theme-overrides="{ padding: '0.65rem 0.85rem', iconSize: '18px', iconMargin: '0.7rem 0.65rem 0 0.85rem' }"
    class="gene-notices"
  >
    <ul class="notice-list">
      <li
        v-for="notice in notices"
        :key="notice.code"
      >
        <div class="notice-heading">
          <span class="notice-title">{{ notice.title }}</span>
          <p v-if="notice.description">
            {{ notice.description }}
          </p>
        </div>
        <code class="notice-code">{{ notice.code }}</code>
      </li>
    </ul>
  </NAlert>
</template>

<style scoped>
.gene-notices { font-size: 0.75rem; }
.notice-list { display: grid; gap: 0.55rem; list-style: none; margin: 0; padding: 0; }
.notice-list li { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0.3rem 1rem; }
.notice-heading { display: flex; flex: 1 1 24rem; flex-wrap: wrap; align-items: baseline; gap: 0.15rem 0.65rem; min-width: 0; }
.notice-title { color: var(--text-strong); font-weight: 500; line-height: 1.6; overflow-wrap: anywhere; }
.notice-code { max-width: 100%; color: var(--text-muted); font-size: 0.66rem; line-height: 1.5; overflow-wrap: anywhere; white-space: normal; }
.notice-list p { margin: 0; color: var(--text-muted); font-size: 0.72rem; line-height: 1.65; overflow-wrap: anywhere; }
</style>
