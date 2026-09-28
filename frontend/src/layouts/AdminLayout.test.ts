import { enableAutoUnmount, mount } from '@vue/test-utils'
import { NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { defineComponent, h } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import AdminLayout from './AdminLayout.vue'

const mocks = vi.hoisted(() => ({ logout: vi.fn() }))
vi.mock('@/stores/admin', () => ({
  useAdminStore: () => ({ session: { user: { username: 'tester' } }, loading: false, logout: mocks.logout }),
}))
vi.mock('@/composables/useAppPreferences', () => ({ useAppPreferences: () => undefined }))
enableAutoUnmount(afterEach)

describe.each(['zh-CN', 'en-US'] as const)('Admin home entry in %s', locale => {
  it('links to the public home while preserving the dashboard link and admin session', async () => {
    const names = ['home', 'methods', 'help', 'license', 'privacy', 'contact', 'admin-dashboard', 'admin-tasks', 'admin-settings', 'admin-system', 'admin-audit', 'admin-administrators', 'admin-login']
    const router = createRouter({
      history: createMemoryHistory(),
      routes: names.map(name => ({ path: name === 'home' ? '/' : `/${name}`, name, component: { template: '<div />' } })),
    })
    await router.push({ name: 'admin-tasks' })
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(defineComponent({
      setup: () => () => h(NMessageProvider, null, { default: () => h(AdminLayout) }),
    }), { global: { plugins: [createPinia(), router, i18n], stubs: { RouterLink: false } } })
    const link = wrapper.get('.admin-home-link')
    expect(link.text()).toBe(i18n.global.t('admin.websiteHome'))
    expect(link.attributes('href')).toBe('/')
    expect(link.find('svg').exists()).toBe(true)
    expect(wrapper.get('.admin-brand').attributes('href')).toBe('/admin-dashboard')
    expect(wrapper.get('.admin-brand strong').text()).toBe('CATIG')
    expect(wrapper.get('.admin-shell').classes()).toContain('admin-shell--task-list')
    expect(wrapper.findAll('.app-footer')).toHaveLength(1)
    expect(wrapper.find('.admin-sidebar .app-footer').exists()).toBe(false)
    expect(wrapper.get('.app-footer').classes()).toContain('app-footer--compact')
    expect(wrapper.get('.app-footer').find('.app-footer__credits').exists()).toBe(false)
    expect(wrapper.get('.app-footer').text()).toContain('© 2026 Qing Lyu')
    expect(wrapper.get('.app-footer').findAll('a').map(a => a.attributes('href'))).toEqual(['/help', '/contact'])
    expect(wrapper.get('.admin-content').element.nextElementSibling).toBe(wrapper.get('.app-footer').element)
    await link.trigger('click')
    await expect.poll(() => router.currentRoute.value.name).toBe('home')
    expect(wrapper.get('.admin-shell').classes()).not.toContain('admin-shell--task-list')
    expect(mocks.logout).not.toHaveBeenCalled()
    expect(wrapper.get('.admin-identity').text()).toContain('tester')
  })
})
