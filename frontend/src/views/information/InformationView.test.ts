import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import { createMemoryHistory, createRouter } from 'vue-router'

import { EXAMPLE_GENES } from '@/constants/designExamples'
import ExampleProjects from '@/components/information/ExampleProjects.vue'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import { routes } from '@/router/routes'
import { getCapabilities } from '@/services/capabilities'
import { designCapabilities } from '@/test/designCapabilities'
import { copyText } from '@/utils/clipboard'
import InformationView from './InformationView.vue'
import ContactView from './ContactView.vue'

vi.mock('@/services/capabilities', () => ({ getCapabilities: vi.fn() }))
vi.mock('@/services/examples', () => ({ getExamples: vi.fn().mockResolvedValue({ items: [] }) }))
vi.mock('@/utils/clipboard', () => ({ copyText: vi.fn() }))
enableAutoUnmount(afterEach)

const pages = ['methods', 'help', 'license', 'privacy', 'contact'] as const
async function render(page: typeof pages[number], locale = 'zh-CN') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      ...routes[0]!.children!.filter(route => pages.some(page => page === route.name)),
      { path: '/design', name: 'design', component: { template: '<div />' } },
    ].map(route => ({ ...route, path: route.path.startsWith('/') ? route.path : `/${route.path}` })),
  })
  const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
  await router.push({ name: page })
  const wrapper = mount({ template: '<RouterView />' }, {
    global: { plugins: [router, i18n], stubs: { RouterLink: false, RouterView: false } },
  })
  await flushPromises()
  return { wrapper, router, i18n }
}

beforeEach(() => {
  vi.mocked(getCapabilities).mockReset().mockResolvedValue(designCapabilities)
  vi.mocked(copyText).mockReset().mockResolvedValue(true)
})

