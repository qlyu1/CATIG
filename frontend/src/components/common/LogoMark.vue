<script setup lang="ts">
const markHref = `${import.meta.env.BASE_URL}brand/logo.svg#mark`
</script>

<template>
  <svg
    class="logo-mark"
    viewBox="0 0 48 48"
    width="32"
    height="32"
    aria-hidden="true"
    focusable="false"
  >
    <use :href="markHref" />
  </svg>
</template>

<style scoped>
.logo-mark {
  display: block;
  flex: none;
  color: var(--accent);
}
</style>
