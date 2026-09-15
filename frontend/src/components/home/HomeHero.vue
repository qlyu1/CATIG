<script setup lang="ts">
import { ArrowRight, List } from '@vicons/tabler'
import { NButton, NIcon } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

const { t } = useI18n()
const router = useRouter()
</script>

<template>
  <section
    class="hero page-width"
    aria-labelledby="home-title"
  >
    <p class="hero__eyebrow">
      {{ t('home.eyebrow') }}
    </p>
    <h1 id="home-title">
      {{ t('home.title') }}
    </h1>
    <p class="hero__description">
      {{ t('home.description') }}
    </p>
    <ul
      class="supported-scope"
      :aria-label="t('home.supported')"
    >
      <li>{{ t('home.scope.human') }}</li>
      <li>{{ t('home.scope.mouse') }}</li>
      <li>SpCas9 · NGG</li>
    </ul>
    <div class="hero__actions">
      <NButton
        type="primary"
        size="large"
        icon-placement="right"
        @click="router.push({ name: 'design' })"
      >
        {{ t('navigation.design') }}
        <template #icon>
          <NIcon><ArrowRight /></NIcon>
        </template>
      </NButton>
      <NButton
        size="large"
        secondary
        @click="router.push({ name: 'task-history' })"
      >
        <template #icon>
          <NIcon><List /></NIcon>
        </template>
        {{ t('navigation.tasks') }}
      </NButton>
    </div>
    <p class="hero__example-note">
      {{ t('home.exampleNote') }}
    </p>
  </section>
</template>

<style scoped>
.hero { padding-block: clamp(2.5rem, 4.5vw, 4rem) 2.5rem; text-align: center; }
.hero__eyebrow { display: inline-block; margin: 0 0 1rem; padding: 0.25rem 0.75rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-control); color: var(--accent); font-size: 0.75rem; font-weight: 600; }
h1 { margin: 0; color: var(--text-strong); font-size: clamp(1.8rem, 2.8vw, 2.5rem); font-weight: 650; line-height: 1.4; white-space: pre-line; }
.hero__description { max-width: 41rem; margin: 1rem auto 0; color: var(--text-muted); font-size: 0.94rem; line-height: 1.8; }
.supported-scope { display: flex; justify-content: center; flex-wrap: wrap; gap: 0.4rem 1.25rem; margin: 1rem 0 0; padding: 0; list-style: none; color: var(--text-muted); font-size: 0.76rem; }
.supported-scope li + li { padding-inline-start: 1.25rem; border-inline-start: 1px solid var(--border-strong); }
.hero__actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.75rem; margin-block-start: 1.5rem; }
.hero__actions :deep(.n-button) { min-width: 8.5rem; padding-inline: 1.25rem; }
.hero__example-note { margin: 0.8rem 0 0; color: var(--text-muted); font-size: 0.73rem; line-height: 1.7; }
@media (max-width: 540px) {
  .hero { padding-block: 2.25rem 2rem; }
  .hero__description { font-size: 0.88rem; }
  .supported-scope { gap: 0.4rem 0.65rem; font-size: 0.7rem; }
  .supported-scope li + li { padding-inline-start: 0.65rem; }
}
</style>
