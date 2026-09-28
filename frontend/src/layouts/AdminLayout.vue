<script setup lang="ts">
import {
  ClipboardList,
  Dashboard,
  Home,
  Language,
  ListDetails,
  Logout,
  Moon,
  Server,
  Settings,
  Sun,
  UserCircle,
  Users,
} from '@vicons/tabler'
import { NButton, NIcon, NTooltip, useMessage } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import LogoMark from '@/components/common/LogoMark.vue'
import AppFooter from '@/components/layout/AppFooter.vue'
import { useAppPreferences } from '@/composables/useAppPreferences'
import { getApiErrorCode } from '@/api/http'
import { useAdminStore } from '@/stores/admin'
import { useAppStore } from '@/stores/app'
import '@/styles/admin.css'

useAppPreferences()
const { t } = useI18n()
const router = useRouter()
const route = useRoute()
const message = useMessage()
const admin = useAdminStore()
const app = useAppStore()

const navigationGroups = [
  {
    label: 'admin.navigation.workspace',
    items: [
      { route: 'admin-dashboard', label: 'admin.navigation.dashboard', icon: Dashboard },
      { route: 'admin-tasks', label: 'admin.navigation.tasks', icon: ListDetails },
    ],
  },
  {
    label: 'admin.navigation.management',
    items: [
      { route: 'admin-settings', label: 'admin.navigation.settings', icon: Settings },
      { route: 'admin-system', label: 'admin.navigation.system', icon: Server },
      { route: 'admin-audit', label: 'admin.navigation.audit', icon: ClipboardList },
      { route: 'admin-administrators', label: 'admin.navigation.administrators', icon: Users },
    ],
  },
] as const

async function logout(): Promise<void> {
  try {
    await admin.logout()
    await router.replace({ name: 'admin-login' })
  } catch (error) {
    message.error(t('admin.logoutFailed', { code: getApiErrorCode(error) }))
  }
}
</script>

<template>
  <div
    class="admin-shell"
    :class="{ 'admin-shell--task-list': route.name === 'admin-tasks' }"
  >
    <aside class="admin-sidebar">
      <div class="admin-sidebar__header">
        <RouterLink
          :to="{ name: 'admin-dashboard' }"
          class="admin-brand"
        >
          <LogoMark class="admin-brand__mark" />
          <div>
            <strong>{{ t('common.productName') }}</strong>
            <small>{{ t('admin.console') }}</small>
          </div>
        </RouterLink>
        <RouterLink
          class="admin-home-link"
          :to="{ name: 'home' }"
        >
          <NIcon
            :size="17"
            aria-hidden="true"
          >
            <Home />
          </NIcon>
          <span>{{ t('admin.websiteHome') }}</span>
        </RouterLink>
      </div>

      <nav
        class="admin-navigation"
        :aria-label="t('admin.navigation.label')"
      >
        <section
          v-for="group in navigationGroups"
          :key="group.label"
          class="admin-navigation__group"
        >
          <h2 class="admin-navigation__group-title">
            {{ t(group.label) }}
          </h2>
          <RouterLink
            v-for="item in group.items"
            :key="item.route"
            class="admin-navigation__link"
            :to="{ name: item.route }"
          >
            <NIcon
              class="admin-navigation__icon"
              :size="18"
            >
              <component :is="item.icon" />
            </NIcon>
            <span class="admin-navigation__label">{{ t(item.label) }}</span>
          </RouterLink>
        </section>
      </nav>

      <div class="admin-sidebar__footer">
        <div class="admin-identity">
          <NIcon
            class="admin-identity__icon"
            :size="20"
          >
            <UserCircle />
          </NIcon>
          <div class="admin-identity__copy">
            <span>{{ t('admin.signedInAs') }}</span>
            <strong>{{ admin.session?.user.username }}</strong>
          </div>
        </div>
        <div class="admin-utilities">
          <NButton
            text
            size="small"
            :aria-label="app.locale === 'zh-CN' ? 'English' : '中文'"
            @click="app.toggleLocale"
          >
            <template #icon>
              <NIcon :size="15">
                <Language />
              </NIcon>
            </template>
            <span class="admin-utility-label">{{ app.locale === 'zh-CN' ? 'EN' : '中文' }}</span>
          </NButton>
          <NButton
            text
            size="small"
            :aria-label="app.isDark ? t('admin.light') : t('admin.dark')"
            @click="app.toggleTheme"
          >
            <template #icon>
              <NIcon :size="15">
                <Sun v-if="app.isDark" />
                <Moon v-else />
              </NIcon>
            </template>
            <span class="admin-utility-label">{{ app.isDark ? t('admin.light') : t('admin.dark') }}</span>
          </NButton>
          <NTooltip placement="top">
            <template #trigger>
              <NButton
                quaternary
                circle
                size="small"
                type="error"
                :loading="admin.loading"
                :aria-label="t('admin.logout')"
                @click="logout"
              >
                <template #icon>
                  <NIcon :size="15">
                    <Logout />
                  </NIcon>
                </template>
              </NButton>
            </template>
            {{ t('admin.logout') }}
          </NTooltip>
        </div>
      </div>
    </aside>

    <div class="admin-main">
      <main class="admin-content">
        <RouterView />
      </main>
      <AppFooter compact />
    </div>
  </div>
