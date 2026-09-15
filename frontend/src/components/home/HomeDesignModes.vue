<script setup lang="ts">
import { ArrowRight } from '@vicons/tabler'
import { NIcon } from 'naive-ui'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const modes = [
  { key: 'i', name: 'CRISPRi' },
  { key: 'a', name: 'CRISPRa' },
  { key: 'ko', name: 'CRISPR-KO' },
] as const
</script>

<template>
  <section
    class="design-modes page-width"
    aria-labelledby="home-modes-title"
  >
    <header class="design-modes__heading">
      <h2 id="home-modes-title">
        {{ t('home.modesTitle') }}
      </h2>
      <p>{{ t('home.modesDescription') }}</p>
    </header>
    <ul class="mode-list">
      <li
        v-for="mode in modes"
        :key="mode.key"
      >
        <RouterLink
          class="mode-link"
          :to="{ name: 'design', query: { mode: mode.name } }"
          :aria-label="t('home.startMode', { mode: mode.name })"
        >
          <div class="mode-link__heading">
            <h3>{{ mode.name }}</h3>
            <span>{{ t(`home.modes.${mode.key}.title`) }}</span>
          </div>
          <p>{{ t(`home.modes.${mode.key}.description`) }}</p>
          <span class="mode-link__action">
            {{ t('home.configureMode') }}
            <NIcon
              :size="18"
              aria-hidden="true"
            ><ArrowRight /></NIcon>
          </span>
        </RouterLink>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.design-modes__heading { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 0.4rem 1.5rem; margin-block-end: 1rem; }
.design-modes__heading h2 { margin: 0; color: var(--text-strong); font-size: 1rem; font-weight: 600; }
.design-modes__heading > p { margin: 0; color: var(--text-muted); font-size: 0.76rem; line-height: 1.7; }
.mode-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin: 0; padding: 0; list-style: none; }
.mode-link { display: flex; flex-direction: column; gap: 1rem; height: 100%; padding: 1.5rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); color: var(--text-strong); text-decoration: none; }
.mode-link:hover { border-color: var(--accent); background: color-mix(in srgb, var(--accent-soft) 20%, var(--surface-raised)); }
.mode-link:focus-visible { outline: 2px solid var(--accent); outline-offset: 4px; }
.mode-link__heading { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.5rem 0.85rem; }
.mode-link h3 { margin: 0; font-family: var(--font-mono); font-size: 1.2rem; font-weight: 600; }
.mode-link__heading > span { color: var(--text-muted); font-size: 0.82rem; }
.mode-link > p { flex: 1; margin: 0; color: var(--text-muted); font-size: 0.82rem; line-height: 1.8; }
.mode-link__action { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding-block-start: 0.9rem; border-block-start: 1px solid var(--border-subtle); color: var(--accent); font-size: 0.78rem; font-weight: 500; }
@media (max-width: 800px) {
  .mode-link { padding: 1.1rem; }
  .mode-link__heading { flex-direction: column; gap: 0.25rem; }
}
@media (max-width: 600px) {
  .mode-list { grid-template-columns: minmax(0, 1fr); gap: 0.75rem; }
  .mode-link { gap: 0.65rem; padding: 1.25rem; }
  .mode-link__heading { flex-direction: row; gap: 0.5rem 1rem; }
  .mode-link__action { padding-block-start: 0.65rem; }
}
</style>
