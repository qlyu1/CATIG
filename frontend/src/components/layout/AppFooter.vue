<script setup lang="ts">
import { BrandGithub, Mail } from '@vicons/tabler'
import { useI18n } from 'vue-i18n'

import LogoMark from '@/components/common/LogoMark.vue'

defineProps<{ compact?: boolean }>()
const { t } = useI18n()
const repositoryUrl = 'https://github.com/Yonkers/CATIG'
const licenseUrl = `${repositoryUrl}/blob/main/LICENSE`
</script>

<template>
  <footer
    class="app-footer"
    :class="{ 'app-footer--compact': compact }"
  >
    <div
      v-if="!compact"
      class="app-footer__brand"
    >
      <LogoMark class="app-footer__logo" />
      <div>
        <span class="app-footer__name">{{ t('common.productName') }}</span>
        <p>{{ t('home.researchNote') }}</p>
      </div>
    </div>
    <div
      v-if="!compact"
      class="app-footer__credits"
    >
      <span class="app-footer__team">Lyu Lab</span>
      <address class="app-footer__address">
        Medical Research Center, Chongqing Academy of Medical Sciences, Chongqing General Hospital, Chongqing University, Chongqing, China
      </address>
      <a
        class="app-footer__email"
        href="mailto:qlyu@cqu.edu.cn"
      >
        <Mail aria-hidden="true" />
        qlyu@cqu.edu.cn
      </a>
    </div>
    <nav
      class="app-footer__navigation"
      :aria-label="t('publicPages.related')"
    >
      <div class="app-footer__links">
        <template
          v-for="page in (compact ? ['help', 'contact'] : ['methods', 'help', 'license', 'privacy', 'contact'])"
          :key="page"
        >
          <a
            v-if="page === 'license'"
            :href="licenseUrl"
            target="_blank"
            rel="noopener noreferrer"
          >{{ t('publicPages.navigation.license') }}</a>
          <RouterLink
            v-else
            :to="{ name: page }"
          >
            {{ t(`publicPages.navigation.${page}`) }}
          </RouterLink>
        </template>
      </div>
    </nav>
    <div class="app-footer__bottom">
      <span class="app-footer__copyright">© 2026 Qing Lyu</span>
      <div
        v-if="!compact"
        class="app-footer__licenses"
      >
        <a
          class="app-footer__code"
          :href="repositoryUrl"
          target="_blank"
          rel="noopener noreferrer"
        >
          <BrandGithub aria-hidden="true" focusable="false" />
          <span>{{ t('publicPages.codeRepository') }}</span>
        </a>
        <a
          :href="licenseUrl"
          target="_blank"
          rel="noopener noreferrer"
        >{{ t('publicPages.codeLicense') }}</a>
        <a
          href="https://creativecommons.org/licenses/by/4.0/"
          target="_blank"
          rel="noopener noreferrer"
        >{{ t('publicPages.docsLicense') }}</a>
      </div>
    </div>
  </footer>
</template>

<style scoped>
.app-footer { display: grid; grid-template-columns: minmax(0, 0.85fr) minmax(0, 1.15fr); grid-template-areas: "brand contact" "navigation contact" "bottom bottom"; align-items: start; flex-shrink: 0; min-width: 0; gap: 0.85rem clamp(2rem, 5vw, 5rem); margin-block-start: 2.75rem; padding-block: 2rem 1.25rem; border-block-start: 1px solid var(--border-subtle); color: var(--text-muted); font-size: 0.75rem; line-height: 1.8; }
.app-footer a { color: var(--text-muted); text-decoration: none; border-radius: var(--radius-control-small); }
.app-footer a:hover, .app-footer a:focus-visible { color: var(--accent); text-decoration: none; }
.app-footer a:focus-visible { outline: 2px solid var(--accent); outline-offset: 4px; }
.app-footer__brand { grid-area: brand; display: flex; align-items: flex-start; gap: 0.85rem; min-width: 0; }
.app-footer__logo { width: 2.15rem; height: 2.15rem; flex-shrink: 0; }
.app-footer__name { color: var(--text-strong); font-size: 0.95rem; font-weight: 650; line-height: 1.6; }
.app-footer__brand p { max-width: 21rem; margin: 0.4rem 0 0; font-size: 0.73rem; line-height: 1.8; }
.app-footer__credits { grid-area: contact; display: grid; justify-items: start; gap: 0.45rem; min-width: 0; }
.app-footer__team { color: var(--text-strong); font-size: 0.82rem; font-weight: 600; line-height: 1.6; }
.app-footer__address { max-width: 43rem; margin: 0; font-style: normal; font-size: 0.75rem; line-height: 1.85; text-wrap: pretty; overflow-wrap: anywhere; }
.app-footer__email { display: inline-flex; align-items: center; gap: 0.45rem; width: fit-content; margin-top: 0.2rem; font-size: 0.75rem; }
.app-footer__email svg { width: 0.95rem; height: 0.95rem; flex-shrink: 0; color: var(--accent); }
.app-footer__navigation { grid-area: navigation; min-width: 0; padding-inline-start: 3rem; }
.app-footer__links { display: flex; flex-wrap: wrap; align-items: center; gap: 0.2rem 1.15rem; }
.app-footer__links a { width: fit-content; padding-block: 0.3rem; font-size: 0.74rem; }
.app-footer__links a.router-link-active { color: var(--accent); font-weight: 600; }
.app-footer__bottom { grid-area: bottom; display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 0.5rem 1.5rem; margin-top: 0.85rem; padding-top: 0.85rem; border-top: 1px solid var(--border-subtle); font-size: 0.68rem; }
.app-footer__licenses { display: flex; align-items: center; flex-wrap: wrap; gap: 0.5rem 1.5rem; }
.app-footer__licenses a { display: inline-flex; align-items: center; min-height: 1.5rem; }
.app-footer__code { gap: 0.35rem; white-space: nowrap; }
.app-footer__code svg { width: 0.95rem; height: 0.95rem; flex-shrink: 0; }
.app-footer__copyright { color: var(--text-muted); }
@media (max-width: 800px) {
  .app-footer { grid-template-columns: minmax(0, 1fr); grid-template-areas: "brand" "contact" "navigation" "bottom"; gap: 1.25rem; margin-block-start: 2rem; padding-block: 1.75rem 1rem; }
  .app-footer__navigation { padding-inline-start: 0; }
  .app-footer__address { max-width: 38rem; }
  .app-footer__bottom { margin-top: 0; }
}
@media (max-width: 480px) {
  .app-footer__brand p { max-width: 18rem; }
  .app-footer__links { gap: 0.25rem 1.5rem; }
  .app-footer__bottom { align-items: flex-start; flex-direction: column; }
}
.app-footer.app-footer--compact { width: min(100%, var(--admin-page-width, 82rem)); margin-inline: auto; grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "bottom navigation"; align-items: center; gap: 0.5rem 1rem; margin-block-start: 2rem; padding-block: 1rem 0; }
.app-footer--compact .app-footer__navigation { padding: 0; }
.app-footer--compact .app-footer__bottom { margin: 0; padding: 0; border: 0; font-size: 0.75rem; }
.app-footer--compact .app-footer__links { gap: 0.75rem; }
.app-footer--compact .app-footer__links a { font-size: 0.75rem; }
</style>
