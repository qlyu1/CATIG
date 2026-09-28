<script setup lang="ts">
import { ArrowRight, Lock } from '@vicons/tabler'
import { NAlert, NButton, NFormItem, NIcon, NInput } from 'naive-ui'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { useAdminStore } from '@/stores/admin'
import LogoMark from '@/components/common/LogoMark.vue'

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
  <section
    class="admin-login"
    aria-labelledby="admin-login-title"
  >
    <div class="admin-login__card">
      <header class="admin-login__heading">
        <LogoMark class="admin-login__logo" />
        <h1 id="admin-login-title">
          {{ t('admin.login.contextTitle') }}
        </h1>
      </header>
      <form
        class="admin-login__form"
        :aria-label="t('admin.login.title')"
        :aria-busy="admin.loading"
        @submit.prevent="submit"
      >
        <NAlert
          v-if="admin.errorCode"
          type="error"
          :title="t('admin.login.failedTitle')"
          role="alert"
        >
          {{ t('admin.login.failedDescription') }}
        </NAlert>

        <div class="admin-login__fields">
          <NFormItem
            :label="t('admin.login.username')"
            :label-props="{ for: 'admin-username' }"
            :show-feedback="false"
          >
            <NInput
              v-model:value="username"
              size="large"
              :input-props="{ id: 'admin-username', name: 'username', autocomplete: 'username', autofocus: true, autocapitalize: 'none', spellcheck: false }"
              :placeholder="t('admin.login.usernamePlaceholder')"
            />
          </NFormItem>
          <NFormItem
            :label="t('admin.login.password')"
            :label-props="{ for: 'admin-password' }"
            :show-feedback="false"
          >
            <NInput
              v-model:value="password"
              type="password"
              size="large"
              show-password-on="click"
              :input-props="{ id: 'admin-password', name: 'password', autocomplete: 'current-password' }"
              :placeholder="t('admin.login.passwordPlaceholder')"
            />
          </NFormItem>
        </div>

        <NButton
          attr-type="submit"
          type="primary"
          size="large"
          icon-placement="right"
          block
          :loading="admin.loading"
          :disabled="!canSubmit"
        >
          {{ t('admin.login.submit') }}
          <template #icon>
            <NIcon><ArrowRight /></NIcon>
          </template>
        </NButton>
      </form>
      <p class="admin-login__note">
        <NIcon
          :size="15"
          aria-hidden="true"
        >
          <Lock />
        </NIcon>
        {{ t('admin.login.accessNote') }}
      </p>
    </div>
  </section>
</template>

<style scoped>
.admin-login { display: grid; place-items: center; min-height: clamp(34rem, calc(100svh - 20rem), 48rem); padding: 3rem 1.5rem; background: var(--surface-neutral); }
.admin-login__card { width: min(100%, 27rem); padding: 2.25rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); }
.admin-login__heading { display: grid; justify-items: center; gap: 1rem; margin-block-end: 2rem; text-align: center; }
.admin-login__logo { width: 2.75rem; height: 2.75rem; }
.admin-login__heading h1 { margin: 0; color: var(--text-strong); font-size: clamp(1.2rem, 2vw, 1.5rem); font-weight: 650; line-height: 1.4; text-wrap: balance; }
.admin-login__form { display: grid; gap: 1.5rem; min-width: 0; }
.admin-login__fields { display: grid; gap: 1.15rem; }
.admin-login__note { display: flex; align-items: center; justify-content: center; gap: 0.4rem; margin: 1.5rem 0 0; padding-block-start: 1.25rem; border-block-start: 1px solid var(--border-subtle); color: var(--text-muted); font-size: 0.75rem; line-height: 1.6; }
@media (max-width: 540px) {
  .admin-login { min-height: auto; padding: 2rem 1rem; }
  .admin-login__card { padding: 1.75rem 1.25rem; }
  .admin-login__heading { margin-block-end: 1.75rem; }
}
</style>
