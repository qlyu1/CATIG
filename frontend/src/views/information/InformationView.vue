<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import ResourceVersions from '@/components/information/ResourceVersions.vue'
import GeneExamples from '@/components/information/GeneExamples.vue'
import ExampleProjects from '@/components/information/ExampleProjects.vue'
import { renderInformationMarkdown } from '@/utils/informationMarkdown'

type InformationPage = 'methods' | 'help' | 'license' | 'privacy' | 'contact'
const props = defineProps<{ page: Exclude<InformationPage, 'contact'> }>()
const { t, locale } = useI18n()
const router = useRouter()
const documents = import.meta.glob<string>('../../../../docs/site/*/*.md', {
  query: '?raw', import: 'default', eager: true,
})
const content = computed(() => renderInformationMarkdown(
  documents[`../../../../docs/site/${locale.value === 'en-US' ? 'en-US' : 'zh-CN'}/${props.page}.md`]!,
))
const pages: InformationPage[] = ['methods', 'help', 'license', 'privacy', 'contact']

function followDocumentLink(event: MouseEvent) {
  if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  const anchor = (event.target as Element).closest('a')
  const href = anchor?.getAttribute('href')
  if (!href || anchor?.target === '_blank' || anchor?.hasAttribute('download')) return
  if (href.startsWith('#') || /^\/(methods|help|license|privacy|contact|design)(?:[?#]|$)/.test(href)) {
    event.preventDefault()
    void router.push(href)
  }
}
</script>

<template>
  <div
    class="information-page page-width"
    :class="{ 'information-page--methods': page === 'methods' }"
  >
    <header class="information-heading">
      <p class="information-eyebrow">
        {{ t(`publicPages.navigation.${page}`) }}
      </p>
      <h1>{{ content.title }}</h1>
      <p class="information-intro">
        {{ content.description }}
      </p>
    </header>

    <div class="information-layout">
      <aside class="information-sidebar">
        <nav :aria-label="t('publicPages.contents')">
          <span class="information-nav-title">{{ t('publicPages.contents') }}</span>
          <RouterLink
            v-for="heading in content.headings"
            :key="heading.id"
            :to="{ name: page, hash: `#${heading.id}` }"
            :class="{ 'is-current': $route.hash === `#${heading.id}` }"
            :aria-current="$route.hash === `#${heading.id}` ? 'location' : undefined"
          >
            {{ heading.title }}
          </RouterLink>
        </nav>
      </aside>

      <div class="information-content">
        <ExampleProjects v-if="page === 'help'" />
        <article class="information-article">
          <GeneExamples v-if="page === 'help'" />

          <!-- Bundled Markdown only; raw HTML and unsafe links are disabled. -->
          <!-- eslint-disable vue/no-v-html -->
          <div
            class="information-prose"
            @click="followDocumentLink"
            v-html="content.html"
          />
          <!-- eslint-enable vue/no-v-html -->

          <template v-if="page === 'methods'">
            <ResourceVersions />
            <p class="information-version-note">
              {{ t('publicPages.versionNote') }}
            </p>
          </template>

          <nav
            class="information-related"
            :aria-label="t('publicPages.related')"
          >
            <RouterLink
              v-for="item in pages.filter(item => item !== page)"
              :key="item"
              :to="{ name: item }"
            >
              {{ t(`publicPages.navigation.${item}`) }} <span aria-hidden="true">→</span>
            </RouterLink>
            <RouterLink
              v-if="page === 'help' || page === 'methods'"
              class="information-start"
              :to="{ name: 'design' }"
            >
              {{ t('publicPages.start') }} <span aria-hidden="true">→</span>
            </RouterLink>
          </nav>
        </article>
      </div>
    </div>
  </div>
</template>

<style scoped>
.information-page { max-width: 70rem; padding-block: 2.5rem 1rem; color: var(--text-strong); }
.information-heading { max-width: 50rem; padding-bottom: 1.75rem; }
.information-eyebrow { display: inline-flex; align-items: center; margin: 0 0 0.85rem; padding: 0.2rem 0.6rem; border-radius: var(--radius-control-small); background: var(--accent-soft); color: var(--accent); font-size: 0.7rem; font-weight: 650; line-height: 1.6; }
h1 { margin: 0; font-size: clamp(1.5rem, 2.1vw, 1.9rem); line-height: 1.4; font-weight: 650; }
.information-intro { max-width: 45rem; margin: 0.65rem 0 0; color: var(--text-muted); font-size: 0.88rem; line-height: 1.8; }
.information-layout { display: grid; grid-template-columns: 12rem minmax(0, 1fr); align-items: start; gap: 2rem; }
.information-sidebar { position: sticky; top: calc(var(--header-height) + 3rem); }
.information-sidebar nav { display: grid; gap: 0.25rem; padding-top: 0.75rem; }
.information-nav-title { margin: 0 0 0.65rem; padding-inline-start: 0.8rem; color: var(--text-muted); font-size: 0.72rem; font-weight: 600; }
.information-sidebar a { padding: 0.55rem 0.75rem; border-inline-start: 2px solid transparent; border-radius: 0 var(--radius-control-small) var(--radius-control-small) 0; color: var(--text-muted); font-size: 0.78rem; line-height: 1.65; text-decoration: none; }
.information-sidebar a:hover { color: var(--accent); background: color-mix(in srgb, var(--accent-soft) 55%, transparent); }
.information-sidebar a.is-current { border-inline-start-color: var(--accent); color: var(--accent); background: var(--accent-soft); font-weight: 600; }
.information-page a:focus-visible, .information-prose :deep(a:focus-visible) { outline: 2px solid var(--accent); outline-offset: 3px; }
.information-content { display: grid; gap: 1.25rem; min-width: 0; }
.information-article { min-width: 0; padding: clamp(1.25rem, 3vw, 2.5rem); border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); }
.information-prose { font-variant-numeric: tabular-nums; }
.information-prose :deep(h2) { margin: 2.5rem 0 1rem; padding-top: 1.5rem; border-top: 1px solid var(--border-subtle); scroll-margin-top: 8rem; font-size: 1.08rem; font-weight: 650; line-height: 1.6; text-wrap: balance; }
.information-prose :deep(h2:first-child) { margin-top: 0; padding-top: 0; border-top: 0; }
.information-prose :deep(h3) { margin: 1.75rem 0 0.65rem; color: var(--text-strong); font-size: 0.95rem; font-weight: 650; line-height: 1.6; text-wrap: balance; }
.information-prose :deep(p), .information-prose :deep(ul), .information-prose :deep(ol) { margin: 0.85rem 0 0; color: var(--text-muted); font-size: 0.9rem; line-height: 1.85; overflow-wrap: anywhere; text-wrap: pretty; }
.information-prose :deep(ul), .information-prose :deep(ol) { padding-inline-start: 1.4rem; }
.information-prose :deep(li) { padding-inline-start: 0.35rem; }
.information-prose :deep(li + li) { margin-top: 0.55rem; }
.information-prose :deep(li > p) { margin-top: 0; }
.information-prose :deep(li::marker) { color: var(--accent); font-weight: 600; }
.information-prose :deep(strong) { color: var(--text-strong); font-weight: 600; }
.information-article :deep(a) { color: var(--accent); text-decoration: none; font-weight: 500; border-radius: 3px; }
.information-prose :deep(a:hover) { color: var(--text-strong); background: var(--accent-soft); text-decoration: none; }
.information-prose :deep(a[href^="mailto:"]) { font-size: 1rem; font-weight: 600; }
.information-prose :deep(a[download]) { display: inline-flex; align-items: center; min-height: 2.25rem; max-width: 100%; box-sizing: border-box; padding: 0.35rem 0.75rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-control-small); background: var(--accent-soft); font-size: 0.8rem; font-weight: 600; line-height: 1.6; }
.information-prose :deep(a[download]:hover) { border-color: var(--accent); color: var(--accent); }
.information-prose :deep(code) { padding: 0.1em 0.3em; border: 1px solid var(--border-subtle); border-radius: 3px; background: var(--surface-canvas); color: var(--text-strong); font-family: var(--font-mono); font-size: 0.85em; box-decoration-break: clone; -webkit-box-decoration-break: clone; }
.information-prose :deep(pre) { max-width: 100%; overflow: auto; padding: 1rem; border-radius: var(--radius-control); background: var(--surface-canvas); }
.information-prose :deep(pre code) { padding: 0; border: 0; background: transparent; }
.information-prose :deep(blockquote) { margin: 1.25rem 0; padding: 0.75rem 1rem; border-inline-start: 3px solid var(--accent); border-radius: 0 var(--radius-control) var(--radius-control) 0; background: var(--surface-canvas); }
.information-prose :deep(blockquote > p:first-child) { margin-top: 0; }
.information-prose :deep(img) { display: block; max-width: 100%; height: auto; border: 1px solid var(--border-subtle); border-radius: var(--radius-control); }
.information-prose :deep(a:has(> img)) { display: block; margin-top: 1.25rem; cursor: zoom-in; }
.information-prose :deep(p:has(> a > img) + p > em:only-child) { display: block; color: var(--text-muted); font-size: 0.78rem; font-style: normal; line-height: 1.7; }
.information-version-note { margin: 0.75rem 0 0; color: var(--text-muted); font-size: 0.76rem; line-height: 1.8; }
.information-related { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin-top: 2.5rem; padding-top: 1.25rem; border-top: 1px solid var(--border-subtle); font-size: 0.78rem; }
.information-related a { display: inline-flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding: 0.5rem 0.65rem; border-radius: var(--radius-control); }
.information-related a:hover { background: var(--accent-soft); }
.information-related .information-start { margin-inline-start: auto; padding-inline: 0.85rem; background: var(--accent-soft); font-weight: 600; }

