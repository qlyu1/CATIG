<script setup lang="ts">
import { Check, Copy } from '@vicons/tabler'
import { useTimeoutFn } from '@vueuse/core'
import { NButton, NIcon, NInput } from 'naive-ui'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { EXAMPLE_GENES } from '@/constants/designExamples'
import type { Species } from '@/types/design'
import { copyText } from '@/utils/clipboard'

const { t } = useI18n()
const copying = ref<Species | null>(null)
const copied = ref<Species | null>(null)
const manual = ref<Species | null>(null)
const { start, stop } = useTimeoutFn(() => { copied.value = null }, 2500, { immediate: false })
const templates = (['human', 'mouse'] as const).map(species => ({
  species,
  href: `data:text/csv;charset=utf-8,${encodeURIComponent(`gene\n${EXAMPLE_GENES[species].join('\n')}\n`)}`,
}))

async function copyGenes(species: Species) {
  if (copying.value) return
  stop()
  copied.value = null
  manual.value = null
  copying.value = species
  const success = await copyText(EXAMPLE_GENES[species].join('\n')).catch(() => false)
  copying.value = null
  if (success) {
    copied.value = species
    start()
  } else {
    manual.value = species
  }
}
</script>

<template>
  <div class="template-downloads">
    <span class="template-title">{{ t('publicPages.templates') }}</span>
    <div
      v-for="item in templates"
      :key="item.species"
      class="template-item"
    >
      <a
        :href="item.href"
        :download="`vivo-sgrna-${item.species}-genes.csv`"
      >
        {{ t(`publicPages.${item.species}Template`) }} <span aria-hidden="true">↓</span>
      </a>
      <NButton
        size="small"
        quaternary
        :loading="copying === item.species"
        :disabled="copying !== null"
        :aria-label="t('publicPages.copyExample', { species: t(`home.scope.${item.species}`) })"
        :data-copy-species="item.species"
        @click="copyGenes(item.species)"
      >
        <template #icon>
          <NIcon :component="copied === item.species ? Check : Copy" />
        </template>
        <span aria-live="polite">{{ t(copied === item.species ? 'publicPages.copied' : 'publicPages.copy') }}</span>
      </NButton>
    </div>
    <div
      v-if="manual"
      class="template-manual"
    >
      <p role="status">
        {{ t('publicPages.manualCopy') }}
      </p>
      <NInput
        readonly
        type="textarea"
        :rows="5"
        :resizable="false"
        :value="EXAMPLE_GENES[manual].join('\n')"
        :aria-label="t('publicPages.copyExample', { species: t(`home.scope.${manual}`) })"
      />
    </div>
  </div>
</template>

<style scoped>
.template-downloads { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem 1rem; margin-bottom: 1.5rem; padding-bottom: 1.25rem; border-bottom: 1px solid var(--border-subtle); font-size: 0.8125rem; }
.template-title { flex: 1 1 auto; color: var(--text-muted); font-weight: 500; }
.template-item { display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem; min-width: 0; }
.template-item a { display: inline-flex; align-items: center; gap: 0.5rem; padding: 0.45rem 0.7rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-control); background: var(--surface-raised); color: var(--accent); text-decoration: none; }
.template-item a:hover { border-color: var(--accent); }
.template-manual { flex: 1 1 100%; min-width: 0; }
.template-manual p { margin: 0 0 0.65rem; color: var(--text-muted); line-height: 1.7; }
@media (max-width: 540px) { .template-title { flex-basis: 100%; } }
</style>
