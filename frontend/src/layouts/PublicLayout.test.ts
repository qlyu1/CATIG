import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import HomeView from '@/views/home/HomeView.vue'
import PublicLayout from './PublicLayout.vue'

vi.mock('@/composables/useAppPreferences', () => ({ useAppPreferences: () => undefined }))
enableAutoUnmount(afterEach)

describe.each(['zh-CN', 'en-US'] as const)('Public footer in %s', locale => {
  async function setup() {
    const page = { template: '<section class="test-page">Page content</section>' }
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', name: 'home', component: HomeView },
        { path: '/design/:draftId?', name: 'design', component: page },
        { path: '/tasks', name: 'task-history', component: page },
        { path: '/tasks/:taskId', name: 'task-workspace', component: page },
        { path: '/admin/login', name: 'admin-login', component: page },
      ],
    })
    await router.push('/')
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(PublicLayout, {
      global: { plugins: [router, i18n], stubs: { AppHeader: true, RouterView: false } },
    })
    return { wrapper, router, t: i18n.global.t }
  }

  it('keeps one shared footer after main content across public pages', async () => {
    const { wrapper, router } = await setup()
    const footer = wrapper.get('.app-footer').element
    expect(wrapper.get('.app-footer').classes()).toContain('site-footer')
    expect(wrapper.get('.app-footer').classes()).not.toContain('page-width')
    expect(wrapper.findAll('footer')).toHaveLength(1)
    for (const path of ['/design', '/design/test?step=review', '/tasks', '/tasks/tsk_test', '/admin/login', '/']) {
      await router.push(path)
      await flushPromises()
      expect(wrapper.findAll('.app-footer')).toHaveLength(1)
      expect(wrapper.get('.app-footer').element).toBe(footer)
      expect(wrapper.find('main .app-footer').exists()).toBe(false)
      expect(wrapper.get('main').element.nextElementSibling).toBe(footer)
      expect(wrapper.get('main').classes().includes('site-main--login')).toBe(path === '/admin/login')
    }
    expect(wrapper.findAll('h1')).toHaveLength(1)
  })

  it('preserves the existing logo, research note, institutional credit and email', async () => {
    const { wrapper, t } = await setup()
    const footer = wrapper.get('.app-footer')
    expect(footer.text()).toContain(t('common.productName'))
    expect(footer.text()).toContain(t('home.researchNote'))
    expect(footer.get('.app-footer__team').text()).toBe('Lyu Lab')
    expect(footer.get('address').text()).toBe('Medical Research Center, Chongqing Academy of Medical Sciences, Chongqing General Hospital, Chongqing University, Chongqing, China')
    expect(footer.get('.logo-mark use').attributes('href')).toContain('brand/logo.svg?v=ac3-rounded#mark')
    expect(footer.text()).not.toContain('Designed by')
    expect(footer.text()).not.toContain('Powered by')
    expect(footer.text()).not.toContain('Southwest University')
    expect(footer.get('a').text()).toBe('qlyu@cqu.edu.cn')
    expect(footer.get('a').attributes('href')).toBe('mailto:qlyu@cqu.edu.cn')
  })
})
