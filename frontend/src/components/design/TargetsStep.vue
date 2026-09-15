<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import { computed, ref } from 'vue'
import { NAlert, NButton, NIcon, NInput, NModal, NSpin, NUpload, NUploadDragger } from 'naive-ui'
import type { UploadFileInfo } from 'naive-ui'
import { Upload } from '@vicons/tabler'

import type { BusyAction, GeneResolveResponse } from '@/types/design'
import TargetResolutionTable from './TargetResolutionTable.vue'
import type { GeneResolveProgress } from '@/services/genes'
import { geneSelectionSummary } from '@/utils/geneResolution'

const props = defineProps<{
  targetText: string
  resolution: DeepReadonly<GeneResolveResponse> | null
  resolutionProgress?: DeepReadonly<GeneResolveProgress> | null
  inputCount: number
  ready: boolean
  hasUnsubmittedTargets?: boolean
  busyAction: BusyAction
  errorCode: string | null
  uploadedFile?: string | null
}>()

const emit = defineEmits<{
  updateText: [value: string]
  loadExampleGenes: []
  resolve: []
  upload: [file: File]
  cancel: []
  retry: []
  resume: []
  clear: []
  back: []
  continue: []
}>()

const importing = computed(() => props.busyAction === 'resolving')
const importError = ref<'format' | 'size' | null>(null)
const confirmClear = ref(false)
async function selectFile({ file }: { file: UploadFileInfo }): Promise<false> {
  if (!file.file || props.busyAction !== null) return false
  importError.value = null
  if (!/\.(csv|tsv|txt)$/i.test(file.file.name)) importError.value = 'format'
  else if (file.file.size > 2 * 1024 * 1024) importError.value = 'size'
  else emit('upload', file.file)
  return false
}

const resolvedCount = computed(
  () => props.resolution?.results.filter((item) => item.status === 'resolved').length ?? 0,
)
const total = computed(() => Math.max(props.inputCount, props.resolution?.results.length ?? 0))
const issuesCount = computed(() => props.resolution?.results.filter(row => !['resolved', 'pending', 'protein'].includes(row.status)).length ?? 0)
const selection = computed(() => geneSelectionSummary(props.resolution?.results ?? []))

</script>

