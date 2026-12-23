import { usePreferredDark, useStorage } from '@vueuse/core'
import { defineStore } from 'pinia'
import { computed } from 'vue'

export type SupportedLocale = 'zh-CN' | 'en-US'
export type ThemePreference = 'light' | 'dark' | 'system'

export const useAppStore = defineStore('app', () => {
  const preferredDark = usePreferredDark()
  const locale = useStorage<SupportedLocale>('vivo-sgrna:locale', 'en-US')
  const themePreference = useStorage<ThemePreference>('vivo-sgrna:theme', 'system')

  const isDark = computed(
    () => themePreference.value === 'dark' || (themePreference.value === 'system' && preferredDark.value),
  )

  function toggleLocale(): void {
    locale.value = locale.value === 'zh-CN' ? 'en-US' : 'zh-CN'
  }

  function toggleTheme(): void {
    themePreference.value = isDark.value ? 'light' : 'dark'
  }

  return { isDark, locale, themePreference, toggleLocale, toggleTheme }
})
