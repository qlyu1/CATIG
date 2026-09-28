import { enableAutoUnmount, mount } from '@vue/test-utils'
import { NTag } from 'naive-ui'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import AdminPageHeader from './AdminPageHeader.vue'
import AdminStatusTag from './AdminStatusTag.vue'

enableAutoUnmount(afterEach)

describe('Admin page hierarchy', () => {
  it('keeps the action beside the title and the description in its own row', () => {
    const wrapper = mount(AdminPageHeader, {
      props: { title: '任务管理', description: '筛选并查看任务。' },
      slots: { actions: '<button>刷新</button>' },
    })
    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(wrapper.find('.admin-page-header > div > span').exists()).toBe(false)
    expect(wrapper.get('.admin-page-header__actions').element.nextElementSibling).toBe(wrapper.get('p').element)
  })

  it('omits empty description and action areas', () => {
    const wrapper = mount(AdminPageHeader, { props: { title: '设置' } })
    expect(wrapper.find('p').exists()).toBe(false)
    expect(wrapper.find('.admin-page-header__actions').exists()).toBe(false)
  })
})

describe.each(['zh-CN', 'en-US'])('Admin status semantics in %s', locale => {
  it.each([
    ['queued', 'default'], ['cancelled', 'default'], ['running', 'info'],
    ['completed', 'success'], ['failed', 'error'], ['cancelling', 'warning'], ['interrupted', 'warning'],
  ] as const)('displays %s as %s with a readable label', (status, type) => {
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(AdminStatusTag, { props: { status }, global: { plugins: [i18n] } })
    expect(wrapper.getComponent(NTag).props('type')).toBe(type)
    expect(wrapper.text()).toBe(i18n.global.t(`task.status.${status}`))
  })
})
