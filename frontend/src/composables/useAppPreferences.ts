import { watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { useAppStore } from '@/stores/app'

export function useAppPreferences() {
  const appStore = useAppStore()
  const { locale } = useI18n({ useScope: 'global' })

  watch(
    () => appStore.locale,
    (value) => {
      locale.value = value
      document.documentElement.lang = value
    },
    { immediate: true },
  )

  watch(
    () => appStore.isDark,
    (value) => document.documentElement.classList.toggle('dark', value),
    { immediate: true },
  )

  return appStore
}
