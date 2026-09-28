import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import HomeHero from './HomeHero.vue'

enableAutoUnmount(afterEach)

describe('CATIG homepage introduction', () => {
  it('shows the supplied copy in each language and preserves both task entry points', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div />' } },
        { path: '/design', name: 'design', component: { template: '<div />' } },
        { path: '/tasks', name: 'task-history', component: { template: '<div />' } },
      ],
    })
    await router.push('/')
    const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(HomeHero, { global: { plugins: [router, i18n] } })

    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(wrapper.get('h1').text()).toBe('CATIG')
    expect(wrapper.get('h1').attributes('aria-label')).toBe('CATIG')
    const letters = wrapper.findAll('.hero__letter')
    expect(letters.map(letter => letter.text())).toEqual(['C', 'A', 'T', 'I', 'G'])
    expect(letters.every(letter => letter.attributes('aria-hidden') === 'true')).toBe(true)
    expect(letters.map(letter => (letter.element as HTMLElement).style.getPropertyValue('--letter-index'))).toEqual(['0', '1', '2', '3', '4'])
    expect(wrapper.get('h1').classes()).toContain('hero__brand')
    expect(wrapper.get('.hero__context').text()).toBe('基于细胞与组织背景的')
    expect(wrapper.get('.hero__focus').text()).toBe('TSS 引导 RNA 设计平台')
    expect(wrapper.get('.hero__headline').element.tagName).toBe('P')
    expect(wrapper.get('.hero__headline').attributes('aria-hidden')).toBeUndefined()
    expect(wrapper.get('h1').element.nextElementSibling).toBe(wrapper.get('.hero__headline').element)
    expect(wrapper.get('.hero__headline').element.nextElementSibling).toBe(wrapper.get('.hero__description').element)
    expect(wrapper.get('.hero__backdrop').attributes('aria-hidden')).toBe('true')
    expect(wrapper.get('.hero__backdrop').attributes('focusable')).toBe('false')
    expect(wrapper.get('.hero__description').text()).toBe('用于 Perturb-seq sgRNA 文库设计的细胞与组织特异性 TSS 选择')
    expect(wrapper.get('.hero__description strong').text()).toBe('Perturb-seq sgRNA 文库设计')
    expect(wrapper.get('.hero__description').element.tagName).toBe('P')
    expect(wrapper.findAll('.supported-scope li')).toHaveLength(3)
    expect(wrapper.find('.hero__eyebrow').exists()).toBe(false)

    i18n.global.locale.value = 'en-US'
    await nextTick()
    expect(wrapper.get('h1').text()).toBe('CATIG')
    expect(wrapper.get('.hero__context').text()).toBe('Context-Aware TSS')
    expect(wrapper.get('.hero__focus').text()).toBe('Informed Guide RNA')
    expect(wrapper.get('.hero__description').text()).toBe('Cell- and Tissue-Specific TSS Selection for Perturb-seq sgRNA Library Design')
    expect(wrapper.get('.hero__description strong').text()).toBe('Perturb-seq sgRNA Library Design')

    const buttons = wrapper.findAll('button')
    expect(buttons[0]!.text()).toBe('New design')
    await buttons[0]!.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('design')
    await buttons[1]!.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('task-history')
  })
})
