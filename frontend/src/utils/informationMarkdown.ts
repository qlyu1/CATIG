import MarkdownIt from 'markdown-it'

// Only bundled documentation is rendered here, never user input. Raw HTML is
// disabled; markdown-it also rejects unsafe URL protocols such as javascript:.
const markdown = new MarkdownIt({ html: false, linkify: false })
markdown.renderer.rules.link_open = (tokens, index, options, _env, renderer) => {
  const token = tokens[index]!
  const href = String(token.attrGet('href') ?? '')
  if (/^\/help\/examples\/[a-z0-9-]+\.csv$/.test(href)) {
    token.attrSet('download', href.slice(href.lastIndexOf('/') + 1))
  }
  if (/^https?:\/\//i.test(href) || /^\/help\/(zh-CN|en-US)\/[a-z0-9-]+\.png$/.test(href)) {
    token.attrSet('target', '_blank')
    token.attrSet('rel', 'noopener noreferrer')
  }
  return renderer.renderToken(tokens, index, options)
}

const renderImage = markdown.renderer.rules.image!
markdown.renderer.rules.image = (tokens, index, options, env, renderer) => {
  tokens[index]!.attrSet('loading', 'lazy')
  tokens[index]!.attrSet('decoding', 'async')
  return renderImage(tokens, index, options, env, renderer)
}

export function renderInformationMarkdown(source: string) {
  const tokens = markdown.parse(source, {})
  if (tokens[0]?.type !== 'heading_open' || tokens[0]?.tag !== 'h1'
    || tokens[3]?.type !== 'paragraph_open') {
    throw new Error('Public documentation requires a level-one title followed by an introductory paragraph')
  }
  const title = tokens[1]!.content
  const description = tokens[4]!.content
  const body = tokens.slice(6)
  const headings: { id: string, title: string }[] = []
  const sectionStarts: number[] = []
  body.forEach((token, index) => {
    if (token.type !== 'heading_open' || token.tag !== 'h2') return
    const id = `section-${headings.length + 1}`
    token.attrSet('id', id)
    headings.push({ id, title: body[index + 1]!.content })
    sectionStarts.push(index)
  })
  const sections = headings.map((heading, index) => ({
    ...heading,
    html: markdown.renderer.render(body.slice(sectionStarts[index]! + 3, sectionStarts[index + 1]), markdown.options, {}),
  }))
  return { title, description, headings, sections, html: markdown.renderer.render(body, markdown.options, {}) }
}
