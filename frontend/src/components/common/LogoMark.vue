<script setup lang="ts">
const markHref = `${import.meta.env.BASE_URL}brand/logo.svg?v=ac3-rounded#mark`
</script>

<template>
  <svg
    class="logo-mark"
    viewBox="0 0 64 64"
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
}
</style>
