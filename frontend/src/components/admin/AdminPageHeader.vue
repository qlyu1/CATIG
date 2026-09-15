<script setup lang="ts">
defineProps<{
  eyebrow: string
  title: string
  description: string
}>()
</script>

<template>
  <header class="admin-page-header">
    <div>
      <span>{{ eyebrow }}</span>
      <h1>{{ title }}</h1>
      <p>{{ description }}</p>
    </div>
    <div
      v-if="$slots.actions"
      class="admin-page-header__actions"
    >
      <slot name="actions" />
    </div>
  </header>
</template>

<style scoped>
.admin-page-header { display: flex; align-items: end; justify-content: space-between; gap: 1.5rem; min-height: 4.5rem; }
.admin-page-header > div:first-child { max-width: 48rem; }
.admin-page-header span { color: var(--accent); font-family: var(--font-mono); font-size: 0.62rem; font-weight: 750; letter-spacing: 0.12em; text-transform: uppercase; }
.admin-page-header h1 { margin: 0.35rem 0 0.4rem; color: var(--text-strong); font-size: clamp(1.35rem, 2vw, 1.8rem); font-weight: 640; letter-spacing: -0.03em; line-height: 1.15; }
.admin-page-header p { margin: 0; color: var(--text-muted); font-size: 0.8rem; line-height: 1.55; }
.admin-page-header__actions { display: flex; flex: 0 0 auto; gap: 0.55rem; }

@media (max-width: 640px) {
  .admin-page-header { align-items: stretch; flex-direction: column; }
  .admin-page-header__actions :deep(.n-button) { flex: 1; }
}
</style>
