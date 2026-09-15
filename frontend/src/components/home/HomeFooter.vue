<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import LogoMark from '@/components/common/LogoMark.vue'

const { t } = useI18n()
</script>

<template>
  <footer class="home-footer page-width">
    <div class="home-footer__brand">
      <LogoMark class="home-footer__logo" />
      <div>
        <span class="home-footer__name">{{ t('common.productName') }}</span>
        <p>{{ t('home.researchNote') }}</p>
      </div>
    </div>
    <div class="home-footer__credits">
      <p>Chongqing General Hospital, Chongqing University, Lyu Lab</p>
      <a href="mailto:qlyu@cqu.edu.cn">qlyu@cqu.edu.cn</a>
    </div>
  </footer>
</template>

<style scoped>
.home-footer { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr); align-items: center; gap: 1.5rem 3rem; margin-block-start: 2rem; padding-block: 1.75rem 2rem; border-block-start: 1px solid var(--border-subtle); color: var(--text-muted); font-size: 0.75rem; line-height: 1.8; }
.home-footer__brand { display: flex; align-items: flex-start; gap: 0.8rem; min-width: 0; }
.home-footer__logo { width: 2rem; height: 2rem; }
.home-footer__name { color: var(--text-strong); font-size: 0.85rem; font-weight: 650; }
.home-footer__brand p { max-width: 23rem; margin: 0.3rem 0 0; font-size: 0.72rem; text-wrap: pretty; }
.home-footer__credits { display: grid; justify-items: end; gap: 0.3rem; min-width: 0; text-align: end; overflow-wrap: anywhere; }
.home-footer__credits > p { margin: 0; }
.home-footer__credits a { width: fit-content; color: var(--accent); text-decoration: underline; text-decoration-color: var(--border-strong); text-underline-offset: 0.2em; }
.home-footer__credits a:hover { text-decoration-color: currentColor; }
.home-footer__credits a:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 2px; }
@media (max-width: 700px) {
  .home-footer { grid-template-columns: minmax(0, 1fr); gap: 1.25rem; margin-block-start: 1.5rem; padding-block: 1.5rem; }
  .home-footer__credits { justify-items: start; text-align: start; }
}
</style>
