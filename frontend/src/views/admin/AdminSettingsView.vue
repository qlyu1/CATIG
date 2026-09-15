<script setup lang="ts">
import { useMessage } from 'naive-ui'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminSettingsForm from '@/components/admin/AdminSettingsForm.vue'
import AdminStatePanel from '@/components/admin/AdminStatePanel.vue'
import { useAdminApiError } from '@/composables/useAdminApiError'
import {
  getRuntimeSettings,
  updateRuntimeSettings,
  type RuntimeSetting,
} from '@/services/admin'

const { t } = useI18n()
const message = useMessage()
const { capture } = useAdminApiError()
const items = ref<RuntimeSetting[]>([])
const loading = ref(true)
const saving = ref(false)
const errorCode = ref<string | null>(null)

async function load(): Promise<void> {
  loading.value = true
  errorCode.value = null
  try {
    const runtime = await getRuntimeSettings()
    items.value = runtime.items
  } catch (error) {
    errorCode.value = await capture(error)
  } finally {
    loading.value = false
  }
}

async function save(values: Record<string, number>): Promise<void> {
  saving.value = true
  try {
    items.value = (await updateRuntimeSettings(values)).items
    message.success(t('admin.settings.saved'))
  } catch (error) {
    message.error(t('admin.common.actionError', { code: await capture(error) }))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="admin-page">
    <AdminPageHeader
      :eyebrow="t('admin.settings.eyebrow')"
      :title="t('admin.settings.title')"
      :description="t('admin.settings.description')"
    />
    <AdminStatePanel
      :loading="loading"
      :error-code="errorCode"
      @retry="load"
    >
      <AdminSettingsForm
        :items="items"
        :saving="saving"
        @save="save"
      />
    </AdminStatePanel>
  </section>
</template>
