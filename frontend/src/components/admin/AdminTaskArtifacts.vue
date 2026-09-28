<script setup lang="ts">
import { NButton, NEmpty } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import TaskFilePreviewModal from '@/components/tasks/TaskFilePreviewModal.vue'
import type { AdminArtifact } from '@/services/admin'
import {
  fileFormatLabel,
  fileFormatTone,
  formatFileSize,
  isArtifactPreviewable,
} from '@/utils/artifactPreview'

defineProps<{
  artifacts: AdminArtifact[]
  downloadingArtifactId: string | null
  previewArtifact: AdminArtifact | null
  previewContent: string
  previewLoading: boolean
  previewErrorCode: string | null
}>()

const emit = defineEmits<{
  download: [artifact: AdminArtifact]
  preview: [artifact: AdminArtifact]
  closePreview: []
}>()

const { t } = useI18n()
</script>

<template>
  <NEmpty
    v-if="artifacts.length === 0"
    class="admin-empty"
    :description="t('admin.taskDetail.noArtifacts')"
  />
  <div
    v-else
    class="artifact-list"
  >
    <article
      v-for="artifact in artifacts"
      :key="artifact.id"
    >
      <span
        :class="['artifact-format', `artifact-format--${fileFormatTone(artifact)}`]"
        aria-hidden="true"
      >
        {{ fileFormatLabel(artifact) }}
      </span>
      <div class="artifact-copy">
        <strong>{{ artifact.filename }}</strong>
        <span>{{ artifact.category }} · {{ artifact.media_type }} · {{ formatFileSize(artifact.size_bytes) }}</span>
      </div>
      <div class="artifact-actions">
        <NButton
          v-if="isArtifactPreviewable(artifact)"
          quaternary
          size="small"
          @click="emit('preview', artifact)"
        >
          {{ t('admin.taskDetail.preview') }}
        </NButton>
        <NButton
          secondary
          size="small"
          :loading="downloadingArtifactId === artifact.id"
          @click="emit('download', artifact)"
        >
          {{ t('admin.taskDetail.download') }}
        </NButton>
      </div>
    </article>
  </div>

  <TaskFilePreviewModal
    :artifact="previewArtifact"
    :content="previewContent"
    :loading="previewLoading"
    :error-code="previewErrorCode"
    :downloading-artifact-id="downloadingArtifactId"
    @close="emit('closePreview')"
    @retry="emit('preview', $event)"
    @download="emit('download', $event)"
  />
</template>

<style scoped>
.artifact-list article { display: grid; grid-template-columns: 2.25rem minmax(0, 1fr) auto; align-items: center; gap: 0.75rem; min-height: 3.8rem; padding: 0.65rem 1rem; border-bottom: 1px solid var(--border-subtle); }
.artifact-list article:last-child { border-bottom: 0; }
.artifact-format { --artifact-color: var(--text-muted); display: grid; place-items: center; width: 2.25rem; height: 2.25rem; border-radius: var(--radius-control); background: color-mix(in srgb, var(--artifact-color) 11%, var(--surface-canvas)); color: var(--artifact-color); font-family: var(--font-mono); font-size: 0.75rem; font-weight: 750; }
.artifact-format--json { --artifact-color: #a96f16; }
.artifact-format--csv { --artifact-color: #16806a; }
.artifact-format--tsv { --artifact-color: #3973a8; }
.artifact-format--text { --artifact-color: #607387; }
.artifact-copy { display: grid; gap: 0.2rem; min-width: 0; }
.artifact-copy strong { overflow: hidden; color: var(--text-strong); font-size: 0.75rem; text-overflow: ellipsis; white-space: nowrap; }
.artifact-copy span { color: var(--text-muted); font-family: var(--font-mono); font-size: 0.75rem; }
.artifact-actions { display: flex; gap: 0.35rem; }

@media (max-width: 620px) {
  .artifact-list article { grid-template-columns: 2.25rem minmax(0, 1fr); }
  .artifact-actions { grid-column: 2; justify-content: flex-end; }
}
</style>
