import type { components } from '@/api/generated/contract'
import { apiFetch } from '@/api/http'

export type DesignPreflightRequest = components['schemas']['DesignPreflightRequest']
export type DesignPreflightResponse = components['schemas']['DesignPreflightResponse']

export function runDesignPreflight(
  input: DesignPreflightRequest,
  signal?: AbortSignal,
): Promise<DesignPreflightResponse> {
  return apiFetch<DesignPreflightResponse>('/api/v1/preflights', {
    method: 'POST',
    body: JSON.stringify(input),
    signal: signal ?? null,
  })
}
