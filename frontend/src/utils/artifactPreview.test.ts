import { describe, expect, it } from 'vitest'

import type { TaskArtifact } from '@/services/tasks'
import {
  MAX_ARTIFACT_PREVIEW_BYTES,
  fileFormatLabel,
  fileFormatTone,
  formatArtifactPreview,
  formatFileSize,
  isArtifactPreviewable,
} from '@/utils/artifactPreview'

function artifact(overrides: Partial<TaskArtifact> = {}): TaskArtifact {
  return {
    id: 'art_test',
    key: 'result',
    category: 'result',
    filename: 'result.json',
    media_type: 'application/json',
    size_bytes: 256,
    sha256: 'a'.repeat(64),
    created_at: '2026-09-03T00:00:00Z',
    ...overrides,
  }
}

describe('artifact preview helpers', () => {
  it('allows supported text artifacts within the preview limit', () => {
    expect(isArtifactPreviewable(artifact())).toBe(true)
    expect(
      isArtifactPreviewable(
        artifact({ media_type: 'text/csv', size_bytes: MAX_ARTIFACT_PREVIEW_BYTES }),
      ),
    ).toBe(true)
  })

  it('rejects oversized and binary artifacts', () => {
    expect(
      isArtifactPreviewable(artifact({ size_bytes: MAX_ARTIFACT_PREVIEW_BYTES + 1 })),
    ).toBe(false)
    expect(isArtifactPreviewable(artifact({ media_type: 'application/zip' }))).toBe(false)
  })

  it('pretty prints valid JSON and preserves ordinary text', () => {
    expect(formatArtifactPreview('{"ready":true}', 'application/json')).toBe(
      '{\n  "ready": true\n}',
    )
    expect(formatArtifactPreview('guide,score\nAAA,1', 'text/csv')).toBe(
      'guide,score\nAAA,1',
    )
  })

  it('formats compact file metadata', () => {
    expect(formatFileSize(1024)).toBe('1.0 KB')
    expect(fileFormatLabel(artifact({ filename: 'selected_library.csv' }))).toBe('CSV')
    expect(fileFormatTone(artifact())).toBe('json')
    expect(fileFormatTone(artifact({ media_type: 'text/csv' }))).toBe('csv')
  })
})
