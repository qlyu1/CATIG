<script setup lang="ts">
import { computed } from 'vue'
import { Archive } from '@vicons/tabler'
import { NAlert, NButton, NIcon } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import type { TaskArtifact } from '@/services/tasks'
import {
  fileFormatLabel,
  fileFormatTone,
  formatFileSize,
  isArtifactPreviewable,
} from '@/utils/artifactPreview'

import TaskFilePreviewModal from './TaskFilePreviewModal.vue'

const props = defineProps<{
  artifacts: TaskArtifact[]
  downloadingArtifactId: string | null
  downloadingArchive: boolean
  archiveErrorCode: string | null
  previewArtifact: TaskArtifact | null
  previewContent: string
  previewLoading: boolean
  previewErrorCode: string | null
}>()

const emit = defineEmits<{
  download: [artifact: TaskArtifact]
  downloadArchive: []
  preview: [artifact: TaskArtifact]
  closePreview: []
}>()

const { t, te } = useI18n()

const groups = computed(() =>
  [
    {
      id: 'primary',
      items: props.artifacts.filter((item) =>
        ['selected_library', 'result', 'qc_report', 'all_candidates'].includes(item.key),
      ),
    },
    {
      id: 'audit',
      items: props.artifacts.filter((item) =>
        ['crispritz_targets', 'shortlist_guides', 'crispritz_log'].includes(item.key),
      ),
    },
    {
      id: 'reproducibility',
      items: props.artifacts.filter((item) =>
        ['specification', 'reference_snapshot', 'run_manifest'].includes(item.key),
      ),
    },
  ].filter((group) => group.items.length > 0),
)

function description(artifact: TaskArtifact): string {
  const key = `task.results.files.items.${artifact.key}`
  return te(key) ? t(key) : artifact.media_type
}
</script>

<template>
  <div class="files-panel">
    <header>
      <div class="files-panel__heading">
        <span>{{ $t('task.results.files.eyebrow') }}</span>
        <h3>{{ $t('task.results.files.title') }}</h3>
        <p>{{ $t('task.results.files.description') }}</p>
      </div>
      <div class="files-panel__download">
        <span class="archive-format">ZIP</span>
        <NButton
          class="files-archive-download"
          type="primary"
          secondary
          :loading="props.downloadingArchive"
          :disabled="!props.artifacts.length || props.downloadingArchive"
          @click="emit('downloadArchive')"
        >
          <template #icon>
            <NIcon><Archive /></NIcon>
          </template>
          {{ $t(props.downloadingArchive ? 'task.results.preparingArchive' : 'task.results.downloadArchive') }}
        </NButton>
      </div>
    </header>
    <NAlert
      v-if="props.archiveErrorCode"
      class="archive-error"
      type="warning"
      :bordered="false"
    >
      {{ $t('task.results.archiveError', { code: props.archiveErrorCode }) }}
    </NAlert>

    <section
      v-for="group in groups"
      :key="group.id"
      class="file-group"
    >
      <div class="file-group__heading">
        <h4>{{ $t(`task.results.files.groups.${group.id}`) }}</h4>
        <span>{{ group.items.length }}</span>
      </div>
      <div class="file-list">
        <article
          v-for="artifact in group.items"
          :key="artifact.id"
        >
          <div class="file-identity">
            <span
              :class="['file-format', `file-format--${fileFormatTone(artifact)}`]"
              aria-hidden="true"
            >
              {{ fileFormatLabel(artifact) }}
            </span>
            <div class="file-copy">
              <div class="file-title">
                <strong>{{ artifact.filename }}</strong>
                <span>{{ artifact.media_type }}</span>
              </div>
              <p>{{ description(artifact) }}</p>
            </div>
          </div>
          <div class="file-action">
            <span>{{ formatFileSize(artifact.size_bytes) }}</span>
            <NButton
              v-if="isArtifactPreviewable(artifact)"
              quaternary
              size="small"
              @click="emit('preview', artifact)"
            >
              {{ $t('task.results.files.preview') }}
            </NButton>
            <NButton
              secondary
              size="small"
              :loading="props.downloadingArtifactId === artifact.id"
              :disabled="Boolean(props.downloadingArtifactId && props.downloadingArtifactId !== artifact.id)"
              @click="emit('download', artifact)"
            >
              {{ $t('task.results.files.download') }}
            </NButton>
          </div>
        </article>
      </div>
    </section>

    <TaskFilePreviewModal
      :artifact="props.previewArtifact"
      :content="props.previewContent"
      :loading="props.previewLoading"
      :error-code="props.previewErrorCode"
      :downloading-artifact-id="props.downloadingArtifactId"
      @close="emit('closePreview')"
      @retry="emit('preview', $event)"
      @download="emit('download', $event)"
    />
  </div>
