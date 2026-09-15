<script setup lang="ts">
import { NAlert, NButton, NEmpty, NSpin } from 'naive-ui'
import { useI18n } from 'vue-i18n'

defineProps<{
  loading?: boolean
  errorCode?: string | null
  empty?: boolean
  emptyDescription?: string
}>()

const emit = defineEmits<{
  retry: []
}>()

const { t } = useI18n()
</script>

<template>
  <div
    v-if="loading"
    class="admin-state"
    role="status"
  >
    <NSpin size="medium" />
    <span>{{ t('admin.common.loading') }}</span>
  </div>
  <NAlert
    v-else-if="errorCode"
    type="error"
    :title="t('admin.common.loadError')"
  >
    <div class="admin-state__error">
      <span>{{ t('admin.common.errorCode', { code: errorCode }) }}</span>
      <NButton
        size="small"
        @click="emit('retry')"
      >
        {{ t('admin.common.retry') }}
      </NButton>
    </div>
  </NAlert>
  <NEmpty
    v-else-if="empty"
    class="admin-empty"
    :description="emptyDescription || t('admin.common.empty')"
  />
  <slot v-else />
</template>

<style scoped>
.admin-state { display: grid; place-items: center; align-content: center; gap: 0.8rem; min-height: 13rem; color: var(--text-muted); font-size: 0.78rem; }
.admin-state__error { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
</style>
