import type { components } from '@/api/generated/contract'
import { apiFetch, apiFetchBlob, apiFetchEmpty } from '@/api/http'

export type DesignSpecification = components['schemas']['DesignSpecification']
export type DesignTaskAccepted = components['schemas']['DesignTaskAcceptedResponse']
export type DesignTaskSnapshot = components['schemas']['DesignTaskSnapshot']
export type DesignResult = components['schemas']['DesignResultDocument']
export type ResultOverview = components['schemas']['ResultOverview']
export type GeneResultRow = components['schemas']['GeneResultRow']
export type GeneResultPage = components['schemas']['GeneResultPage']
export type ResultGeneStatus = 'all' | GeneResultRow['status']
export type GeneDesignResult = components['schemas']['GeneDesignResult']
export type QcDocument = components['schemas']['QcDocument']
export type TaskArtifact = components['schemas']['TaskArtifactSummary']
export type TaskDiagnostic = components['schemas']['TaskDiagnosticResponse']

export function submitDesignTask(
  specification: DesignSpecification,
  idempotencyKey: string,
  signal?: AbortSignal,
): Promise<DesignTaskAccepted> {
  return apiFetch<DesignTaskAccepted>('/api/v1/design-tasks', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(specification),
    signal: signal ?? null,
  })
}

export function getDesignTask(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<DesignTaskSnapshot> {
  return apiFetch<DesignTaskSnapshot>(`/api/v1/design-tasks/${encodeURIComponent(taskId)}`, {
    headers: { Authorization: `Task ${taskAccessToken}` },
    signal: signal ?? null,
  })
}

export function deleteDesignTask(taskId: string, taskAccessToken: string): Promise<void> {
  return apiFetchEmpty(`/api/v1/design-tasks/${encodeURIComponent(taskId)}`, {
    method: 'DELETE',
    headers: { Authorization: `Task ${taskAccessToken}` },
  })
}

export function cancelDesignTask(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<DesignTaskSnapshot> {
  return apiFetch<DesignTaskSnapshot>(
    `/api/v1/design-tasks/${encodeURIComponent(taskId)}/cancel`,
    {
      method: 'POST',
      headers: { Authorization: `Task ${taskAccessToken}` },
      signal: signal ?? null,
    },
  )
}

export function retryDesignTask(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<DesignTaskSnapshot> {
  return apiFetch<DesignTaskSnapshot>(
    `/api/v1/design-tasks/${encodeURIComponent(taskId)}/retry`,
    {
      method: 'POST',
      headers: { Authorization: `Task ${taskAccessToken}` },
      signal: signal ?? null,
    },
  )
}

export function getDesignTaskDiagnostic(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<TaskDiagnostic> {
  return apiFetch<TaskDiagnostic>(
    `/api/v1/design-tasks/${encodeURIComponent(taskId)}/diagnostic`,
    {
      headers: { Authorization: `Task ${taskAccessToken}` },
      signal: signal ?? null,
    },
  )
}

export function getDesignResult(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<ResultOverview> {
  return apiFetch<ResultOverview>(`/api/v1/design-tasks/${encodeURIComponent(taskId)}/result/overview`, {
    headers: { Authorization: `Task ${taskAccessToken}` },
    signal: signal ?? null,
  })
}

export function getResultGenes(taskId: string, token: string, query: {
  q: string; status: ResultGeneStatus; page: number; pageSize: number
}, signal?: AbortSignal): Promise<GeneResultPage> {
  const params = new URLSearchParams({ q: query.q, status: query.status, page: String(query.page), page_size: String(query.pageSize) })
  return apiFetch(`/api/v1/design-tasks/${encodeURIComponent(taskId)}/result/genes?${params}`, {
    headers: { Authorization: `Task ${token}` }, signal: signal ?? null,
  })
}

export function getResultGene(taskId: string, token: string, geneId: string, signal?: AbortSignal): Promise<GeneDesignResult> {
  return apiFetch(`/api/v1/design-tasks/${encodeURIComponent(taskId)}/result/genes/${encodeURIComponent(geneId)}`, {
    headers: { Authorization: `Task ${token}` }, signal: signal ?? null,
  })
}

export function exportResultCsv(taskId: string, token: string, kind: 'genes' | 'guides', includeBackups: boolean, signal?: AbortSignal): Promise<Blob> {
  const params = new URLSearchParams({ kind, include_backups: String(includeBackups) })
  return apiFetchBlob(`/api/v1/design-tasks/${encodeURIComponent(taskId)}/result/export?${params}`, {
    headers: { Authorization: `Task ${token}` }, signal: signal ?? null,
  })
}

export function getDesignQc(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<QcDocument> {
  return apiFetch<QcDocument>(`/api/v1/design-tasks/${encodeURIComponent(taskId)}/qc`, {
    headers: { Authorization: `Task ${taskAccessToken}` },
    signal: signal ?? null,
  })
}

export async function getDesignArtifacts(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<TaskArtifact[]> {
  const response = await apiFetch<components['schemas']['TaskArtifactListResponse']>(
    `/api/v1/design-tasks/${encodeURIComponent(taskId)}/artifacts`,
    {
      headers: { Authorization: `Task ${taskAccessToken}` },
      signal: signal ?? null,
    },
  )
  return response.items
}

export function downloadDesignArchive(
  taskId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<Blob> {
  return apiFetchBlob(`/api/v1/design-tasks/${encodeURIComponent(taskId)}/archive`, {
    headers: { Authorization: `Task ${taskAccessToken}` },
    signal: signal ?? null,
  })
}

export function downloadDesignArtifact(
  taskId: string,
  artifactId: string,
  taskAccessToken: string,
  signal?: AbortSignal,
): Promise<Blob> {
  return apiFetchBlob(
    `/api/v1/design-tasks/${encodeURIComponent(taskId)}/artifacts/${encodeURIComponent(artifactId)}`,
    {
      headers: { Authorization: `Task ${taskAccessToken}` },
      signal: signal ?? null,
    },
  )
}