<template>
  <section class="step-panel">
    <header class="step-header step-header--with-metric">
      <div>
        <div class="step-title-row">
          <span class="step-badge">{{ $t('design.stepLabel', { index: '02' }) }}</span>
          <h1>{{ $t('design.targets.title') }}</h1>
        </div>
        <p>{{ $t('design.targets.description') }}</p>
      </div>
      <div class="header-metric">
        <strong>{{ resolvedCount }}</strong>
        <span>/ {{ total }} {{ $t('design.targets.resolved') }}</span>
      </div>
    </header>

    <NAlert
      type="warning"
      :bordered="false"
      class="catalog-alert"
    >
      {{ $t('design.targets.catalogScope') }}
    </NAlert>

    <div class="target-entry-grid">
      <div class="target-entry-editor">
        <div class="target-input-heading">
          <label for="target-input">{{ $t('design.targets.inputLabel') }}</label>
        </div>
        <NInput
          id="target-input"
          class="target-list-input"
          clearable
          :value="props.targetText"
          type="textarea"
          :resizable="false"
          :disabled="props.busyAction !== null"
          :placeholder="$t('design.targets.placeholder')"
          @update:value="emit('updateText', $event)"
        />
        <div class="target-input-actions">
          <NButton
            size="small"
            secondary
            :disabled="props.busyAction !== null"
            @click="emit('loadExampleGenes')"
          >
            {{ $t('design.targets.loadExampleGenes') }}
          </NButton>
          <span class="target-input-count">{{ $t('design.targets.tableTotal', { count: total }) }}</span>
        </div>
      </div>
      <div class="target-entry-upload">
        <div class="target-input-heading">
          <span>{{ $t('design.targets.upload') }}</span>
        </div>
        <NUpload
          accept=".csv,.tsv,.txt"
          :default-upload="false"
          :show-file-list="false"
          :multiple="false"
          :disabled="importing || props.busyAction !== null"
          @before-upload="selectFile"
        >
          <NUploadDragger>
            <NSpin
              v-if="importing"
              :size="28"
            />
            <NIcon
              v-else
              :size="28"
              class="target-upload-icon"
              aria-hidden="true"
            >
              <Upload />
            </NIcon>
            <strong>{{ $t(importing ? 'design.targets.uploadReading' : 'design.targets.uploadDrop') }}</strong>
            <span class="target-upload-formats">{{ $t('design.targets.uploadFormats') }}</span>
            <p class="target-upload-help">
              {{ $t('design.targets.uploadHelp') }}
            </p>
            <NButton
              size="small"
              secondary
              :disabled="importing || props.busyAction !== null"
            >
              {{ $t('design.targets.uploadChoose') }}
            </NButton>
          </NUploadDragger>
        </NUpload>
        <NAlert
          v-if="importError"
          type="error"
          :bordered="false"
          role="alert"
        >
          {{ $t(`design.targets.uploadErrors.${importError}`) }}
        </NAlert>
        <p
          v-else-if="props.uploadedFile"
          class="target-upload-feedback"
          role="status"
        >
          {{ props.uploadedFile }}
        </p>
      </div>
    </div>
    <div class="input-meta">
      <span>{{ $t('design.targets.deduplicateNote') }}</span>
    </div>

    <NAlert
      v-if="props.errorCode"
      type="error"
      class="error-alert"
    >
      {{ $te(`design.targets.errors.${props.errorCode}`)
        ? $t(`design.targets.errors.${props.errorCode}`)
        : $t('design.errorWithCode', { code: props.errorCode }) }}
    </NAlert>

    <p
      v-if="props.busyAction === 'resolving' && props.resolutionProgress"
      class="input-meta"
      role="status"
      style="font-variant-numeric: tabular-nums"
    >
      {{ $t(`design.targets.progress.${props.resolutionProgress.phase}`, {
        completed: props.resolutionProgress.completed, total: props.resolutionProgress.total,
      }) }}
      <span>{{ $t('design.targets.summary', { resolved: resolvedCount, issues: issuesCount }) }}</span>
    </p>

    <TargetResolutionTable
      v-if="props.resolution"
      :results="props.resolution.results"
      :busy="importing"
      @retry="emit('retry')"
    />

    <NModal
      v-model:show="confirmClear"
      preset="dialog"
      :title="$t('design.targets.clear')"
      :content="$t('design.targets.clearConfirm')"
      :positive-text="$t('design.targets.clear')"
      :negative-text="$t('design.targets.keep')"
      @positive-click="emit('clear')"
    />

    <div
      v-if="props.resolution && !importing"
      class="input-meta"
      role="status"
    >
      <span>{{ $t('design.targets.selectionSummary', { count: selection.genes, excluded: selection.excluded }) }}</span>
      <span v-if="props.hasUnsubmittedTargets">{{ $t('design.targets.unsubmitted') }}</span>
      <span v-else-if="props.resolution.complete === false">{{ $t('design.targets.partialHelp') }}</span>
    </div>

    <footer class="step-actions step-actions--split">
      <NButton
        secondary
        size="large"
        @click="emit('back')"
      >
        {{ $t('design.actions.back') }}
      </NButton>
      <div>
        <NButton
          v-if="total > 0"
          :disabled="props.busyAction !== null"
          @click="confirmClear = true"
        >
          {{ $t('design.targets.clear') }}
        </NButton>
        <NButton
          v-if="importing"
          @click="emit('cancel')"
        >
          {{ $t('design.targets.cancel') }}
        </NButton>
        <NButton
          v-else-if="props.targetText.trim() || !props.resolution"
          :type="props.ready ? 'default' : 'primary'"
          :secondary="props.ready"
          size="large"
          :loading="props.busyAction === 'resolving'"
          :disabled="props.inputCount === 0 || importing || props.busyAction !== null"
          @click="emit('resolve')"
        >
          {{ $t('design.actions.resolveTargets') }}
        </NButton>
        <NButton
          v-if="!importing && selection.unfinished > 0"
          :disabled="props.busyAction !== null"
          @click="emit('resume')"
        >
          {{ $t('design.targets.resume') }} ({{ selection.unfinished }})
        </NButton>
        <NButton
          :type="props.ready ? 'primary' : 'default'"
          :secondary="!props.ready"
          size="large"
          :disabled="!props.ready || importing || props.busyAction !== null"
          @click="emit('continue')"
        >
          {{ $t(props.resolution?.complete === false ? 'design.targets.continuePartial' : 'design.actions.continueStrategy') }}
        </NButton>
      </div>
    </footer>
  </section>
</template>

<style scoped src="./step-panel.css" />
