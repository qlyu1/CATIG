<script setup lang="ts">
import AppHeader from '@/components/layout/AppHeader.vue'
import AppFooter from '@/components/layout/AppFooter.vue'
import { useAppPreferences } from '@/composables/useAppPreferences'

useAppPreferences()
</script>

<template>
  <div class="site-shell">
    <AppHeader />
    <main class="site-main">
      <RouterView />
    </main>
    <AppFooter class="page-width" />
  </div>
</template>

<style scoped>
.site-shell {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  min-height: 100dvh;
  background:
    radial-gradient(circle at 12% 4%, color-mix(in srgb, var(--accent-soft) 58%, transparent), transparent 34rem),
    var(--surface-canvas);
}

.site-main {
  flex: 1;
  min-width: 0;
}
</style>
