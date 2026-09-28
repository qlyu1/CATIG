<script setup lang="ts">
import { ArrowRight, Mail } from '@vicons/tabler'
import { NIcon } from 'naive-ui'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import contactEnglish from '../../../../docs/site/en-US/contact.md?raw'
import contactChinese from '../../../../docs/site/zh-CN/contact.md?raw'
import { renderInformationMarkdown } from '@/utils/informationMarkdown'

const { t, locale } = useI18n()
const router = useRouter()
const content = computed(() => renderInformationMarkdown(locale.value === 'en-US' ? contactEnglish : contactChinese))
const organisation = computed(() => content.value.sections[0]!)
const enquiries = computed(() => content.value.sections.slice(1))

function followLink(event: MouseEvent) {
  if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  const anchor = (event.target as Element).closest('a')
  const href = anchor?.getAttribute('href')
  if (!href || anchor?.target === '_blank' || anchor?.hasAttribute('download')) return
  if (/^\/(help|license|privacy|tasks)(?:[?#]|$)/.test(href)) {
    event.preventDefault()
    void router.push(href)
  }
}
</script>

<template>
  <div class="contact-page page-width">
    <header class="contact-heading">
      <h1>{{ content.title }}</h1>
      <p>{{ content.description }}</p>
    </header>

    <div class="contact-panel">
      <section
        class="contact-identity"
        :aria-labelledby="organisation.id"
      >
        <span
          class="contact-icon"
          aria-hidden="true"
        ><NIcon
          :component="Mail"
          :size="25"
        /></span>
        <h2 :id="organisation.id">
          {{ organisation.title }}
        </h2>
        <!-- Bundled Markdown only; raw HTML and unsafe links are disabled. -->
        <!-- eslint-disable vue/no-v-html -->
        <div
          class="contact-identity__content"
          v-html="organisation.html"
        />
        <!-- eslint-enable vue/no-v-html -->
      </section>

      <div class="contact-enquiries">
        <section
          v-for="section in enquiries"
          :key="section.id"
          :aria-labelledby="section.id"
        >
          <h2 :id="section.id">
            {{ section.title }}
          </h2>
          <!-- eslint-disable vue/no-v-html -->
          <div
            class="contact-copy"
            @click="followLink"
            v-html="section.html"
          />
          <!-- eslint-enable vue/no-v-html -->
        </section>
        <nav
          class="contact-links"
          :aria-label="t('publicPages.related')"
        >
          <RouterLink
            v-for="page in ['help', 'license']"
            :key="page"
            :to="{ name: page }"
          >
            {{ t(`publicPages.navigation.${page}`) }}
            <NIcon
              :component="ArrowRight"
              :size="16"
              aria-hidden="true"
            />
          </RouterLink>
        </nav>
      </div>
    </div>
  </div>
</template>

<style scoped>
.contact-page { max-width: 64rem; padding-block: clamp(2rem, 5vw, 4rem) 3rem; color: var(--text-strong); }
.contact-heading { margin-bottom: 2rem; }
.contact-heading h1 { margin: 0; font-size: clamp(1.5rem, 2.1vw, 1.9rem); font-weight: 650; line-height: 1.4; }
.contact-heading p { margin: 0.65rem 0 0; color: var(--text-muted); font-size: 0.9375rem; line-height: 1.75; }
.contact-panel { display: grid; grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr); border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); }
.contact-identity { min-width: 0; padding: clamp(1.5rem, 3vw, 2.5rem); }
.contact-icon { display: inline-flex; align-items: center; justify-content: center; width: 3rem; height: 3rem; border-radius: var(--radius-card); background: var(--accent-soft); color: var(--accent); }
.contact-identity h2 { margin: 1.5rem 0 1rem; font-size: 1.5rem; font-weight: 600; line-height: 1.3; }
.contact-identity__content :deep(p) { margin: 0; color: var(--text-muted); font-size: 0.9375rem; line-height: 1.9; }
.contact-identity__content :deep(p + p) { margin-top: 1.75rem; }
.contact-identity__content :deep(a[href^="mailto:"]) { display: inline-block; padding-block: 0.35rem; color: var(--accent); font-size: clamp(1.05rem, 1.65vw, 1.3rem); font-weight: 600; line-height: 1.5; text-decoration: none; overflow-wrap: anywhere; }
.contact-identity__content :deep(a:hover) { color: var(--text-strong); }
.contact-enquiries { min-width: 0; padding: clamp(1.5rem, 3vw, 2.5rem); border-inline-start: 1px solid var(--border-subtle); }
.contact-enquiries section + section { margin-top: 1.5rem; padding-top: 1.5rem; border-top: 1px solid var(--border-subtle); }
.contact-enquiries h2 { margin: 0 0 0.75rem; font-size: 1rem; font-weight: 600; line-height: 1.5; }
.contact-page h2 { scroll-margin-top: 8rem; }
.contact-copy :deep(p) { margin: 0; color: var(--text-muted); font-size: 0.875rem; line-height: 1.85; overflow-wrap: break-word; }
.contact-copy :deep(p + p) { margin-top: 0.75rem; }
.contact-copy :deep(strong) { color: var(--text-strong); font-weight: 600; }
.contact-copy :deep(a), .contact-links a { color: var(--accent); text-decoration: none; font-weight: 500; }
.contact-copy :deep(a:hover), .contact-links a:hover { color: var(--text-strong); }
.contact-links { display: flex; flex-wrap: wrap; gap: 1.5rem; margin-top: 1.5rem; }
.contact-links a { display: inline-flex; align-items: center; gap: 0.5rem; padding-block: 0.25rem; font-size: 0.8125rem; }
@media (max-width: 760px) {
  .contact-panel { grid-template-columns: minmax(0, 1fr); }
  .contact-enquiries { border-inline-start: 0; border-top: 1px solid var(--border-subtle); }
  .contact-heading { margin-bottom: 1.5rem; }
  .contact-identity h2 { margin-top: 1rem; }
  .contact-identity__content :deep(p + p) { margin-top: 1rem; }
}
</style>
