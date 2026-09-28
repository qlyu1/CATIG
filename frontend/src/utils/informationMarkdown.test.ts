import { describe, expect, it } from 'vitest'

import { renderInformationMarkdown } from './informationMarkdown'

const documents = import.meta.glob<string>('../../../docs/site/*/*.md', {
  query: '?raw', import: 'default', eager: true,
})
const exampleLists = import.meta.glob<string>('../../public/help/examples/*.csv', {
  query: '?raw', import: 'default', eager: true,
})
const screenshots = import.meta.glob('../../public/help/*/*.png', { eager: true })

describe('public Markdown documents', () => {
  it.each(['zh-CN', 'en-US'])('provides independent contact sections from the same Markdown source in %s', locale => {
    const { sections, headings } = renderInformationMarkdown(documents[`../../../docs/site/${locale}/contact.md`]!)
    expect(sections.map(({ id, title }) => ({ id, title }))).toEqual(headings)
    expect(sections).toHaveLength(3)
    expect(sections[0]!.title).toBe('Lyu Lab')
    expect(sections[0]!.html).toContain('mailto:qlyu@cqu.edu.cn')
    expect(sections[0]!.html).toContain('Chongqing General Hospital')
    expect(sections[1]!.html).not.toContain('mailto:')
    expect(sections[2]!.html).toContain('href="/privacy"')
    expect(sections.every(section => !section.html.includes('<h2'))).toBe(true)
  })

  it.each(['zh-CN', 'en-US'])('keeps methods structured and preserves the scientific boundaries in %s', locale => {
    const { html, headings } = renderInformationMarkdown(documents[`../../../docs/site/${locale}/methods.md`]!)
    const page = new DOMParser().parseFromString(html, 'text/html')
    expect(headings).toHaveLength(5)
    expect(page.querySelectorAll('h3')).toHaveLength(4)
    const rows = [...page.querySelectorAll('tbody tr')].map(row => row.textContent)
    expect(rows).toHaveLength(2)
    expect(rows[0]).toMatch(/MANE Select[\s\S]*GENCODE/)
    expect(rows[1]).toMatch(/RefSeq Select[\s\S]*Ensembl/)
    expect(page.querySelector('blockquote')?.textContent).toContain(locale === 'zh-CN' ? '均不触发缺失注释回退' : 'do not trigger missing-annotation fallback')
    const requirements = page.querySelector('h3:last-of-type + ul')
    expect(requirements?.querySelectorAll('li')).toHaveLength(4)
    expect(requirements?.textContent).toMatch(/CFD[\s\S]*MIT[\s\S]*50/)
    expect(requirements?.textContent).toContain('20 bp')
    expect(requirements?.textContent).toContain(locale === 'zh-CN' ? 'spacer 唯一' : 'unique spacers')
    expect(page.querySelectorAll('a[target="_blank"]')).toHaveLength(8)
  })

  it.each(['zh-CN', 'en-US'])('keeps help emphasis semantic and export fields scannable in %s', locale => {
    const { html } = renderInformationMarkdown(documents[`../../../docs/site/${locale}/help.md`]!)
    const page = new DOMParser().parseFromString(html, 'text/html')
    const emphasized = [...page.querySelectorAll('strong')].map(node => node.textContent)
    const expected = locale === 'zh-CN'
      ? ['表达语境', '最低 CAGE 活性（TPM）', '注释回退', '配置设计策略', '删除任务']
      : ['Expression context', 'Minimum CAGE activity (TPM)', 'Annotation fallback', 'Configure strategy', 'Delete a task']
    expect(emphasized).toEqual(expect.arrayContaining(expected))
    expect(page.querySelectorAll('blockquote')).toHaveLength(3)
    expect(page.querySelectorAll('ol > li > p > strong')).toHaveLength(5)
    for (const filename of ['gene_summary.csv', 'guide_details.csv']) {
      expect([...page.querySelectorAll('li > code')].some(node => node.textContent === filename)).toBe(true)
    }
  })

  it.each(['zh-CN', 'en-US'])('provides real, accessible screenshots in %s', locale => {
    const source = documents[`../../../docs/site/${locale}/help.md`]!
    const { html } = renderInformationMarkdown(source)
    const page = new DOMParser().parseFromString(html, 'text/html')
    const images = [...page.querySelectorAll('img')]
    expect(images).toHaveLength(4)
    for (const image of images) {
      const src = image.getAttribute('src')!
      expect(src).toMatch(new RegExp(`^/help/${locale}/[a-z0-9-]+\\.png$`))
      expect(screenshots).toHaveProperty(`../../public${src}`)
      expect(image.alt.length).toBeGreaterThan(15)
      expect(image.getAttribute('loading')).toBe('lazy')
      expect(image.getAttribute('decoding')).toBe('async')
      expect(image.parentElement?.getAttribute('href')).toBe(src)
      expect(image.parentElement?.getAttribute('target')).toBe('_blank')
      expect(image.parentElement?.getAttribute('rel')).toBe('noopener noreferrer')
    }
  })

  it.each(['zh-CN', 'en-US'])('provides matching runnable gene lists and downloads in %s', locale => {
    const source = documents[`../../../docs/site/${locale}/help.md`]!
    const result = renderInformationMarkdown(source)
    const examples = {
      'human-crispri': ['MYH7', 'UPP2', 'ACTB'],
      'mouse-crispri': ['Fgf6', 'Actb', 'Myh7'],
      'human-knockout': ['TP53', 'BRCA1', 'EGFR'],
    }
    for (const [name, genes] of Object.entries(examples)) {
      expect(exampleLists[`../../public/help/examples/${name}.csv`]).toBe(`gene\n${genes.join('\n')}\n`)
      expect(source).toContain(`\n${genes.join('\n')}\n`)
      expect(result.html).toContain(`href="/help/examples/${name}.csv" download="${name}.csv"`)
    }
    expect(source).toContain('CATIG v2 · 0.9.0')
    expect(source).toContain('CANONICAL_TRANSCRIPT_FALLBACK')
    expect(source).toContain('NO_ACTIVE_TSS')
    expect(source).not.toContain('access_token=')
  })

  it('includes every public page in both languages', () => {
    const expected = ['zh-CN', 'en-US'].flatMap(locale =>
      ['methods', 'help', 'license', 'privacy', 'contact'].map(page => `../../../docs/site/${locale}/${page}.md`),
    )
    expect(Object.keys(documents).sort()).toEqual(expected.sort())
  })

  it.each(Object.entries(documents))('renders %s with a title, introduction and matching TOC anchors', (_path, source) => {
    const result = renderInformationMarkdown(source)
    expect(result.title).toBeTruthy()
    expect(result.description).toBeTruthy()
    expect(result.html).not.toContain('<h1')
    expect(result.headings.length).toBeGreaterThanOrEqual(3)
    for (const heading of result.headings) {
      expect(result.html).toContain(`id="${heading.id}"`)
      expect(heading.title).toBeTruthy()
    }
  })

  it('escapes raw HTML and rejects unsafe links', () => {
    const result = renderInformationMarkdown('# Title\n\nIntro\n\n## Body\n\n<script>alert(1)</script>\n\n[bad](javascript:alert(1))')
    expect(result.html).not.toContain('<script>')
    expect(result.html).not.toContain('href="javascript:')
    expect(result.sections[0]!.html).not.toContain('<script>')
    expect(result.sections[0]!.html).not.toContain('href="javascript:')
  })

  it('protects external links and leaves email and internal links usable', () => {
    const result = renderInformationMarkdown('# Title\n\nIntro\n\n[Source](https://example.org) [Help](/help) [Email](mailto:qlyu@cqu.edu.cn)')
    expect(result.html).toContain('target="_blank" rel="noopener noreferrer"')
    expect(result.html).toContain('<a href="/help">Help</a>')
    expect(result.html).toContain('href="mailto:qlyu@cqu.edu.cn"')
  })
})
