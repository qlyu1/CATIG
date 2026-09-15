import { computed, ref } from 'vue'

import {
  listTaskCredentials,
  listTaskHistory,
  saveTaskHistory,
  type StoredTaskHistoryItem,
} from '@/services/browserStorage'
import { getDesignTask } from '@/services/tasks'

export function useLocalTaskHistory() {
  const items = ref<StoredTaskHistoryItem[]>([])
  const loading = ref(false)
  const errorCode = ref<string | null>(null)

  const sortedItems = computed(() =>
    [...items.value].sort(
      (left, right) =>
        Date.parse(right.snapshot.updated_at) - Date.parse(left.snapshot.updated_at),
    ),
  )

  async function load(): Promise<void> {
    if (loading.value) return
    loading.value = true
    errorCode.value = null
    try {
      await backfillExistingCredentials()
      items.value = await listTaskHistory()
    } catch {
      errorCode.value = 'LOCAL_HISTORY_UNAVAILABLE'
    } finally {
      loading.value = false
    }
  }

  async function backfillExistingCredentials(): Promise<void> {
    const [history, credentials] = await Promise.all([listTaskHistory(), listTaskCredentials()])
    const knownTaskIds = new Set(history.map((item) => item.snapshot.id))
    const missingCredentials = credentials.filter((credential) => !knownTaskIds.has(credential.taskId))
    if (missingCredentials.length === 0) return

    const results = await Promise.allSettled(
      missingCredentials.map((credential) =>
        getDesignTask(credential.taskId, credential.accessToken),
      ),
    )
    await Promise.all(
      results.flatMap((result) =>
        result.status === 'fulfilled' ? [saveTaskHistory(result.value)] : [],
      ),
    )
  }

  return {
    items: sortedItems,
    loading,
    errorCode,
    load,
  }
}
