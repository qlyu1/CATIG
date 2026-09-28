<script setup lang="ts">
import { Book, FilePlus, Help, Home, Language, List, Login, Moon, Sun } from '@vicons/tabler'
import { NButton, NIcon } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import LogoMark from '@/components/common/LogoMark.vue'
import { useAppStore } from '@/stores/app'

const { t } = useI18n()
const appStore = useAppStore()
</script>

<template>
  <header class="app-header">
    <div class="app-header__inner page-width">
      <RouterLink
        class="brand"
        :to="{ name: 'home' }"
        :aria-label="t('common.productName')"
      >
        <LogoMark class="brand__mark" />
        <span class="brand__name">{{ t('common.productName') }}</span>
      </RouterLink>

      <nav
        class="desktop-navigation"
        :aria-label="t('navigation.label')"
      >
        <RouterLink :to="{ name: 'home' }">
          <NIcon
            class="app-header-icon"
            :size="16"
          >
            <Home />
          </NIcon>
          {{ t('navigation.home') }}
        </RouterLink>
        <RouterLink :to="{ name: 'design' }">
          <NIcon
            class="app-header-icon"
            :size="16"
          >
            <FilePlus />
          </NIcon>
          {{ t('navigation.design') }}
        </RouterLink>
        <RouterLink :to="{ name: 'task-history' }">
          <NIcon
            class="app-header-icon"
            :size="16"
          >
            <List />
          </NIcon>
          {{ t('navigation.tasks') }}
        </RouterLink>
        <RouterLink :to="{ name: 'methods' }">
          <NIcon
            class="app-header-icon"
            :size="16"
          >
            <Book />
          </NIcon>
          {{ t('navigation.methods') }}
        </RouterLink>
        <RouterLink :to="{ name: 'help' }">
          <NIcon
            class="app-header-icon"
            :size="16"
          >
            <Help />
          </NIcon>
          {{ t('navigation.help') }}
        </RouterLink>
      </nav>

      <div class="header-actions">
        <RouterLink
          class="header-login"
          :to="{ name: 'admin-login' }"
          :aria-label="t('navigation.admin')"
        >
          <NIcon
            class="app-header-icon"
            :size="16"
          >
            <Login />
          </NIcon>
          <span>{{ t('navigation.admin') }}</span>
        </RouterLink>
        <span
          class="header-divider"
          aria-hidden="true"
        />
        <NButton
          quaternary
          size="small"
          :aria-label="t('common.switchLanguage')"
          @click="appStore.toggleLocale"
        >
          <template #icon>
            <NIcon
              class="app-header-icon"
              :size="16"
            >
              <Language />
            </NIcon>
          </template>
          <span class="header-control-label">{{ appStore.locale === 'zh-CN' ? 'EN' : '中' }}</span>
        </NButton>
        <NButton
          quaternary
          size="small"
          :aria-label="t('common.switchTheme')"
          @click="appStore.toggleTheme"
        >
          <template #icon>
            <NIcon
              class="app-header-icon"
              :size="16"
            >
              <Sun v-if="appStore.isDark" />
              <Moon v-else />
            </NIcon>
          </template>
          <span class="header-control-label">{{ appStore.isDark ? 'Light' : 'Dark' }}</span>
        </NButton>
      </div>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  position: sticky;
  z-index: 20;
  top: 0;
  height: var(--header-height);
  border-bottom: 1px solid var(--border-subtle);
  background: var(--surface-raised);
}

.app-header__inner {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  column-gap: 1.5rem;
  align-items: center;
  height: 100%;
}

.brand {
  display: inline-flex;
  gap: 0.625rem;
  align-items: center;
  width: fit-content;
  min-width: 0;
  max-width: 100%;
  color: var(--text-strong);
  text-decoration: none;
}

.brand__name {
  font-size: 1.125rem;
  font-weight: 600;
  line-height: 1.2;
  letter-spacing: -0.025em;
  white-space: nowrap;
}

.brand__mark {
  width: 2rem;
  height: 2rem;
}

.desktop-navigation {
  display: flex;
  gap: 0.65rem;
  align-items: center;
}

.desktop-navigation a {
  display: inline-flex;
  gap: 0.42rem;
  align-items: center;
  padding: 0.45rem 0.65rem;
  border-radius: var(--radius-control);
  color: var(--text-muted);
  font-size: 0.9rem;
  font-weight: 600;
  text-decoration: none;
  transition: color 160ms ease;
}

.desktop-navigation a:hover { color: var(--accent); }
.desktop-navigation a.router-link-exact-active { color: var(--accent); background: var(--accent-soft); }

.desktop-navigation a :deep(.app-header-icon) {
  opacity: 0.72;
  transition: opacity 160ms ease;
}

.desktop-navigation a:hover :deep(.app-header-icon),
.desktop-navigation a.router-link-exact-active :deep(.app-header-icon) { opacity: 1; }

.header-actions {
  display: flex;
  gap: 0.3rem;
  align-items: center;
  justify-self: end;
}

.header-login {
  display: inline-flex;
  gap: 0.42rem;
  align-items: center;
  padding: 0.42rem 0.62rem;
  border: 1px solid transparent;
  border-radius: var(--radius-control-small);
  color: var(--text-muted);
  font-size: 0.82rem;
  font-weight: 650;
  text-decoration: none;
  transition: color 160ms ease, background-color 160ms ease, border-color 160ms ease;
}

.header-login:hover,
.header-login.router-link-exact-active {
  border-color: var(--border-subtle);
  background: var(--accent-soft);
  color: var(--text-strong);
}

.header-login :deep(.app-header-icon) { opacity: 0.8; }

.header-divider {
  width: 1px;
  height: 1.15rem;
  margin-inline: 0.15rem;
  background: var(--border-subtle);
}

@media (max-width: 1100px) {
  .app-header { height: auto; }
  .app-header__inner { grid-template-columns: minmax(0, 1fr) auto; grid-template-rows: var(--header-height) auto; }
  .desktop-navigation { grid-column: 1 / -1; grid-row: 2; justify-content: center; flex-wrap: wrap; gap: 0.4rem 0.65rem; padding-block: 0.25rem 0.65rem; }
  .header-actions { grid-column: 2; grid-row: 1; }
}

@media (max-width: 540px) {
  .app-header__inner { column-gap: 0.5rem; }
  .brand { gap: 0.5rem; }
  .brand__name { font-size: 0.875rem; letter-spacing: -0.02em; }
  .brand__mark { width: 1.75rem; height: 1.75rem; }
  .header-actions { gap: 0.12rem; }
  .header-login { padding-inline: 0.4rem; }
  .header-control-label { display: none; }
  .header-divider { margin-inline: 0.05rem; }
  .desktop-navigation { justify-content: space-between; gap: 0.15rem; }
  .desktop-navigation a { padding: 0.35rem 0.3rem; font-size: 0.75rem; }
  .desktop-navigation :deep(.app-header-icon) { display: none; }
}

@media (max-width: 380px) {
  .header-login span { display: none; }
}

@media (max-width: 360px) {
  .app-header__inner { column-gap: 0.25rem; }
  .brand { gap: 0.375rem; }
  .brand__name { font-size: 0.8125rem; }
  .brand__mark { width: 1.5rem; height: 1.5rem; }
}
</style>
