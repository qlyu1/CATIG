import type { components } from '@/api/generated/contract'
import { apiFetch } from '@/api/http'

export type ExpressionContext = components['schemas']['ExpressionContext']
export type Species = components['schemas']['Species']
export type ExpressionContextGroup = ExpressionContext['group']

export function searchExpressionContexts(
  species: Species,
  query = '',
  signal?: AbortSignal,
  limit = 2_000,
): Promise<components['schemas']['ExpressionContextSearchResponse']> {
  const parameters = new URLSearchParams({ species, query, limit: String(limit) })
  return apiFetch<components['schemas']['ExpressionContextSearchResponse']>(
    `/api/v1/expression-contexts?${parameters.toString()}`,
    {
    signal: signal ?? null,
    },
  )
}
