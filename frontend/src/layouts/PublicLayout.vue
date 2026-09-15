<script setup lang="ts">
import AppHeader from '@/components/layout/AppHeader.vue'
import { useAppPreferences } from '@/composables/useAppPreferences'

useAppPreferences()
</script>

<template>
  <div class="site-shell">
    <AppHeader />
    <main class="site-main">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.site-shell {
  min-height: 100vh;
  background:
    radial-gradient(circle at 12% 4%, color-mix(in srgb, var(--accent-soft) 58%, transparent), transparent 34rem),
    var(--surface-canvas);
}

.site-main {
  min-height: calc(100vh - var(--header-height));
}
</style>
