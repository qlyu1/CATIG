import { enableAutoUnmount, mount } from '@vue/test-utils'
import { NButton } from 'naive-ui'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import HomeView from './HomeView.vue'

enableAutoUnmount(afterEach)

describe.each(['zh-CN', 'en-US'] as const)('Home page in %s', locale => {
  async function render() {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', name: 'home', component: HomeView },
        { path: '/design', name: 'design', component: { template: '<div />' } },
        { path: '/tasks', name: 'task-history', component: { template: '<div />' } },
      ],
    })
    await router.push('/')
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(HomeView, { global: { plugins: [router, i18n], stubs: { RouterLink: false } } })
    return { wrapper, router, t: i18n.global.t }
  }

  it('introduces supported modes, scope and outputs without duplicating the submission instructions', async () => {
    const { wrapper, t } = await render()
    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(wrapper.get('h1').text()).toBe(t('common.productName'))
    expect(wrapper.findAll('.mode-link h3').map(item => item.text())).toEqual(['CRISPRi', 'CRISPRa', 'CRISPR-KO'])
    expect(wrapper.get('.supported-scope').text()).toContain('hg38')
    expect(wrapper.get('.supported-scope').text()).toContain('mm10')
    expect(wrapper.get('.supported-scope').text()).toContain('SpCas9')
    expect(wrapper.findAll('.result-deliverables > li')).toHaveLength(3)
    expect(wrapper.find('.workflow__steps').exists()).toBe(false)
    expect(wrapper.find('.hero__example-note').exists()).toBe(false)
    expect(wrapper.find('footer').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('home.outputs.')
    expect(wrapper.find('.sequence-panel').exists()).toBe(false)
  })

  it.each(['CRISPRi', 'CRISPRa', 'CRISPR-KO'])('links the %s card to a fresh design with that mode', async mode => {
    const { wrapper, router, t } = await render()
    const link = wrapper.findAll('.mode-link').find(item => item.attributes('aria-label') === t('home.startMode', { mode }))!
    expect(link.attributes('href')).toBe(`/design?mode=${mode}`)
    await link.trigger('click')
    await expect.poll(() => router.currentRoute.value.name).toBe('design')
    expect(router.currentRoute.value.query.mode).toBe(mode)
  })

  it('preserves the new-design and task-list entry points', async () => {
    const { wrapper, router, t } = await render()
    const buttons = wrapper.findAllComponents(NButton)
    expect(buttons.map(button => button.text())).toEqual([t('navigation.design'), t('navigation.tasks')])
    await buttons[0]!.trigger('click')
    await expect.poll(() => router.currentRoute.value.name).toBe('design')
    await buttons[1]!.trigger('click')
    await expect.poll(() => router.currentRoute.value.name).toBe('task-history')
  })
})
