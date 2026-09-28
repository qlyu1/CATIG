<script setup lang="ts">
import { NAlert, NButton, NPopconfirm, NTag, useMessage } from 'naive-ui'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminStatePanel from '@/components/admin/AdminStatePanel.vue'
import AdminStatusTag from '@/components/admin/AdminStatusTag.vue'
import AdminTaskArtifacts from '@/components/admin/AdminTaskArtifacts.vue'
import AdminTaskDiagnostic from '@/components/admin/AdminTaskDiagnostic.vue'
import { useAdminApiError } from '@/composables/useAdminApiError'
import { useAdminFormatters } from '@/composables/useAdminFormatters'
import {
  cancelAdminTask,
  downloadAdminArtifact,
  getAdminTask,
  retryAdminTask,
  type AdminArtifact,
  type AdminTaskDetail,
} from '@/services/admin'
import { formatArtifactPreview } from '@/utils/artifactPreview'
import { algorithmLabel, referenceLabel } from '@/utils/versionLabels'

const { t } = useI18n()
const route = useRoute()
const message = useMessage()
const { capture } = useAdminApiError()
const { formatDate } = useAdminFormatters()
const detail = ref<AdminTaskDetail | null>(null)
const loading = ref(true)
const errorCode = ref<string | null>(null)
const cancelling = ref(false)
const retrying = ref(false)
const downloadingArtifactId = ref<string | null>(null)
const previewArtifact = ref<AdminArtifact | null>(null)
const previewContent = ref('')
const previewLoading = ref(false)
const previewErrorCode = ref<string | null>(null)

const taskId = computed(() => String(route.params.taskId))
const cancellable = computed(
  () => detail.value?.task.status === 'queued' || detail.value?.task.status === 'running',
)
const retryable = computed(
  () => detail.value?.task.status === 'failed' || detail.value?.task.status === 'interrupted',
)
const specificationJson = computed(() => JSON.stringify(detail.value?.specification ?? {}, null, 2))

async function load(): Promise<void> {
  loading.value = true
  errorCode.value = null
  try {
    detail.value = await getAdminTask(taskId.value)
  } catch (error) {
    errorCode.value = await capture(error)
  } finally {
    loading.value = false
  }
}

async function cancelTask(): Promise<void> {
  if (!detail.value || !cancellable.value) return
  cancelling.value = true
  try {
    detail.value.task = await cancelAdminTask(taskId.value)
    message.success(t('admin.tasks.cancelledMessage'))
  } catch (error) {
    message.error(t('admin.common.actionError', { code: await capture(error) }))
  } finally {
    cancelling.value = false
  }
}

async function retryTask(): Promise<void> {
  if (!detail.value || !retryable.value) return
  retrying.value = true
  try {
    detail.value.task = await retryAdminTask(taskId.value)
    detail.value.error_message = null
    detail.value.diagnostic_log = null
    detail.value.diagnostic_log_truncated = false
    message.success(t('admin.tasks.retriedMessage'))
  } catch (error) {
    message.error(t('admin.common.actionError', { code: await capture(error) }))
  } finally {
    retrying.value = false
  }
}

async function getArtifactBlob(artifact: AdminArtifact): Promise<Blob | null> {
  try {
    return await downloadAdminArtifact(taskId.value, artifact.id)
  } catch (error) {
    const code = await capture(error)
    message.error(t('admin.common.actionError', { code }))
    return null
  }
}

async function downloadArtifact(artifact: AdminArtifact): Promise<void> {
  downloadingArtifactId.value = artifact.id
  const blob = await getArtifactBlob(artifact)
  if (blob) {
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = artifact.filename
    anchor.click()
    URL.revokeObjectURL(url)
  }
  downloadingArtifactId.value = null
}

async function preview(artifact: AdminArtifact): Promise<void> {
  previewArtifact.value = artifact
  previewContent.value = ''
  previewErrorCode.value = null
  previewLoading.value = true
  try {
    const blob = await downloadAdminArtifact(taskId.value, artifact.id)
    previewContent.value = formatArtifactPreview(await blob.text(), artifact.media_type)
  } catch (error) {
    previewErrorCode.value = await capture(error)
  } finally {
    previewLoading.value = false
  }
}

function closePreview(): void {
  previewArtifact.value = null
  previewContent.value = ''
  previewErrorCode.value = null
}

onMounted(load)
</script>

