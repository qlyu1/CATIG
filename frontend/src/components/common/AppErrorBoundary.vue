<script setup lang="ts">
import { NButton, NResult } from 'naive-ui'
import { onErrorCaptured, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const capturedError = shallowRef<Error | null>(null)

onErrorCaptured((error) => {
  console.error('[AppErrorBoundary] Unhandled view error', error)
  capturedError.value = error
  return false
})

function reloadApplication(): void {
  window.location.reload()
}
</script>

<template>
  <div
    v-if="capturedError"
    class="error-boundary page-width"
    role="alert"
  >
    <NResult
      status="error"
      :title="t('common.unexpectedError')"
      :description="t('common.unexpectedErrorDescription')"
    >
      <template #footer>
        <NButton
          type="primary"
          @click="reloadApplication"
        >
          {{ t('common.reload') }}
        </NButton>
      </template>
    </NResult>
  </div>
  <slot v-else />
</template>

<style scoped>
.error-boundary {
  display: grid;
  place-items: center;
  min-height: 70vh;
}
</style>
