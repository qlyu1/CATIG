<script setup lang="ts">
defineProps<{
  eyebrow: string
  title: string
  body: string
}>()
</script>

<template>
  <section class="placeholder page-width">
    <p>{{ eyebrow }}</p>
    <h1>{{ title }}</h1>
    <div>{{ body }}</div>
  </section>
</template>

<style scoped>
.placeholder { display: grid; align-content: center; min-height: calc(100vh - var(--header-height)); padding-block: 5rem; }
.placeholder p { margin: 0 0 1rem; color: var(--accent); font-family: var(--font-mono); font-size: 0.75rem; letter-spacing: 0.14em; text-transform: uppercase; }
.placeholder h1 { margin: 0; color: var(--text-strong); font-size: var(--font-size-section-title); font-weight: 560; letter-spacing: -0.035em; line-height: 1.1; }
.placeholder div { max-width: 38rem; margin-top: 1.5rem; color: var(--text-muted); font-size: 1rem; line-height: 1.75; }
</style>
