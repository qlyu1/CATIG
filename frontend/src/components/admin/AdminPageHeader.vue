<script setup lang="ts">
defineProps<{
  title: string
  description?: string
}>()
</script>

<template>
  <header class="admin-page-header">
    <div>
      <h1>{{ title }}</h1>
    </div>
    <div
      v-if="$slots.actions"
      class="admin-page-header__actions"
    >
      <slot name="actions" />
    </div>
    <p
      v-if="description"
      class="admin-page-header__description"
    >
      {{ description }}
    </p>
  </header>
</template>

<style scoped>
.admin-page-header { display: grid; grid-template-columns: minmax(0, 1fr) fit-content(50%); align-items: center; gap: 0.5rem 1.5rem; }
.admin-page-header > div:first-child { min-width: 0; max-width: 48rem; overflow-wrap: anywhere; }
.admin-page-header h1 { margin: 0; color: var(--text-strong); font-size: clamp(1.35rem, 2vw, 1.65rem); font-weight: 640; line-height: 1.4; }
.admin-page-header__description { grid-column: 1 / -1; margin: 0; color: var(--text-muted); font-size: 0.8125rem; line-height: 1.6; overflow-wrap: anywhere; }
.admin-page-header__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 0.55rem; }

@media (max-width: 640px) {
  .admin-page-header { gap: 0.5rem 0.75rem; }
}
</style>
