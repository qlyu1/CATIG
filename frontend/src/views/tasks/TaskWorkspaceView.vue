<script setup lang="ts">
import { NAlert, NButton, NInput, NModal, NSpin } from 'naive-ui'
import { onMounted } from 'vue'
import { useI18n } from 'vue-i18n'

import TaskStatusPanel from '@/components/tasks/TaskStatusPanel.vue'
import TaskResultsPanel from '@/components/tasks/TaskResultsPanel.vue'
import { useTaskWorkspace } from '@/composables/useTaskWorkspace'

const { locale, t } = useI18n()
const workspace = useTaskWorkspace()

onMounted(() => workspace.initialize())

function selectAccessLink(event: FocusEvent): void {
  if (event.target instanceof HTMLInputElement) event.target.select()
}
</script>

<template>
  <div class="task-page page-width">
    <div
      v-if="workspace.loading.value"
      class="task-loading"
    >
      <NSpin size="large" />
      <p>{{ t('task.loading') }}</p>
    </div>

    <NAlert
      v-else-if="workspace.errorCode.value && !workspace.snapshot.value"
      type="error"
      class="task-error"
    >
      <h2>
        {{ workspace.accessLinkImportErrorCode.value ? t('task.accessLink.invalidTitle') : t('task.accessErrorTitle') }}
      </h2>
      <p>
        {{ workspace.accessLinkImportErrorCode.value
          ? t('task.accessLink.invalidDescription', { code: workspace.errorCode.value })
          : t('task.accessError', { code: workspace.errorCode.value }) }}
      </p>
    </NAlert>

    <template v-else-if="workspace.snapshot.value">
      <NAlert
        v-if="workspace.accessLinkImported.value"
        type="success"
        closable
        class="access-link-alert"
        @close="workspace.accessLinkImported.value = false"
      >
        {{ t('task.accessLink.imported') }}
      </NAlert>
      <NAlert
        v-if="workspace.accessLinkImportErrorCode.value"
        type="warning"
        closable
        class="access-link-alert"
        @close="workspace.accessLinkImportErrorCode.value = null"
      >
        {{ t('task.accessLink.importFailedLocalContinues', { code: workspace.accessLinkImportErrorCode.value }) }}
      </NAlert>
      <NAlert
        v-if="workspace.errorCode.value"
        type="warning"
        class="refresh-warning"
      >
        {{ t('task.refreshError', { code: workspace.errorCode.value }) }}
      </NAlert>
      <NAlert
        v-if="workspace.cancellationErrorCode.value"
        type="error"
        class="cancel-warning"
      >
        {{ t('task.cancel.error', { code: workspace.cancellationErrorCode.value }) }}
      </NAlert>
      <NAlert
        v-if="workspace.retryErrorCode.value"
        type="error"
        class="retry-warning"
      >
        {{ t('task.retry.error', { code: workspace.retryErrorCode.value }) }}
      </NAlert>
      <TaskStatusPanel
        :task="workspace.snapshot.value"
        :diagnostic="workspace.diagnostic.value"
        :diagnostic-loading="workspace.diagnosticLoading.value"
        :diagnostic-error-code="workspace.diagnosticErrorCode.value"
        :locale="locale"
        :refreshing="workspace.refreshing.value"
        :refresh-failed="Boolean(workspace.errorCode.value)"
        :cancellation-requesting="workspace.cancellationRequesting.value"
        :retry-requesting="workspace.retryRequesting.value"
        :access-link-copy-state="workspace.accessLinkCopyState.value"
        @refresh="workspace.refresh"
        @request-cancellation="workspace.requestCancellation"
        @request-retry="workspace.requestRetry"
        @copy-access-link="workspace.copyTaskAccessLink"
      />
      <NAlert
        v-if="workspace.resultsErrorCode.value"
        type="warning"
        class="results-warning"
      >
        {{ t('task.results.loadError', { code: workspace.resultsErrorCode.value }) }}
        <NButton
          text
          type="primary"
          @click="workspace.loadResults"
        >
          {{ t('task.results.retry') }}
        </NButton>
      </NAlert>
      <div
        v-if="workspace.resultsLoading.value"
        class="results-loading"
      >
        <NSpin />
        <span>{{ t('task.results.loading') }}</span>
      </div>
      <TaskResultsPanel
        v-else-if="workspace.result.value && workspace.qc.value"
        :task="workspace.snapshot.value"
        :result="workspace.result.value"
        :qc="workspace.qc.value"
        :access-token="workspace.accessToken.value"
        :downloading-archive="workspace.downloadingArchive.value"
        :archive-error-code="workspace.archiveErrorCode.value"
        @download-archive="workspace.downloadArchive"
      />
    </template>

    <NModal
      :show="Boolean(workspace.manualAccessLink.value)"
      preset="card"
      :title="t('task.accessLink.manualTitle')"
      class="access-link-modal"
      :mask-closable="false"
      @update:show="(show) => { if (!show) workspace.closeManualAccessLink() }"
    >
      <p>{{ t('task.accessLink.manualDescription') }}</p>
      <NInput
        :value="workspace.manualAccessLink.value"
        readonly
        @focus="selectAccessLink"
      />
      <small>{{ t('task.accessLink.permissionHint') }}</small>
      <template #footer>
        <NButton @click="workspace.closeManualAccessLink">
          {{ t('common.close') }}
        </NButton>
      </template>
    </NModal>
  </div>
</template>

<style scoped>
.task-page { max-width: 92rem; padding-block: clamp(1.5rem, 4vw, 3rem); }
.task-loading { display: grid; place-items: center; min-height: 55vh; color: var(--text-muted); }
.task-error { max-width: 38rem; margin: 4rem auto; }
.task-error h2 { margin: 0 0 0.35rem; }
.task-error p { margin: 0 0 1rem; }
.task-error a { text-decoration: none; }
.access-link-alert { margin-bottom: 1rem; }
.access-link-modal { width: min(36rem, calc(100vw - 2rem)); }
.access-link-modal p { margin: 0 0 1rem; color: var(--text-muted); line-height: 1.6; }
.access-link-modal small { display: block; margin-top: 0.7rem; color: var(--text-soft); line-height: 1.5; }
.refresh-warning { margin-bottom: 1rem; }
.cancel-warning { margin-bottom: 1rem; }
.retry-warning { margin-bottom: 1rem; }
.results-warning { margin-top: 1rem; }
.results-loading { display: flex; align-items: center; justify-content: center; gap: 0.75rem; min-height: 12rem; margin-top: 1.25rem; border-radius: var(--radius-panel); background: var(--surface-raised); color: var(--text-muted); }
</style>
