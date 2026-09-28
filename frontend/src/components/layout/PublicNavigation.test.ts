import { enableAutoUnmount, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { routes } from '@/router/routes'
import englishContact from '../../../../docs/site/en-US/contact.md?raw'
import chineseContact from '../../../../docs/site/zh-CN/contact.md?raw'
import AppFooter from './AppFooter.vue'
import AppHeader from './AppHeader.vue'

enableAutoUnmount(afterEach)

describe.each(['zh-CN', 'en-US'])('public navigation in %s', locale => {
  it('places Methods and Help in the header, with licensing, privacy and contact in the footer', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes })
    await router.push('/')
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount({ components: { AppHeader, AppFooter }, template: '<AppHeader /><AppFooter />' }, {
      global: {
        plugins: [router, createPinia(), i18n],
        stubs: { RouterLink: false },
      },
    })
    const header = wrapper.get('.desktop-navigation')
    expect(wrapper.get('.brand').text()).toBe('CATIG')
    expect(wrapper.get('.brand').attributes('aria-label')).toBe('CATIG')
    expect(wrapper.get('.app-footer__name').text()).toBe('CATIG')
    expect(header.findAll('a').map(a => a.attributes('href'))).toEqual(['/', '/design', '/tasks', '/methods', '/help'])
    expect(header.get('a[href="/design"]').text()).toBe(locale === 'en-US' ? 'Design' : zh.navigation.design)
    expect(en.history.newDesign).toBe('New design')
    expect(header.get('a[href="/methods"]').text()).toBe(locale === 'zh-CN' ? '方法' : 'Methods')
    expect(header.get('a[href="/help"]').text()).toBe(locale === 'zh-CN' ? '帮助' : 'Help')
    const footer = wrapper.get('.app-footer')
    const repositoryUrl = 'https://github.com/Yonkers/CATIG'
    const licenseUrl = `${repositoryUrl}/blob/main/LICENSE`
    expect(footer.findAll('nav a').map(a => a.attributes('href'))).toEqual(['/methods', '/help', licenseUrl, '/privacy', '/contact'])
    expect(footer.get(`a[href="${repositoryUrl}"]`).text()).toBe('Code')
    const codeIcon = footer.get('.app-footer__code svg')
    expect(codeIcon.attributes('aria-hidden')).toBe('true')
    expect(codeIcon.attributes('focusable')).toBe('false')
    expect(footer.get(`.app-footer__licenses a[href="${licenseUrl}"]`).text()).toBe('MIT License')
    for (const link of footer.findAll('a[href^="https://github.com/"]')) {
      expect(link.attributes('target')).toBe('_blank')
      expect(link.attributes('rel')).toBe('noopener noreferrer')
    }
    expect(footer.find('a[href="https://opensource.org/license/mit"]').exists()).toBe(false)
    expect(footer.get('a[href="mailto:qlyu@cqu.edu.cn"]').exists()).toBe(true)
    const affiliation = 'Medical Research Center, Chongqing Academy of Medical Sciences, Chongqing General Hospital, Chongqing University, Chongqing, China'
    expect(footer.get('address').text()).toBe(affiliation)
    expect(englishContact).toContain(affiliation)
    expect(chineseContact).toContain(affiliation)
    expect(footer.get('.app-footer__team').text()).toBe('Lyu Lab')
    expect(footer.text()).toContain('MIT License')
    expect(footer.text()).toContain('CC BY 4.0')
    expect(footer.get('a[href="/privacy"]').text()).toBe('Privacy')
    expect(header.find('a[href="/privacy"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('publicPages.')
    i18n.global.locale.value = locale === 'zh-CN' ? 'en-US' : 'zh-CN'
    await nextTick()
    expect(header.get('a[href="/methods"]').text()).toBe(locale === 'zh-CN' ? 'Methods' : '方法')
    expect(header.get('a[href="/help"]').text()).toBe(locale === 'zh-CN' ? 'Help' : '帮助')
    expect(footer.findAll('nav a').map(a => a.text())).toEqual(['Methods', 'Help', 'License', 'Privacy', 'Contact'])
  })
})
