import type { components } from '@/api/generated/contract'
import { apiFetch, apiFetchBlob } from '@/api/http'
import type { GeneDesignResult, GeneResultPage, ResultGeneStatus } from '@/services/tasks'

export type PublicExampleDetail = components['schemas']['PublicExampleDetail']
export type PublicExampleList = components['schemas']['PublicExampleList']

const base = (taskId: string) => `/api/v1/examples/${encodeURIComponent(taskId)}`
const options = (signal?: AbortSignal): RequestInit => ({ signal: signal ?? null, credentials: 'omit', cache: 'no-store' })

export function getExamples(signal?: AbortSignal): Promise<PublicExampleList> {
  return apiFetch('/api/v1/examples', options(signal))
}
export function getExample(taskId: string, signal?: AbortSignal): Promise<PublicExampleDetail> {
  return apiFetch(base(taskId), options(signal))
}
export function getExampleGenes(taskId: string, query: {
  q: string; status: ResultGeneStatus; page: number; pageSize: number
}, signal?: AbortSignal): Promise<GeneResultPage> {
  const params = new URLSearchParams({ q: query.q, status: query.status, page: String(query.page), page_size: String(query.pageSize) })
  return apiFetch(`${base(taskId)}/result/genes?${params}`, options(signal))
}
export function getExampleGene(taskId: string, geneId: string, signal?: AbortSignal): Promise<GeneDesignResult> {
  return apiFetch(`${base(taskId)}/result/genes/${encodeURIComponent(geneId)}`, options(signal))
}
export function exportExampleCsv(taskId: string, kind: 'genes' | 'guides', includeBackups: boolean, signal?: AbortSignal): Promise<Blob> {
  return apiFetchBlob(`${base(taskId)}/result/export?${new URLSearchParams({ kind, include_backups: String(includeBackups) })}`, options(signal))
}
export function downloadExampleArchive(taskId: string, signal?: AbortSignal): Promise<Blob> {
  return apiFetchBlob(`${base(taskId)}/archive`, options(signal))
}
