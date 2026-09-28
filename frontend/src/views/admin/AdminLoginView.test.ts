import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { useAdminStore } from '@/stores/admin'
import AdminLoginView from './AdminLoginView.vue'

enableAutoUnmount(afterEach)
afterEach(() => vi.restoreAllMocks())

async function setup(locale = 'zh-CN', redirect = '') {
  const page = { template: '<div />' }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/admin/login', component: page },
      { path: '/admin', name: 'admin-dashboard', component: page },
      { path: '/admin/tasks', component: page },
    ],
  })
  await router.push({ path: '/admin/login', query: redirect ? { redirect } : {} })
  const pinia = createPinia()
  const admin = useAdminStore(pinia)
  const login = vi.spyOn(admin, 'login').mockResolvedValue(true)
  const wrapper = mount(AdminLoginView, {
    global: {
      plugins: [pinia, router, createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })],
    },
  })
  const fill = async () => {
    await wrapper.get('input[name="username"]').setValue('research_admin')
    await wrapper.get('input[name="password"]').setValue('test-password')
  }
  return { wrapper, router, admin, login, fill }
}

describe('Administrator sign-in', () => {
  it.each(['zh-CN', 'en-US'])('presents a compact, labelled form in %s', async locale => {
    const { wrapper } = await setup(locale)
    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(wrapper.get('h1').text()).toBe(locale === 'zh-CN' ? 'CATIG 后台管理' : 'CATIG administration')
    expect(wrapper.find('.admin-login__scope').exists()).toBe(false)
    expect(wrapper.get('.admin-login__note').text()).toBe(locale === 'zh-CN' ? '仅限授权管理员' : 'Authorized administrators only')
    expect(wrapper.get('label[for="admin-username"]').text()).toBe(locale === 'zh-CN' ? '用户名' : 'Username')
    expect(wrapper.get('label[for="admin-password"]').text()).toBe(locale === 'zh-CN' ? '密码' : 'Password')
    expect(wrapper.get('#admin-username').attributes('autocomplete')).toBe('username')
    expect(wrapper.get('#admin-password').attributes('autocomplete')).toBe('current-password')
    expect(wrapper.get('#admin-password').attributes('type')).toBe('password')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()
  })

  it.each([['', '/admin'], ['/admin/tasks', '/admin/tasks'], ['https://example.org', '/admin']])('keeps the existing redirect behaviour for %s', async (redirect, expected) => {
    const { wrapper, fill, login, router } = await setup('zh-CN', redirect)
    await fill()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(login).toHaveBeenCalledWith('research_admin', 'test-password')
    expect(router.currentRoute.value.path).toBe(expected)
  })

  it('prevents incomplete and duplicate submissions while loading', async () => {
    const { wrapper, fill, admin, login } = await setup()
    await wrapper.get('form').trigger('submit')
    expect(login).not.toHaveBeenCalled()
    await fill()
    admin.loading = true
    await nextTick()
    expect(wrapper.get('form').attributes('aria-busy')).toBe('true')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()
    await wrapper.get('form').trigger('submit')
    expect(login).not.toHaveBeenCalled()
  })

  it('announces a failed sign-in without navigating or clearing the form', async () => {
    const { wrapper, fill, login, admin, router } = await setup()
    login.mockImplementation(async () => {
      admin.errorCode = 'INVALID_CREDENTIALS'
      return false
    })
    await fill()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('请检查用户名和密码。')
    expect((wrapper.get('#admin-username').element as HTMLInputElement).value).toBe('research_admin')
    expect(router.currentRoute.value.path).toBe('/admin/login')
  })
})
