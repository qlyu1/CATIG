<script setup lang="ts">
import { NAlert, NButton, NEmpty, NModal, NSkeleton } from 'naive-ui'

import type { TaskArtifact } from '@/services/tasks'
import { formatFileSize } from '@/utils/artifactPreview'

const props = defineProps<{
  artifact: TaskArtifact | null
  content: string
  loading: boolean
  errorCode: string | null
  downloadingArtifactId: string | null
}>()

const emit = defineEmits<{
  close: []
  retry: [artifact: TaskArtifact]
  download: [artifact: TaskArtifact]
}>()
</script>

<template>
  <NModal
    :show="Boolean(props.artifact)"
    preset="card"
    :title="props.artifact?.filename ?? ''"
    :style="{ width: 'min(60rem, calc(100vw - 2rem))' }"
    @update:show="(show) => { if (!show) emit('close') }"
  >
    <div
      v-if="props.artifact"
      class="preview-modal"
    >
      <div class="preview-metadata">
        <span>{{ props.artifact.media_type }}</span>
        <span>{{ formatFileSize(props.artifact.size_bytes) }}</span>
      </div>

      <div
        v-if="props.loading"
        class="preview-loading"
        :aria-label="$t('task.results.files.previewLoading')"
      >
        <NSkeleton
          v-for="line in 10"
          :key="line"
          text
          :width="line % 3 === 0 ? '72%' : '100%'"
        />
      </div>

      <NAlert
        v-else-if="props.errorCode"
        type="error"
        class="preview-error"
      >
        <p>{{ $t('task.results.files.previewError', { code: props.errorCode }) }}</p>
        <NButton
          size="small"
          @click="emit('retry', props.artifact)"
        >
          {{ $t('task.results.files.retryPreview') }}
        </NButton>
      </NAlert>

      <NEmpty
        v-else-if="!props.content"
        :description="$t('task.results.files.emptyPreview')"
        class="preview-empty"
      />

      <pre
        v-else
        class="preview-content"
        tabindex="0"
      >{{ props.content }}</pre>
    </div>

    <template #footer>
      <div class="preview-actions">
        <NButton
          v-if="props.artifact"
          secondary
          :loading="props.downloadingArtifactId === props.artifact.id"
          @click="emit('download', props.artifact)"
        >
          {{ $t('task.results.files.download') }}
        </NButton>
        <NButton
          type="primary"
          @click="emit('close')"
        >
          {{ $t('common.close') }}
        </NButton>
      </div>
    </template>
  </NModal>
</template>

<style scoped>
.preview-modal { display: grid; gap: 0.8rem; }
.preview-metadata { display: flex; flex-wrap: wrap; gap: 0.35rem 1rem; color: var(--text-soft); font-family: var(--font-mono); font-size: 0.68rem; font-variant-numeric: tabular-nums; }
.preview-loading { display: grid; gap: 0.7rem; min-height: 24rem; padding: 1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-canvas); }
.preview-error p { margin: 0 0 0.75rem; }
.preview-empty { min-height: 16rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-canvas); }
.preview-content { max-height: min(64vh, 42rem); margin: 0; padding: 1rem 1.1rem; overflow: auto; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-canvas); color: var(--text-strong); font-family: var(--font-mono); font-size: 0.72rem; font-variant-numeric: tabular-nums; line-height: 1.6; tab-size: 2; white-space: pre; }
.preview-content:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.preview-actions { display: flex; justify-content: flex-end; gap: 0.6rem; }
</style>