</template>

<style scoped>
.admin-shell {
  --surface-canvas: var(--surface-neutral);
  display: grid;
  grid-template-columns: minmax(15rem, 17rem) minmax(0, 1fr);
  min-height: 100vh;
  min-height: 100dvh;
  background: var(--surface-canvas);
}

.admin-sidebar {
  position: sticky;
  top: 0;
  display: grid;
  grid-template-rows: auto 1fr auto;
  align-self: start;
  height: 100vh;
  height: 100dvh;
  overflow-y: auto;
  padding: 1.35rem 1rem 1.15rem;
  border-right: 1px solid var(--border-subtle);
  background: var(--surface-raised);
}

.admin-sidebar__header { padding-bottom: 0.8rem; border-bottom: 1px solid var(--border-subtle); }
.admin-home-link { display: flex; align-items: center; gap: 0.65rem; min-height: 2.3rem; padding: 0.4rem 0.65rem; border-radius: var(--radius-control); color: var(--text-muted); font-size: 0.76rem; text-decoration: none; }
.admin-home-link:hover { background: var(--accent-soft); color: var(--accent); }
.admin-home-link:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

.admin-brand {
  display: flex;
  align-items: center;
  gap: 0.7rem;
  padding: 0.35rem 0.55rem 0.9rem;
  color: var(--text-strong);
  text-decoration: none;
}

.admin-brand__mark {
  width: 2.15rem;
  height: 2.15rem;
}

.admin-brand div { display: grid; gap: 0.12rem; min-width: 0; }
.admin-brand strong { font-size: 0.84rem; letter-spacing: -0.01em; }
.admin-brand small { color: var(--text-muted); font-size: var(--font-size-caption); }

.admin-navigation {
  display: grid;
  align-content: start;
  gap: 1.35rem;
  padding: 1.35rem 0.15rem;
}

.admin-navigation__group { display: grid; gap: 0.35rem; }

.admin-navigation__group-title {
  margin: 0 0 0.3rem;
  padding: 0 0.65rem;
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: var(--font-size-caption);
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.admin-navigation__link {
  position: relative;
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr);
  align-items: center;
  min-height: 2.65rem;
  gap: 0.55rem;
  padding: 0.45rem 0.65rem;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--text-muted);
  font-size: 0.78rem;
  font-weight: 600;
  text-decoration: none;
  transition: color 160ms ease, background-color 160ms ease, border-color 160ms ease;
}

.admin-navigation__link::before {
  position: absolute;
  top: 0.5rem;
  bottom: 0.5rem;
  left: -0.15rem;
  width: 3px;
  border-radius: 999px;
  background: var(--accent);
  content: '';
  opacity: 0;
  transform: scaleY(0.6);
  transition: opacity 160ms ease, transform 160ms ease;
}

.admin-navigation__icon {
  display: grid;
  place-items: center;
  width: 1.8rem;
  height: 1.8rem;
  border-radius: 0.55rem;
  color: var(--text-soft);
  transition: color 160ms ease, background-color 160ms ease;
}

