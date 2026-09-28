<script setup lang="ts">
import { useRoute } from 'vue-router'

import AppHeader from '@/components/layout/AppHeader.vue'
import AppFooter from '@/components/layout/AppFooter.vue'
import { useAppPreferences } from '@/composables/useAppPreferences'

useAppPreferences()
const route = useRoute()
</script>

<template>
  <div class="site-shell">
    <AppHeader />
    <main
      class="site-main"
      :class="{ 'site-main--login': route.name === 'admin-login' }"
    >
      <RouterView />
    </main>
    <AppFooter class="site-footer" />
  </div>
</template>

<style scoped>
.site-shell {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  min-height: 100dvh;
  background: var(--surface-canvas);
}

.site-main {
  flex: 1;
  min-width: 0;
}

.site-main--login { display: grid; }

.site-shell > .site-footer {
  margin-block-start: 0;
  padding-inline: max(1.5rem, calc((100% - var(--page-width)) / 2));
  border-block-start: 1px solid var(--border-subtle);
  background: var(--surface-neutral);
}

@media (max-width: 540px) {
  .site-shell > .site-footer { padding-inline: 1rem; }
}
</style>