/* Methods remain Markdown-owned; these styles do not affect the other documents. */
.information-page--methods .information-prose :deep(p),
.information-page--methods .information-prose :deep(ul),
.information-page--methods .information-prose :deep(ol) {
  font-size: 0.9375rem;
  line-height: 1.85;
  overflow-wrap: break-word;
  text-wrap: wrap;
}
.information-page--methods .information-prose :deep(h2) {
  margin-top: 2.25rem;
  padding-top: 1.75rem;
  font-size: 1.125rem;
  line-height: 1.5;
}
.information-page--methods .information-prose :deep(h2:first-child) { margin-top: 0; padding-top: 0; }
.information-page--methods .information-prose :deep(h3) { margin-top: 1.5rem; font-size: 0.9375rem; line-height: 1.6; }
.information-page--methods .information-prose :deep(h3 + p) { margin-top: 0.5rem; }
.information-page--methods .information-prose :deep(li + li) { margin-top: 0.4rem; }
.information-page--methods .information-prose :deep(blockquote) {
  padding: 0.875rem 1rem;
  background: color-mix(in srgb, var(--accent-soft) 45%, var(--surface-raised));
}
.information-page--methods .information-prose :deep(table) {
  width: 100%;
  margin-block: 1rem;
  border-collapse: collapse;
  table-layout: fixed;
  color: var(--text-muted);
  font-size: 0.875rem;
  line-height: 1.7;
  overflow-wrap: break-word;
}
.information-page--methods .information-prose :deep(th),
.information-page--methods .information-prose :deep(td) {
  padding: 0.75rem;
  border-bottom: 1px solid var(--border-subtle);
  text-align: start;
  vertical-align: top;
}
.information-page--methods .information-prose :deep(th) { background: var(--surface-canvas); color: var(--text-strong); font-weight: 600; }
.information-page--methods .information-prose :deep(th:first-child) { width: 18%; }
.information-page--methods .information-prose :deep(th:nth-child(2)) { width: 29%; }
.information-page--methods .information-prose :deep(> ul:last-child) {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 1.5rem;
  padding: 0;
  list-style: none;
}
.information-page--methods .information-prose :deep(> ul:last-child > li) { margin: 0; padding: 0; border-bottom: 1px solid var(--border-subtle); }
.information-page--methods .information-prose :deep(> ul:last-child a) { display: block; padding-block: 0.7rem; font-size: 0.875rem; }