.admin-navigation__link:hover {
  border-color: var(--border-subtle);
  background: color-mix(in srgb, var(--accent-soft) 45%, transparent);
  color: var(--text-strong);
}

.admin-navigation__link:hover .admin-navigation__icon { color: var(--accent); }

.admin-navigation__link.router-link-exact-active {
  border-color: color-mix(in srgb, var(--accent) 14%, var(--border-subtle));
  background: var(--accent-soft);
  color: var(--accent);
}

.admin-navigation__link.router-link-exact-active::before {
  opacity: 1;
  transform: scaleY(1);
}

.admin-navigation__link.router-link-exact-active .admin-navigation__icon {
  background: color-mix(in srgb, var(--accent) 14%, transparent);
  color: var(--accent);
}

.admin-navigation__label { min-width: 0; overflow-wrap: anywhere; }

.admin-sidebar__footer {
  display: grid;
  gap: 0.8rem;
  padding: 1rem 0.15rem 0;
  border-top: 1px solid var(--border-subtle);
}

.admin-identity {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  min-width: 0;
  padding: 0.65rem 0.6rem;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  background: color-mix(in srgb, var(--surface-canvas) 58%, transparent);
}

.admin-identity__icon { flex: 0 0 auto; color: var(--accent); }
.admin-identity__copy { display: grid; gap: 0.12rem; min-width: 0; }
.admin-identity span { color: var(--text-muted); font-size: var(--font-size-caption); }
.admin-identity strong { color: var(--text-strong); font-size: 0.76rem; overflow-wrap: anywhere; }

.admin-utilities { display: flex; flex-wrap: wrap; gap: 0.35rem; }
.admin-utilities :deep(.n-button) { padding-inline: 0.4rem; }
.admin-main { display: flex; flex-direction: column; min-width: 0; padding: clamp(1.25rem, 3vw, 2.5rem); }
.admin-content { flex: 1; min-width: 0; }

.admin-shell--task-list { height: 100dvh; min-height: 32rem; grid-template-rows: minmax(0, 1fr); }
.admin-shell--task-list .admin-main { min-height: 0; }
.admin-shell--task-list .admin-content { display: flex; min-height: 0; }
.admin-shell--task-list :deep(.app-footer) { flex-shrink: 0; }

@media (min-width: 1680px) {
  .admin-shell { grid-template-columns: 17rem minmax(0, 1fr); }
  .admin-sidebar { padding: 1.5rem 1.15rem 1.25rem; }
  .admin-main { --admin-page-width: 92rem; padding: 3rem clamp(2.5rem, 4vw, 4.5rem); }
}

@media (max-width: 820px) {
  .admin-shell { grid-template-columns: 1fr; }
  .admin-shell--task-list { height: auto; min-height: 100dvh; grid-template-rows: auto minmax(0, 1fr); }
  .admin-sidebar { position: static; grid-template-rows: auto auto auto; width: auto; height: auto; padding: 0.85rem 1rem; border-right: 0; border-bottom: 1px solid var(--border-subtle); box-shadow: none; }
  .admin-sidebar__header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem; }
  .admin-brand { padding-bottom: 0.35rem; }
  .admin-navigation { display: flex; gap: 0.2rem; overflow-x: auto; padding: 0.65rem 0 0.55rem; }
  .admin-navigation__group { display: contents; }
  .admin-navigation__group-title { display: none; }
  .admin-navigation__link { grid-template-columns: auto minmax(0, 1fr); flex: 0 0 auto; min-height: 2.35rem; gap: 0.4rem; padding-inline: 0.65rem; }
  .admin-navigation__link::before { display: none; }
  .admin-navigation__icon { width: 1.55rem; height: 1.55rem; }
  .admin-sidebar__footer { display: flex; align-items: center; justify-content: space-between; padding-top: 0.7rem; }
  .admin-identity { flex: 1; }
  .admin-utilities { flex: 0 0 auto; }
}

@media (max-width: 540px) {
  .admin-utility-label { display: none; }
  .admin-utilities :deep(.n-button) { min-width: 2rem; padding-inline: 0.35rem; }
}
</style>
