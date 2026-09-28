<script setup lang="ts">
import { ArrowRight, List } from '@vicons/tabler'
import { NButton, NIcon } from 'naive-ui'
import { Translation as I18nT, useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

const { t } = useI18n()
const router = useRouter()
</script>

<template>
  <section
    class="hero"
    aria-labelledby="home-title"
  >
    <svg
      class="hero__backdrop"
      viewBox="0 0 1440 480"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      <g
        class="hero__windows"
        fill="currentColor"
      >
        <rect
          x="120"
          y="100"
          width="110"
          height="230"
          rx="12"
        />
        <rect
          x="1220"
          y="160"
          width="110"
          height="230"
          rx="12"
        />
      </g>
      <g
        stroke="currentColor"
        stroke-width="1"
      >
        <path d="M0 180H280M0 220H240M0 260H300M1160 240H1440M1200 280H1440M1140 320H1440" />
        <path
          d="M170 108V328M1270 164V388"
          stroke-dasharray="3 8"
        />
        <path
          d="M170 144V124H222M215 117L222 124L215 131M1270 200V180H1322M1315 173L1322 180L1315 187"
          stroke-width="1.5"
        />
        <path d="M50 174V186M90 174V186M130 174V186M210 174V186M250 174V186M1180 314V326M1220 314V326M1300 314V326M1340 314V326M1380 314V326" />
      </g>
      <g fill="currentColor">
        <rect
          x="64"
          y="175"
          width="30"
          height="10"
          rx="3"
        />
        <rect
          x="148"
          y="215"
          width="36"
          height="10"
          rx="3"
        />
        <rect
          x="204"
          y="255"
          width="28"
          height="10"
          rx="3"
        />
        <rect
          x="1194"
          y="235"
          width="32"
          height="10"
          rx="3"
        />
        <rect
          x="1288"
          y="275"
          width="36"
          height="10"
          rx="3"
        />
        <rect
          x="1360"
          y="315"
          width="28"
          height="10"
          rx="3"
        />
        <circle
          cx="170"
          cy="180"
          r="4"
        />
        <circle
          cx="1270"
          cy="320"
          r="4"
        />
      </g>
    </svg>
    <div class="hero__content page-width">
      <h1
        id="home-title"
        class="hero__brand"
        :aria-label="t('common.productName')"
      >
        <span
          v-for="(letter, index) in t('common.productName')"
          :key="index"
          class="hero__letter"
          :style="{ '--letter-index': index }"
          aria-hidden="true"
        >{{ letter }}</span>
      </h1>
      <p class="hero__headline">
        <span class="hero__context">{{ t('home.headlineContext') }}</span>{{ ' ' }}
        <span class="hero__focus">{{ t('home.headlineDesign') }}</span>
      </p>
      <I18nT
        keypath="home.description"
        scope="global"
        tag="p"
        class="hero__description"
      >
        <template #library>
          <strong>{{ t('home.descriptionFocus') }}</strong>
        </template>
      </I18nT>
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
            <NIcon class="hero__start-icon">
              <ArrowRight />
            </NIcon>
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
    </div>
  </section>
</template>

<style scoped>
.hero { position: relative; isolation: isolate; display: grid; align-items: center; min-height: clamp(29rem, 58svh, 35rem); padding-block: 3.75rem; overflow: clip; text-align: center; background: radial-gradient(ellipse at 50% 32%, var(--surface-raised), transparent 70%), var(--surface-featured); border-block-end: 1px solid var(--border-subtle); }
.hero::before { content: ''; position: absolute; inset: 0; pointer-events: none; background-image: radial-gradient(circle, color-mix(in srgb, var(--accent) 24%, transparent) 0.8px, transparent 1px); background-size: 24px 24px; mask-image: radial-gradient(ellipse at center, transparent 25%, #000 85%); }
.hero::after { content: ''; position: absolute; inset: auto 0 0; height: 4rem; pointer-events: none; background: linear-gradient(transparent, var(--surface-featured)); }
.hero__backdrop { position: absolute; inset: 0; width: 100%; height: 100%; color: var(--accent); opacity: 0.25; pointer-events: none; }
.hero__windows { fill-opacity: 0.18; }
.hero__content { position: relative; z-index: 1; }
.hero__brand { margin: 0; color: var(--accent); font-size: clamp(3.5rem, 6.5vw, 5rem); font-weight: 700; letter-spacing: -0.045em; line-height: 1.1; text-wrap: balance; }
.hero__letter { display: inline-block; }
@supports (background-clip: text) {
  .hero__letter { background: linear-gradient(120deg, color-mix(in srgb, var(--accent) 65%, var(--text-strong)) 25%, var(--accent) 75%); background-size: 500% 100%; background-position: calc(var(--letter-index) * 25%) 0; background-clip: text; color: transparent; }
}
.hero__headline { display: flex; justify-content: center; flex-wrap: wrap; gap: 0.125rem 0.25em; max-width: 60rem; margin: 1.25rem auto 0; color: var(--text-strong); font-size: clamp(1.25rem, 2vw, 1.625rem); font-weight: 500; line-height: 1.55; text-wrap: balance; }
.hero__context, .hero__focus { display: inline-block; max-width: 100%; text-wrap: balance; }
.hero__focus { color: var(--accent); font-weight: 600; }
.hero__description { max-width: 44rem; margin: 0.875rem auto 0; color: var(--text-muted); font-size: 1rem; line-height: 1.7; text-wrap: balance; }
.hero__description strong { color: color-mix(in srgb, var(--text-strong) 70%, var(--text-muted)); font-weight: 500; }
.supported-scope { display: flex; justify-content: center; flex-wrap: wrap; align-items: center; gap: 0.5rem 0; margin: 1.25rem 0 0; padding: 0; list-style: none; color: var(--text-muted); font-size: 0.8125rem; line-height: 1.5; }
.supported-scope li { padding-inline: 0.875rem; white-space: nowrap; }
.supported-scope li + li { border-inline-start: 1px solid var(--border-strong); }
.hero__actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.75rem; margin-block-start: 1.75rem; }
.hero__actions :deep(.n-button) { min-width: 8.5rem; padding-inline: 1.25rem; }
.hero__actions :deep(.n-button--primary-type) { box-shadow: 0 5px 16px color-mix(in srgb, var(--accent) 16%, transparent); }
@keyframes hero-enter {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}
@keyframes hero-actions-enter {
  from { opacity: 0.6; transform: translateY(5px); }
  to { opacity: 1; transform: translateY(0); }
}
@keyframes hero-evidence-enter {
  from { opacity: 0; }
  to { opacity: 1; }
}
@media (prefers-reduced-motion: no-preference) {
  .hero__letter { animation: hero-enter 700ms cubic-bezier(0.25, 0.46, 0.45, 0.94) backwards; animation-delay: calc(var(--letter-index) * 60ms); }
  .hero__headline, .hero__description { animation: hero-enter 680ms cubic-bezier(0.25, 0.46, 0.45, 0.94) 260ms backwards; }
  .supported-scope { animation: hero-enter 660ms cubic-bezier(0.25, 0.46, 0.45, 0.94) 480ms backwards; }
  .hero__actions { animation: hero-actions-enter 660ms cubic-bezier(0.25, 0.46, 0.45, 0.94) 480ms backwards; }
  .hero__actions:focus-within { animation: none; }
  .hero__backdrop > g { animation: hero-evidence-enter 800ms ease-out backwards; }
  .hero__start-icon { transition: transform 160ms ease-out; }
  .hero__actions :deep(.n-button:focus-visible) .hero__start-icon { transform: translateX(3px); }
}
@media (prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine) {
  .hero__actions :deep(.n-button:hover) .hero__start-icon { transform: translateX(3px); }
}
@media (max-width: 540px) {
  .hero { min-height: 26rem; padding-block: 2.5rem; }
  .hero::before { opacity: 0.5; background-size: 28px 28px; }
  .hero__backdrop { width: 60rem; max-width: none; left: 50%; transform: translateX(-50%); opacity: 0.09; }
  .hero__headline { flex-direction: column; align-items: center; margin-top: 1rem; font-size: clamp(1.125rem, 4.8vw, 1.375rem); }
  .hero__description { max-width: 27rem; margin-top: 0.75rem; font-size: 0.9375rem; }
  .hero__actions :deep(.n-button) { min-width: 0; padding-inline: 1rem; }
  .supported-scope li { padding-inline: 0.625rem; }
}
@media (forced-colors: active) {
  .hero__letter { background: none; color: CanvasText; }
  .hero::before, .hero::after, .hero__backdrop { display: none; }
}
</style>
