import type { components } from '@/api/generated/contract'
import { apiFetch } from '@/api/http'

export type Capabilities = components['schemas']['CapabilitiesResponse']

export function getCapabilities(signal?: AbortSignal): Promise<Capabilities> {
  return apiFetch<Capabilities>('/api/v1/capabilities', { signal: signal ?? null })
}