describe.each(['zh-CN', 'en-US'])('public information in %s', locale => {
  it('separates public examples from the guide and omits implementation commentary', async () => {
    const { wrapper } = await render('help', locale)
    expect(wrapper.get('.information-content').findComponent(ExampleProjects).exists()).toBe(true)
    expect(wrapper.get('.information-article').findComponent(ExampleProjects).exists()).toBe(false)
    expect(wrapper.get('.information-article').find('.template-downloads').exists()).toBe(true)
    const prose = wrapper.get('.information-prose')
    expect(prose.element.firstElementChild?.tagName).toBe('H2')
    expect(prose.text()).not.toMatch(/页首的「查看示例结果」|该区域不显示|不会加入你的本地任务列表|not added to your local task history|hidden until examples are published/)
    expect(prose.text()).toContain(locale === 'zh-CN' ? '低活性不触发回退' : 'low activity does not')
  })

  it('describes verified data handling without maintenance notes or placeholders', async () => {
    const { wrapper } = await render('privacy', locale)
    expect(wrapper.get('h1').text()).toBe(locale === 'zh-CN' ? '隐私与数据使用说明' : 'Privacy and data use')
    const prose = wrapper.get('.information-prose')
    expect(prose.findAll('h2')).toHaveLength(4)
    expect(prose.find('blockquote').exists()).toBe(false)
    expect(prose.text()).not.toMatch(/待确认|待运营方确认|待填写|当前项目配置|同步更新|to be confirmed|current project configuration|deployment settings change|\bTBD\b|\bTODO\b/i)
    const required = locale === 'zh-CN'
      ? ['最后更新时间超过 30 天', '每日自动清理', '02:00', 'UTC+8', '文件清理失败会在后续每日清理时自动重试', '10 MB', '3 个文件',
        '手动备份未配置按时间自动删除', '部署服务器的数据目录', '网易 163', '查看任务状态和参数', '已发送邮件',
        '任务列表不公开展示', '个人身份或临床敏感信息', '仅移除本地记录不会删除服务端任务', '无需联系管理员']
      : ['last update is more than 30 days old', 'removed daily', '02:00', 'UTC+8', 'failed file removal is retried during subsequent daily cleanups', '10 MB', '3 files per container',
        'manual backups have no configured time-based automatic deletion', "server's data directory", 'NetEase 163', 'view task status and parameters', 'sent emails',
        'Task lists are not publicly displayed', 'personally identifying or sensitive clinical information', 'removing only a local record does not delete server-side tasks', 'without contacting an administrator']
    for (const text of required) expect(prose.text()).toContain(text)
    expect(prose.text()).toMatch(/Cookie|cookies/)
    expect(prose.get('a[href="/contact"]').text()).toBe('Contact')
    expect(prose.get('a[href="mailto:qlyu@cqu.edu.cn"]').text()).toBe('qlyu@cqu.edu.cn')
    expect(getCapabilities).not.toHaveBeenCalled()
  })

  it.each(['human', 'mouse'] as const)('copies the %s example as plain genes without the CSV header', async species => {
    const { wrapper, i18n } = await render('help', locale)
    const button = wrapper.get(`button[data-copy-species="${species}"]`)
    await button.trigger('click')
    await flushPromises()
    expect(copyText).toHaveBeenCalledExactlyOnceWith(EXAMPLE_GENES[species].join('\n'))
    expect(button.text()).toBe(i18n.global.t('publicPages.copied'))
    expect(wrapper.find('.template-manual').exists()).toBe(false)
    expect(wrapper.findAll('.template-downloads a[download]')).toHaveLength(2)
  })

  it.each(pages.filter(page => page !== 'contact'))('renders %s anonymously with working section and related-page links', async page => {
    const { wrapper, router } = await render(page, locale)
    expect(router.currentRoute.value.meta.requiresAdmin).not.toBe(true)
    expect(wrapper.findComponent(InformationView).exists()).toBe(true)
    expect(wrapper.get('.information-page').classes().includes('information-page--methods')).toBe(page === 'methods')
    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('publicPages.')
    const links = wrapper.findAll('.information-sidebar a')
    expect(links.length).toBeGreaterThanOrEqual(3)
    for (const link of links) {
      const hash = link.attributes('href')!.split('#')[1]
      expect(wrapper.find(`#${hash}`).exists()).toBe(true)
    }
    await links[1]!.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.hash).toBe('#section-2')
    expect(links[1]!.attributes('aria-current')).toBe('location')
    expect(wrapper.findAll('.information-related a').length).toBeGreaterThanOrEqual(3)
  })

  it('presents Contact as a standalone page with institutional details and support sections', async () => {
    const { wrapper, router, i18n } = await render('contact', locale)
    expect(router.currentRoute.value.meta.requiresAdmin).not.toBe(true)
    expect(wrapper.findComponent(ContactView).exists()).toBe(true)
    expect(wrapper.findComponent(InformationView).exists()).toBe(false)
    expect(wrapper.find('.information-sidebar').exists()).toBe(false)
    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(wrapper.get('.contact-identity h2').text()).toBe('Lyu Lab')
    expect(wrapper.get('.contact-identity__content a').attributes('href')).toBe('mailto:qlyu@cqu.edu.cn')
    expect(wrapper.findAll('.contact-enquiries section')).toHaveLength(2)
    expect(wrapper.get('.contact-copy').text()).toContain(locale === 'zh-CN' ? '请勿发送访问令牌' : 'Do not send access tokens')
    expect(wrapper.find('form').exists()).toBe(false)
    expect(getCapabilities).not.toHaveBeenCalled()
    expect(wrapper.findAll('.contact-links a').map(link => link.attributes('href'))).toEqual(['/help', '/license'])
    i18n.global.locale.value = locale === 'zh-CN' ? 'en-US' : 'zh-CN'
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe(locale === 'zh-CN' ? 'Contact and support' : '联系与支持')
    expect(wrapper.get('.contact-identity__content a').text()).toBe('qlyu@cqu.edu.cn')
  })
})

