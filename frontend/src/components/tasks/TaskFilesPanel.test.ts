import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { TaskArtifact } from '@/services/tasks'
import TaskFilesPanel from './TaskFilesPanel.vue'

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string) => key,
    te: () => true,
  }),
}))

function artifact(overrides: Partial<TaskArtifact> = {}): TaskArtifact {
  return {
    id: 'art_result',
    key: 'result',
    category: 'result',
    filename: 'result.json',
    media_type: 'application/json',
    size_bytes: 2048,
    sha256: 'a'.repeat(64),
    created_at: '2026-09-03T00:00:00Z',
    ...overrides,
  }
}

function mountPanel(artifacts = [artifact()]) {
  return mount(TaskFilesPanel, {
    attachTo: document.body,
    props: {
      artifacts,
      downloadingArtifactId: null,
      downloadingArchive: false,
      archiveErrorCode: null,
      previewArtifact: null,
      previewContent: '',
      previewLoading: false,
      previewErrorCode: null,
    },
    global: {
      mocks: {
        $t: (key: string) => {
          const labels: Record<string, string> = {
            'task.results.files.preview': 'Preview',
            'task.results.files.download': 'Download',
          }
          return labels[key] ?? key
        },
      },
    },
  })
}

describe('TaskFilesPanel', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('renders compact metadata without exposing the artifact hash', async () => {
    const item = artifact()
    const wrapper = mountPanel([item])

    expect(wrapper.text()).toContain('result.json')
    expect(wrapper.text()).toContain('2.0 KB')
    expect(wrapper.text()).not.toContain(item.sha256)
    expect(wrapper.text()).not.toContain('SHA-256')

    const previewButton = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Preview'))
    expect(previewButton).toBeDefined()
    await previewButton!.trigger('click')
    expect(wrapper.emitted('preview')).toEqual([[item]])
  })

  it('offers download only when a text artifact exceeds the preview limit', () => {
    const wrapper = mountPanel([artifact({ size_bytes: 1024 * 1024 + 1 })])

    expect(wrapper.text()).not.toContain('Preview')
    expect(wrapper.text()).toContain('Download')
  })
})
