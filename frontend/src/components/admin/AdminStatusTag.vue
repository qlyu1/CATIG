<script setup lang="ts">
import type { components } from '@/api/generated/contract'
import { NTag } from 'naive-ui'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

type TaskStatus = components['schemas']['TaskStatus']

const props = defineProps<{ status: TaskStatus }>()
const { t } = useI18n()

const type = computed<'default' | 'info' | 'success' | 'warning' | 'error'>(() => {
  if (props.status === 'completed') return 'success'
  if (props.status === 'failed' || props.status === 'cancelled') return 'error'
  if (props.status === 'cancelling' || props.status === 'interrupted') return 'warning'
  if (props.status === 'running') return 'info'
  return 'default'
})
</script>

<template>
  <NTag
    size="small"
    :type="type"
    :bordered="false"
  >
    {{ t(`task.status.${status}`) }}
  </NTag>
</template>
