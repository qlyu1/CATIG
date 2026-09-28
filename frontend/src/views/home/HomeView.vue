<script setup lang="ts">
import HomeDesignModes from '@/components/home/HomeDesignModes.vue'
import HomeHero from '@/components/home/HomeHero.vue'
import ResultOverview from '@/components/home/ResultOverview.vue'
</script>

<template>
  <HomeHero />
  <div class="home-discovery">
    <HomeDesignModes />
  </div>
  <div class="home-results">
    <ResultOverview />
  </div>
</template>

<style scoped>
.home-discovery, .home-results { background: var(--surface-neutral); }
.home-discovery { padding-block: 2.5rem; }
.home-results { padding-block: 0 2.5rem; }
@media (max-width: 600px) {
  .home-discovery { padding-block: 1.75rem; }
  .home-results { padding-block: 0 1.75rem; }
}
</style>
