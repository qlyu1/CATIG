<script setup lang="ts">
import { computed } from 'vue'
import {
  NConfigProvider,
  NDialogProvider,
  NGlobalStyle,
  NLoadingBarProvider,
  NMessageProvider,
  NNotificationProvider,
  darkTheme,
} from 'naive-ui'

import AppErrorBoundary from '@/components/common/AppErrorBoundary.vue'
import { useAppStore } from '@/stores/app'
import { darkThemeOverrides, lightThemeOverrides } from '@/styles/naive-theme'

const appStore = useAppStore()
const theme = computed(() => (appStore.isDark ? darkTheme : null))
const themeOverrides = computed(() => (appStore.isDark ? darkThemeOverrides : lightThemeOverrides))
</script>

<template>
  <NConfigProvider
    :theme="theme"
    :theme-overrides="themeOverrides"
  >
    <NGlobalStyle />
    <NLoadingBarProvider>
      <NDialogProvider>
        <NNotificationProvider>
          <NMessageProvider>
            <AppErrorBoundary>
              <RouterView />
            </AppErrorBoundary>
          </NMessageProvider>
        </NNotificationProvider>
      </NDialogProvider>
    </NLoadingBarProvider>
  </NConfigProvider>
</template>
