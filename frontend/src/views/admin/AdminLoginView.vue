<script setup lang="ts">
import { NAlert, NButton, NFormItem, NInput } from 'naive-ui'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { useAdminStore } from '@/stores/admin'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const admin = useAdminStore()
const username = ref('')
const password = ref('')

const canSubmit = computed(
  () => username.value.trim().length >= 3 && password.value.length > 0 && !admin.loading,
)

async function submit(): Promise<void> {
  if (!canSubmit.value) return
  const authenticated = await admin.login(username.value, password.value)
  if (!authenticated) return
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  await router.replace(redirect.startsWith('/admin') ? redirect : { name: 'admin-dashboard' })
}
</script>

<template>
  <section class="admin-login">
    <div class="admin-login__shell">
      <div class="admin-login__context">
        <div class="admin-login__heading">
          <p>{{ t('admin.login.eyebrow') }}</p>
          <h1>{{ t('admin.login.contextTitle') }}</h1>
          <span>{{ t('admin.login.contextDescription') }}</span>
        </div>
        <ol class="admin-login__scope">
          <li>
            <span>01</span>
            <strong>{{ t('admin.login.scope.tasks') }}</strong>
          </li>
          <li>
            <span>02</span>
            <strong>{{ t('admin.login.scope.resources') }}</strong>
          </li>
          <li>
            <span>03</span>
            <strong>{{ t('admin.login.scope.settings') }}</strong>
          </li>
        </ol>
      </div>

      <div class="admin-login__form-wrap">
        <form
          class="admin-login__form"
          @submit.prevent="submit"
        >
          <header>
            <span>{{ t('common.productName') }} Admin</span>
            <h2>{{ t('admin.login.title') }}</h2>
          </header>

          <NAlert
            v-if="admin.errorCode"
            type="error"
            :title="t('admin.login.failedTitle')"
          >
            {{ t('admin.login.failedDescription') }}
          </NAlert>

          <div class="admin-login__fields">
            <NFormItem :label="t('admin.login.username')">
              <NInput
                v-model:value="username"
                :input-props="{ autocomplete: 'username', autofocus: true }"
                :placeholder="t('admin.login.usernamePlaceholder')"
              />
            </NFormItem>
            <NFormItem :label="t('admin.login.password')">
              <NInput
                v-model:value="password"
                type="password"
                show-password-on="click"
                :input-props="{ autocomplete: 'current-password' }"
                :placeholder="t('admin.login.passwordPlaceholder')"
              />
            </NFormItem>
          </div>

          <NButton
            attr-type="submit"
            type="primary"
            block
            :loading="admin.loading"
            :disabled="!canSubmit"
          >
            {{ t('admin.login.submit') }}
          </NButton>
        </form>
      </div>
    </div>
  </section>
</template>

<style scoped>
.admin-login { display: grid; min-height: calc(100vh - var(--header-height)); min-height: calc(100dvh - var(--header-height)); padding: clamp(1.5rem, 4vh, 3rem) clamp(1rem, 4vw, 3rem); background: var(--surface-canvas); }
.admin-login__shell { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(23rem, 0.78fr); width: min(100%, 76rem); min-height: min(42rem, calc(100dvh - var(--header-height) - 6rem)); margin: auto; overflow: hidden; border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); box-shadow: 0 18px 50px rgb(24 61 44 / 8%); }
.admin-login__context { display: grid; align-content: center; gap: 3rem; padding: clamp(2.5rem, 5vw, 4.5rem); border-right: 1px solid var(--border-subtle); background: color-mix(in srgb, var(--accent-soft) 32%, var(--surface-canvas)); }
.admin-login__heading { max-width: 25rem; }
.admin-login__heading > p { margin: 0 0 0.7rem; color: var(--accent); font-family: var(--font-mono); font-size: 0.64rem; font-weight: 750; text-transform: uppercase; }
.admin-login__heading h1 { margin: 0 0 0.7rem; color: var(--text-strong); font-size: clamp(1.7rem, 2.25vw, 2.15rem); font-weight: 620; line-height: 1.15; }
.admin-login__heading > span { color: var(--text-muted); font-size: 0.82rem; }
.admin-login__scope { display: grid; gap: 0; max-width: 25rem; margin: 0; padding: 0; border-top: 1px solid var(--border-subtle); list-style: none; }
.admin-login__scope li { display: grid; grid-template-columns: 2rem 1fr; align-items: center; min-height: 3.4rem; border-bottom: 1px solid var(--border-subtle); }
.admin-login__scope span { color: var(--accent); font-family: var(--font-mono); font-size: 0.6rem; font-variant-numeric: tabular-nums; }
.admin-login__scope strong { color: var(--text-strong); font-size: 0.76rem; font-weight: 600; }
.admin-login__form-wrap { display: grid; place-items: center; padding: clamp(2rem, 4vw, 4rem); background: var(--surface-raised); }
.admin-login__form { display: grid; gap: 1.25rem; width: min(100%, 21.5rem); }
.admin-login__form header > span { color: var(--accent); font-family: var(--font-mono); font-size: 0.62rem; font-weight: 700; }
.admin-login__form h2 { margin: 0.4rem 0 0; color: var(--text-strong); font-size: 1.35rem; font-weight: 640; }
.admin-login__fields { display: grid; gap: 0.15rem; }

@media (max-width: 820px) {
  .admin-login { padding: 1rem; }
  .admin-login__shell { grid-template-columns: 1fr; width: min(100%, 30rem); min-height: auto; }
  .admin-login__context { display: none; }
  .admin-login__form-wrap { min-height: min(32rem, calc(100dvh - var(--header-height) - 2rem)); padding: 2rem; }
}
</style>
