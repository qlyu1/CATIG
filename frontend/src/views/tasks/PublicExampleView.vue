<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NAlert, NButton, NSpin, NTag } from 'naive-ui'
import TaskResultsPanel from '@/components/tasks/TaskResultsPanel.vue'
import { usePublicExample } from '@/composables/usePublicExample'

const route = useRoute()
const { t } = useI18n()
const taskId = computed(() => String(route.params.taskId ?? ''))
const example = usePublicExample(() => taskId.value)
</script>

<template>
  <section class="example-page page-width">
    <header class="example-heading">
      <div>
        <NTag
          size="small"
          type="success"
          :bordered="false"
        >
          {{ t('examples.public') }}
        </NTag>
        <h1>{{ example.data.value?.task.project_name ?? t('examples.title') }}</h1>
      </div>
      <RouterLink :to="{ name: 'help' }">
        {{ t('examples.back') }}
      </RouterLink>
    </header>
    <div
      v-if="example.loading.value"
      class="example-loading"
      role="status"
    >
      <NSpin /><span>{{ t('examples.loading') }}</span>
    </div>
    <NAlert
      v-else-if="example.error.value"
      type="warning"
      :bordered="false"
    >
      {{ t(example.error.value === 'EXAMPLE_NOT_FOUND' ? 'examples.unavailable' : 'examples.loadError') }}
      <NButton
        size="small"
        class="example-retry"
        @click="example.load"
      >
        {{ t('resultBrowser.retry') }}
      </NButton>
    </NAlert>
    <template v-else-if="example.data.value">
      <p class="example-note">
        {{ t('examples.note') }}
      </p>
      <TaskResultsPanel
        :key="taskId"
        :task="example.data.value.task"
        :result="example.data.value.result"
        :qc="example.data.value.qc"
        access-token=""
        public-example
        :downloading-archive="example.downloading.value"
        :archive-error-code="example.downloadError.value"
        @download-archive="example.downloadArchive"
      />
    </template>
  </section>
</template>

<style scoped>
.example-page { padding-block: 2rem; }
.example-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 1rem; }
.example-heading > div { min-width: 0; }
h1 { margin: 0.6rem 0 0; font-size: clamp(1.4rem, 2vw, 1.75rem); line-height: 1.4; overflow-wrap: anywhere; }
.example-heading a { color: var(--accent); font-size: 0.875rem; text-decoration: none; }
.example-note { margin: 1rem 0 1.5rem; color: var(--text-muted); font-size: 0.8125rem; }
.example-loading { display: flex; align-items: center; justify-content: center; gap: 0.75rem; min-height: 15rem; }
.example-retry { margin-inline-start: 1rem; }
</style>