<template>
  <section class="admin-page">
    <AdminPageHeader
      :title="detail?.task.project_name || t('admin.taskDetail.title')"
      :description="taskId"
    >
      <template #actions>
        <NButton
          size="small"
          :loading="loading"
          @click="load"
        >
          {{ t('admin.common.refresh') }}
        </NButton>
        <RouterLink :to="{ name: 'admin-tasks' }">
          <NButton size="small">
            {{ t('admin.taskDetail.back') }}
          </NButton>
        </RouterLink>
        <NPopconfirm
          v-if="cancellable"
          :positive-text="t('admin.tasks.confirmCancel')"
          :negative-text="t('admin.common.keep')"
          @positive-click="cancelTask"
        >
          <template #trigger>
            <NButton
              size="small"
              type="error"
              secondary
              :loading="cancelling"
            >
              {{ t('admin.tasks.cancel') }}
            </NButton>
          </template>
          {{ t('admin.tasks.cancelPrompt', { name: detail?.task.project_name }) }}
        </NPopconfirm>
        <NPopconfirm
          v-if="retryable"
          :positive-text="t('admin.tasks.confirmRetry')"
          :negative-text="t('admin.common.keep')"
          @positive-click="retryTask"
        >
          <template #trigger>
            <NButton
              size="small"
              type="warning"
              secondary
              :loading="retrying"
            >
              {{ t('admin.tasks.retry') }}
            </NButton>
          </template>
          {{ t('admin.tasks.retryPrompt') }}
        </NPopconfirm>
      </template>
    </AdminPageHeader>

    <AdminStatePanel
      :loading="loading"
      :error-code="errorCode"
      @retry="load"
    >
      <template v-if="detail">
        <div class="task-detail-grid">
          <div class="task-detail-primary">
            <article class="admin-panel task-summary">
              <div class="task-summary__status">
                <AdminStatusTag :status="detail.task.status" />
                <span>{{ t('admin.taskDetail.attempt', { count: detail.task.attempt }) }}</span>
                <span v-if="detail.task.stage">{{ t(`task.stage.${detail.task.stage}`) }}</span>
              </div>
              <dl class="admin-definition-list">
                <div><dt>{{ t('admin.tasks.scope') }}</dt><dd>{{ detail.task.species }} · {{ detail.task.assembly }} · {{ detail.task.mode }}</dd></div>
                <div><dt>{{ t('admin.taskDetail.targets') }}</dt><dd>{{ detail.task.target_count }}</dd></div>
                <div>
                  <dt>{{ t('admin.taskDetail.algorithm') }}</dt><dd class="admin-code">
                    {{ algorithmLabel(detail.task.algorithm_profile_id) }} · {{ detail.task.algorithm_profile_version }}
                  </dd>
                </div>
                <div>
                  <dt>{{ t('admin.taskDetail.reference') }}</dt><dd class="admin-code">
                    {{ referenceLabel(detail.task.reference_release_id) }}
                  </dd>
                </div>
                <div><dt>{{ t('admin.taskDetail.created') }}</dt><dd>{{ formatDate(detail.task.created_at) }}</dd></div>
                <div><dt>{{ t('admin.tasks.updated') }}</dt><dd>{{ formatDate(detail.task.updated_at) }}</dd></div>
              </dl>
            </article>

            <NAlert
              v-if="detail.error_message || detail.task.error_code"
              type="error"
              :title="t('admin.taskDetail.diagnostic')"
            >
              <div class="diagnostic-copy">
                <p>{{ detail.error_message || t('admin.taskDetail.noErrorMessage') }}</p>
                <code v-if="detail.task.error_code">{{ detail.task.error_code }}</code>
                <code v-if="detail.task.diagnostic_id">{{ detail.task.diagnostic_id }}</code>
              </div>
            </NAlert>

            <AdminTaskDiagnostic
              v-if="retryable || detail.task.diagnostic_id || detail.diagnostic_log"
              :key="`${taskId}:${detail.task.diagnostic_id}`"
              :log="detail.diagnostic_log ?? null"
              :truncated="detail.diagnostic_log_truncated ?? false"
            />

            <article class="admin-panel">
              <header class="admin-panel__heading">
                <div>
                  <h2>{{ t('admin.taskDetail.artifacts') }}</h2>
                  <p>{{ t('admin.taskDetail.artifactsHelp') }}</p>
                </div>
                <NTag
                  size="small"
                  :bordered="false"
                >
                  {{ detail.artifacts.length }}
                </NTag>
              </header>
              <AdminTaskArtifacts
                :artifacts="detail.artifacts"
                :downloading-artifact-id="downloadingArtifactId"
                :preview-artifact="previewArtifact"
                :preview-content="previewContent"
                :preview-loading="previewLoading"
                :preview-error-code="previewErrorCode"
                @download="downloadArtifact"
                @preview="preview"
                @close-preview="closePreview"
              />
            </article>
          </div>

          <details class="admin-panel specification-panel">
            <summary>{{ t('admin.taskDetail.specification') }}</summary>
            <pre tabindex="0">{{ specificationJson }}</pre>
          </details>
        </div>
      </template>
    </AdminStatePanel>
  </section>
</template>

<style scoped>
.admin-page-header a { text-decoration: none; }
.task-detail-grid, .task-detail-primary { display: grid; gap: 1.25rem; min-width: 0; }
.task-summary { overflow: hidden; }
.task-summary__status { display: flex; align-items: center; gap: 0.75rem; padding: 1rem; border-bottom: 1px solid var(--border-subtle); color: var(--text-muted); font-size: 0.75rem; }
.diagnostic-copy { display: grid; gap: 0.35rem; }
.diagnostic-copy p { margin: 0; }
.diagnostic-copy code { font-size: 0.75rem; }
.specification-panel { overflow: hidden; }
.specification-panel summary { padding: 1rem 1.15rem; color: var(--text-strong); font-size: 0.8125rem; font-weight: 650; cursor: pointer; }
.specification-panel pre { max-height: 32rem; margin: 0; padding: 1rem; overflow: auto; border-top: 1px solid var(--border-subtle); background: var(--surface-canvas); color: var(--text-muted); font-family: var(--font-mono); font-size: 0.75rem; line-height: 1.6; }

@media (min-width: 1680px) {
  .task-detail-grid { grid-template-columns: minmax(0, 1fr) minmax(26rem, 0.48fr); align-items: start; gap: 1rem; }
  .task-detail-primary { gap: 1rem; }
  .specification-panel { position: sticky; top: 3rem; }
  .specification-panel pre { max-height: calc(100dvh - 11rem); }
}
</style>
