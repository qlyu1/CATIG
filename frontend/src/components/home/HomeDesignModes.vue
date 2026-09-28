<script setup lang="ts">
import { ArrowDownRight, ArrowRight, ArrowUpRight, Scissors } from '@vicons/tabler'
import { NIcon } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import { useCardSpotlight } from '@/composables/useCardSpotlight'

const { t } = useI18n()
const { updateSpotlight, resetSpotlight } = useCardSpotlight()
const modes = [
  { key: 'i', name: 'CRISPRi', icon: ArrowDownRight },
  { key: 'a', name: 'CRISPRa', icon: ArrowUpRight },
  { key: 'ko', name: 'CRISPR-KO', icon: Scissors },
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
          @pointermove="updateSpotlight"
          @pointerleave="resetSpotlight"
          @pointercancel="resetSpotlight"
        >
          <div class="mode-link__heading">
            <span
              class="mode-link__symbol"
              aria-hidden="true"
            ><NIcon :size="22"><component :is="mode.icon" /></NIcon></span>
            <div class="mode-link__title">
              <h3>{{ mode.name }}</h3>
              <span>{{ t(`home.modes.${mode.key}.title`) }}</span>
            </div>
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
.design-modes__heading h2 { margin: 0; color: var(--text-strong); font-size: 1.125rem; font-weight: 600; }
.design-modes__heading > p { margin: 0; color: var(--text-muted); font-size: 0.76rem; line-height: 1.7; }
.mode-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin: 0; padding: 0; list-style: none; }
.mode-link { position: relative; isolation: isolate; overflow: hidden; display: flex; flex-direction: column; gap: 1.25rem; height: 100%; padding: 1.5rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); color: var(--text-strong); text-decoration: none; }
.mode-link::before { content: ''; position: absolute; z-index: -1; inset: 0; pointer-events: none; background: radial-gradient(320px circle at var(--spotlight-x, 50%) var(--spotlight-y, 0%), color-mix(in srgb, var(--accent) 12%, transparent), transparent 75%); opacity: 0; }
.mode-link:focus-visible { border-color: var(--accent); background: color-mix(in srgb, var(--accent-soft) 25%, var(--surface-raised)); outline: 2px solid var(--accent); outline-offset: 4px; }
.mode-link__heading { display: flex; align-items: center; gap: 0.85rem; }
.mode-link__symbol { display: grid; place-items: center; flex-shrink: 0; width: 2.75rem; height: 2.75rem; color: var(--accent); border: 1px solid color-mix(in srgb, var(--accent) 15%, transparent); border-radius: var(--radius-card); background: color-mix(in srgb, var(--accent-soft) 55%, var(--surface-raised)); }
.mode-link__title { display: grid; gap: 0.25rem; }
.mode-link h3 { margin: 0; font-family: var(--font-mono); font-size: 1.2rem; font-weight: 600; }
.mode-link__title > span { color: var(--text-muted); font-size: 0.78rem; }
.mode-link > p { flex: 1; margin: 0; color: var(--text-muted); font-size: 0.82rem; line-height: 1.8; }
.mode-link__action { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding-block-start: 0.9rem; border-block-start: 1px solid var(--border-subtle); color: var(--accent); font-size: 0.78rem; font-weight: 500; }
@media (prefers-reduced-motion: no-preference) {
  .mode-link { transition: transform 180ms ease-out, border-color 180ms ease-out, box-shadow 180ms ease-out; }
  .mode-link::before { transition: opacity 180ms ease-out; }
  .mode-link__action :deep(.n-icon) { transition: transform 180ms ease-out; }
  .mode-link:focus-visible .mode-link__action :deep(.n-icon) { transform: translateX(3px); }
}
@media (hover: hover) and (pointer: fine) {
  .mode-link:hover { border-color: color-mix(in srgb, var(--accent) 45%, var(--border-subtle)); box-shadow: 0 8px 24px color-mix(in srgb, var(--accent) 7%, transparent); }
}
@media (prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine) {
  .mode-link:hover::before { opacity: 1; }
  .mode-link:hover { transform: translateY(-2px); }
  .mode-link:hover .mode-link__action :deep(.n-icon) { transform: translateX(3px); }
}
@media (max-width: 800px) {
  .mode-link { padding: 1.1rem; }
}
@media (max-width: 600px) {
  .mode-list { grid-template-columns: minmax(0, 1fr); gap: 0.75rem; }
  .mode-link { gap: 0.65rem; padding: 1.25rem; }
  .mode-link__action { padding-block-start: 0.65rem; }
}
</style>