</template>

<style scoped>
.files-panel { display: grid; gap: 1.5rem; }
.files-panel > header { display: flex; align-items: center; justify-content: space-between; gap: 1.5rem; }
.files-panel__heading { display: grid; gap: 0.25rem; min-width: 0; }
.files-panel__heading > span { color: var(--accent); font-size: 0.68rem; font-weight: 650; letter-spacing: 0.08em; text-transform: uppercase; }
.files-panel h3 { margin: 0; color: var(--text-strong); font-size: 1.15rem; text-wrap: balance; }
.files-panel__heading p { max-width: 34rem; margin: 0; color: var(--text-muted); font-size: 0.78rem; line-height: 1.55; }
.files-panel__download { display: flex; flex-shrink: 0; align-items: center; gap: 0.65rem; }
.archive-format { color: var(--text-muted); font-family: var(--font-mono); font-size: 0.7rem; }
.file-group { display: grid; gap: 0.5rem; }
.file-group__heading { display: flex; align-items: center; justify-content: space-between; }
.file-group__heading h4 { margin: 0; color: var(--text-strong); font-size: 0.8rem; }
.file-group__heading span { color: var(--text-soft); font-family: var(--font-mono); font-size: 0.68rem; font-variant-numeric: tabular-nums; }
.file-list { overflow: hidden; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-canvas); }
.file-list article { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 1rem; align-items: center; min-height: 4.25rem; padding: 0.7rem 0.85rem; border-bottom: 1px solid var(--border-subtle); }
.file-list article:last-child { border-bottom: 0; }
.file-identity { display: grid; grid-template-columns: 2.3rem minmax(0, 1fr); gap: 0.75rem; align-items: center; min-width: 0; }
.file-format { --file-format-color: var(--text-soft); display: grid; place-items: center; width: 2.3rem; height: 2.3rem; border: 1px solid color-mix(in srgb, var(--file-format-color) 16%, transparent); border-radius: calc(var(--radius-card) - 3px); background: color-mix(in srgb, var(--file-format-color) 10%, var(--surface-canvas)); color: var(--file-format-color); font-family: var(--font-mono); font-size: 0.6rem; font-weight: 700; }
.file-format--json { --file-format-color: #a96f16; }
.file-format--csv { --file-format-color: #16806a; }
.file-format--tsv { --file-format-color: #3973a8; }
.file-format--text { --file-format-color: #607387; }
.file-copy { display: grid; gap: 0.18rem; min-width: 0; }
.file-title { display: flex; align-items: baseline; gap: 0.65rem; min-width: 0; }
.file-title strong { min-width: 0; overflow: hidden; color: var(--text-strong); font-size: 0.8rem; text-overflow: ellipsis; white-space: nowrap; }
.file-title span { flex: 0 0 auto; color: var(--text-soft); font-family: var(--font-mono); font-size: 0.62rem; }
.file-copy p { margin: 0; overflow: hidden; color: var(--text-muted); font-size: 0.7rem; line-height: 1.4; text-overflow: ellipsis; white-space: nowrap; }
.file-action { display: flex; align-items: center; gap: 0.35rem; flex: 0 0 auto; }
.file-action > span { min-width: 4.5rem; color: var(--text-soft); font-family: var(--font-mono); font-size: 0.66rem; font-variant-numeric: tabular-nums; text-align: end; white-space: nowrap; }

@media (max-width: 640px) {
  .files-panel > header { align-items: flex-start; flex-direction: column; gap: 0.5rem; }
  .files-panel__download { align-self: flex-end; }
  .file-list article { grid-template-columns: 1fr; gap: 0.55rem; }
  .file-title { align-items: flex-start; flex-direction: column; gap: 0.12rem; }
  .file-copy p { white-space: normal; }
  .file-action { justify-content: flex-end; }
  .file-action > span { margin-right: auto; text-align: start; }
}
</style>
