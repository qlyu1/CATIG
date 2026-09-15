import type { TaskArtifact } from '@/services/tasks'

export const MAX_ARTIFACT_PREVIEW_BYTES = 1024 * 1024

const PREVIEWABLE_MEDIA_TYPES = new Set([
  'application/json',
  'text/csv',
  'text/plain',
  'text/tab-separated-values',
])

export function isArtifactPreviewable(artifact: TaskArtifact): boolean {
  return (
    PREVIEWABLE_MEDIA_TYPES.has(artifact.media_type) &&
    artifact.size_bytes <= MAX_ARTIFACT_PREVIEW_BYTES
  )
}

export function formatArtifactPreview(content: string, mediaType: string): string {
  if (mediaType !== 'application/json') return content

  try {
    return JSON.stringify(JSON.parse(content), null, 2)
  } catch {
    return content
  }
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function fileFormatLabel(artifact: TaskArtifact): string {
  const extension = artifact.filename.split('.').pop()
  if (extension && extension.length <= 5) return extension.toUpperCase()
  if (artifact.media_type === 'application/json') return 'JSON'
  return 'FILE'
}

export function fileFormatTone(
  artifact: TaskArtifact,
): 'json' | 'csv' | 'tsv' | 'text' | 'default' {
  if (artifact.media_type === 'application/json') return 'json'
  if (artifact.media_type === 'text/csv') return 'csv'
  if (artifact.media_type === 'text/tab-separated-values') return 'tsv'
  if (artifact.media_type === 'text/plain') return 'text'
  return 'default'
}