it('switches language and public pages without stale content', async () => {
  const { wrapper, router, i18n } = await render('help')
  expect(wrapper.get('h1').text()).toBe('使用帮助')
  i18n.global.locale.value = 'en-US'
  await flushPromises()
  expect(wrapper.get('h1').text()).toBe('Using CATIG')
  await wrapper.get('.information-prose a[href="/methods"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.name).toBe('methods')
  expect(wrapper.get('h1').text()).toBe('Methods and design rationale')
  expect(wrapper.find('.template-downloads').exists()).toBe(false)
})

it('provides species-specific, single-column CSV templates using existing examples', async () => {
  const { wrapper } = await render('help')
  for (const species of ['human', 'mouse'] as const) {
    const link = wrapper.get(`a[download="vivo-sgrna-${species}-genes.csv"]`)
    const csv = decodeURIComponent(link.attributes('href')!.split(',')[1]!)
    expect(csv).toBe(`gene\n${EXAMPLE_GENES[species].join('\n')}\n`)
  }
  expect(getCapabilities).not.toHaveBeenCalled()
})

it('keeps Methods readable when versions are unavailable and supports retry', async () => {
  vi.mocked(getCapabilities).mockRejectedValueOnce(new Error('unavailable'))
  const { wrapper } = await render('methods')
  expect(wrapper.get('.information-prose').text()).toContain('FANTOM')
  expect(wrapper.get('.resource-versions').text()).toContain('暂时无法读取')
  await wrapper.get('.resource-versions button').trigger('click')
  await flushPromises()
  expect(wrapper.get('.resource-versions').text()).toContain(designCapabilities.reference_release_id)
})

it('offers a selectable list when clipboard access fails', async () => {
  vi.mocked(copyText).mockResolvedValueOnce(false)
  const { wrapper } = await render('help')
  await wrapper.get('button[data-copy-species="mouse"]').trigger('click')
  await flushPromises()
  expect(wrapper.get('.template-manual [role="status"]').text()).toContain('手动复制')
  const input = wrapper.get<HTMLTextAreaElement>('.template-manual textarea')
  expect(input.element.readOnly).toBe(true)
  expect(input.element.value).toBe(EXAMPLE_GENES.mouse.join('\n'))
  expect(wrapper.get('button[data-copy-species="mouse"]').text()).toBe('复制')
})

it('waits for copying to finish and prevents concurrent clipboard writes', async () => {
  let finish!: (value: boolean) => void
  vi.mocked(copyText).mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  const { wrapper } = await render('help')
  await wrapper.get('button[data-copy-species="human"]').trigger('click')
  expect(wrapper.get<HTMLButtonElement>('button[data-copy-species="mouse"]').element.disabled).toBe(true)
  expect(wrapper.get('button[data-copy-species="human"]').text()).not.toContain('已复制')
  finish(true)
  await flushPromises()
  expect(wrapper.get('button[data-copy-species="human"]').text()).toBe('已复制')
  expect(wrapper.get<HTMLButtonElement>('button[data-copy-species="mouse"]').element.disabled).toBe(false)
})

it('renders the contact email directly from Markdown without i18n compilation errors', async () => {
  const { wrapper } = await render('contact')
  expect(wrapper.get('.contact-identity__content a[href="mailto:qlyu@cqu.edu.cn"]').text()).toBe('qlyu@cqu.edu.cn')
  expect(wrapper.text()).toContain('Medical Research Center')
})

it('opens Privacy from a Markdown link and keeps language switching on the same page', async () => {
  const { wrapper, router, i18n } = await render('contact')
  await wrapper.get('.contact-copy a[href="/privacy"]').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.name).toBe('privacy')
  expect(wrapper.get('h1').text()).toBe('隐私与数据使用说明')
  i18n.global.locale.value = 'en-US'
  await flushPromises()
  expect(wrapper.get('h1').text()).toBe('Privacy and data use')
})
