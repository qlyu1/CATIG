import type { components } from '@/api/generated/contract'
import { apiFetch, apiFetchBlob, apiFetchEmpty } from '@/api/http'

export type AdminSession = components['schemas']['AdminSessionResponse']
export type AdminDashboard = components['schemas']['AdminDashboardResponse']
export type AdminTask = components['schemas']['AdminTaskSummary']
export type AdminTaskList = components['schemas']['AdminTaskListResponse']
export type AdminTaskDetail = components['schemas']['AdminTaskDetailResponse']
export type AdminArtifact = components['schemas']['TaskArtifactSummary']
export type RuntimeSetting = components['schemas']['RuntimeSetting']
export type RuntimeSettings = components['schemas']['RuntimeSettingsResponse']
export type AdminResource = components['schemas']['AdminResourceSummary']
export type AdminAlgorithm = components['schemas']['AdminAlgorithmSummary']
export type AuditLogList = components['schemas']['AuditLogListResponse']
export type AuditLogItem = components['schemas']['AuditLogItem']
export type AdministratorList = components['schemas']['AdministratorListResponse']
export type Administrator = components['schemas']['AdminIdentity']

const CSRF_COOKIE_NAME = 'vivo_sgrna_admin_session_csrf'

function adminRequest(init: RequestInit = {}): RequestInit {
  return { ...init, credentials: 'include' }
}

function adminWriteRequest(init: RequestInit = {}): RequestInit {
  const csrfToken = readCookie(CSRF_COOKIE_NAME)
  const headers = new Headers(init.headers)
  if (csrfToken) headers.set('X-CSRF-Token', csrfToken)
  return adminRequest({ ...init, headers })
}

export function loginAdmin(username: string, password: string): Promise<AdminSession> {
  return apiFetch<AdminSession>(
    '/api/v1/admin/session',
    adminRequest({
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  )
}

export function getAdminSession(): Promise<AdminSession> {
  return apiFetch<AdminSession>('/api/v1/admin/session', adminRequest())
}

export function logoutAdmin(): Promise<void> {
  return apiFetchEmpty('/api/v1/admin/session', adminWriteRequest({ method: 'DELETE' }))
}

export function getAdminDashboard(): Promise<AdminDashboard> {
  return apiFetch<AdminDashboard>('/api/v1/admin/dashboard', adminRequest())
}

export function getAdminTasks(parameters: {
  page?: number
  pageSize?: number
  status?: string
  query?: string
  isExample?: boolean
} = {}): Promise<AdminTaskList> {
  const query = new URLSearchParams()
  if (parameters.page) query.set('page', String(parameters.page))
  if (parameters.pageSize) query.set('page_size', String(parameters.pageSize))
  if (parameters.status) query.set('status', parameters.status)
  if (parameters.query) query.set('query', parameters.query)
  if (parameters.isExample !== undefined) query.set('is_example', String(parameters.isExample))
  const suffix = query.size > 0 ? `?${query.toString()}` : ''
  return apiFetch<AdminTaskList>(`/api/v1/admin/tasks${suffix}`, adminRequest())
}

export function getAdminTask(taskId: string): Promise<AdminTaskDetail> {
  return apiFetch<AdminTaskDetail>(
    `/api/v1/admin/tasks/${encodeURIComponent(taskId)}`,
    adminRequest(),
  )
}

export function setAdminTaskExample(taskId: string, isExample: boolean): Promise<AdminTask> {
  return apiFetch(`/api/v1/admin/tasks/${encodeURIComponent(taskId)}/example`,
    adminWriteRequest({ method: 'PATCH', body: JSON.stringify({ is_example: isExample }) }))
}

export function cancelAdminTask(taskId: string): Promise<AdminTask> {
  return apiFetch<AdminTask>(
    `/api/v1/admin/tasks/${encodeURIComponent(taskId)}/cancel`,
    adminWriteRequest({ method: 'POST' }),
  )
}

export function retryAdminTask(taskId: string): Promise<AdminTask> {
  return apiFetch<AdminTask>(
    `/api/v1/admin/tasks/${encodeURIComponent(taskId)}/retry`,
    adminWriteRequest({ method: 'POST' }),
  )
}

export function downloadAdminArtifact(taskId: string, artifactId: string): Promise<Blob> {
  return apiFetchBlob(
    `/api/v1/admin/tasks/${encodeURIComponent(taskId)}/artifacts/${encodeURIComponent(artifactId)}`,
    adminRequest(),
  )
}

export function getRuntimeSettings(): Promise<RuntimeSettings> {
  return apiFetch<RuntimeSettings>('/api/v1/admin/settings', adminRequest())
}

export function updateRuntimeSettings(values: Record<string, number>): Promise<RuntimeSettings> {
  return apiFetch<RuntimeSettings>(
    '/api/v1/admin/settings',
    adminWriteRequest({ method: 'PATCH', body: JSON.stringify({ values }) }),
  )
}

export function getAdminResources(): Promise<AdminResource> {
  return apiFetch<AdminResource>('/api/v1/admin/resources', adminRequest())
}

export function getAdminAlgorithms(): Promise<AdminAlgorithm[]> {
  return apiFetch<AdminAlgorithm[]>('/api/v1/admin/algorithms', adminRequest())
}

export function getAuditLogs(page = 1, pageSize = 50): Promise<AuditLogList> {
  return apiFetch<AuditLogList>(
    `/api/v1/admin/audit?page=${page}&page_size=${pageSize}`,
    adminRequest(),
  )
}

export function getAdministrators(): Promise<AdministratorList> {
  return apiFetch<AdministratorList>('/api/v1/admin/administrators', adminRequest())
}

function readCookie(name: string): string | null {
  const prefix = `${encodeURIComponent(name)}=`
  const item = document.cookie.split('; ').find((value) => value.startsWith(prefix))
  return item ? decodeURIComponent(item.slice(prefix.length)) : null
}
