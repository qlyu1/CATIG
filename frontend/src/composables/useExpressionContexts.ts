import { useDebounceFn } from '@vueuse/core'
import { computed, onUnmounted, ref, toValue, watch, type MaybeRefOrGetter } from 'vue'

import { getApiErrorCode } from '@/api/http'
import {
  searchExpressionContexts,
  type ExpressionContext,
  type ExpressionContextGroup,
  type Species,
} from '@/services/contexts'

export type ExpressionContextFilter = 'all' | ExpressionContextGroup

export function useExpressionContexts(species: MaybeRefOrGetter<Species>) {
  const items = ref<ExpressionContext[]>([])
  const activeGroup = ref<ExpressionContextFilter>('all')
  const loading = ref(false)
  const errorCode = ref<string | null>(null)
  let controller: AbortController | null = null

  const filteredItems = computed(() =>
    activeGroup.value === 'all'
      ? items.value
      : items.value.filter((context) => context.group === activeGroup.value),
  )
  const options = computed(() =>
    filteredItems.value.map((context) => ({
      label: `${context.name} · n=${context.replicate_count}`,
      value: context.id,
    })),
  )
  const counts = computed(() => {
    const value: Record<ExpressionContextFilter, number> = {
      all: items.value.length,
      tissue: 0,
      primary_cell: 0,
      cell_line: 0,
      other: 0,
    }
    for (const context of items.value) value[context.group] += 1
    return value
  })

  watch(
    () => toValue(species),
    () => {
      items.value = []
      activeGroup.value = 'all'
      void load('')
    },
    { immediate: true },
  )

  const search = useDebounceFn((query: string) => load(query), 250)

  function setGroup(group: ExpressionContextFilter): void {
    activeGroup.value = group
  }

  onUnmounted(() => controller?.abort())

  async function load(query: string): Promise<void> {
    controller?.abort()
    controller = new AbortController()
    loading.value = true
    errorCode.value = null
    try {
      const response = await searchExpressionContexts(
        toValue(species),
        query,
        controller.signal,
      )
      items.value = response.items
    } catch (error) {
      if (!(error instanceof DOMException && error.name === 'AbortError')) {
        errorCode.value = getApiErrorCode(error)
      }
    } finally {
      loading.value = false
    }
  }

  return {
    items,
    options,
    loading,
    errorCode,
    search,
    activeGroup,
    setGroup,
    counts,
  }
}