@media (max-width: 900px) {
  .information-layout { grid-template-columns: minmax(0, 1fr); gap: 1.25rem; }
  .information-sidebar { position: static; }
  .information-sidebar nav { display: flex; flex-wrap: wrap; gap: 0.3rem; padding: 0; }
  .information-nav-title { flex-basis: 100%; padding-inline-start: 0; margin-bottom: 0.25rem; }
  .information-sidebar a { padding: 0.4rem 0.65rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-control); background: var(--surface-raised); }
  .information-sidebar a.is-current { border-color: var(--accent); }
}
@media (max-width: 540px) {
  .information-page { padding-block: 1.75rem 1rem; }
  .information-heading { padding-bottom: 1.5rem; }
  .information-article { padding: 1.25rem; border-radius: var(--radius-card); }
  .information-prose :deep(p), .information-prose :deep(ul), .information-prose :deep(ol) { font-size: 0.86rem; line-height: 1.9; }
  .information-prose :deep(h2) { font-size: 1rem; margin-top: 2rem; }
  .information-related .information-start { margin-inline-start: 0; }
  .information-page--methods .information-prose :deep(p),
  .information-page--methods .information-prose :deep(ul),
  .information-page--methods .information-prose :deep(ol) { font-size: 0.875rem; }
  .information-page--methods .information-prose :deep(h2) { font-size: 1.0625rem; }
  .information-page--methods .information-prose :deep(table) { font-size: 0.8125rem; }
  .information-page--methods .information-prose :deep(th:first-child) { width: 4.75rem; }
  .information-page--methods .information-prose :deep(th:nth-child(2)) { width: 30%; }
  .information-page--methods .information-prose :deep(th),
  .information-page--methods .information-prose :deep(td) { padding: 0.65rem 0.4rem; }
  .information-page--methods .information-prose :deep(> ul:last-child) { grid-template-columns: minmax(0, 1fr); }
}
</style>
