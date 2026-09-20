import { computed, ref } from 'vue'

import { getApiErrorCode } from '@/api/http'

import {
  listTaskCredentials,
  listTaskHistory,
  saveTaskHistory,
  readTaskCredential,
  removeLocalTask,
  type StoredTaskHistoryItem,
} from '@/services/browserStorage'
import { deleteDesignTask, getDesignTask } from '@/services/tasks'

export function useLocalTaskHistory() {
  const items = ref<StoredTaskHistoryItem[]>([])
  const loading = ref(false)
  const errorCode = ref<string | null>(null)
  const deletingTaskId = ref<string | null>(null)
  const deletionErrorCode = ref<string | null>(null)
  const deletedOnServer = new Set<string>()

  const sortedItems = computed(() =>
    [...items.value].sort(
      (left, right) =>
        Date.parse(right.snapshot.updated_at) - Date.parse(left.snapshot.updated_at),
    ),
  )

  async function load(): Promise<void> {
    if (loading.value || deletingTaskId.value) return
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

  async function remove(taskId: string, localOnly = false): Promise<boolean> {
    if (deletingTaskId.value || loading.value) return false
    deletingTaskId.value = taskId
    deletionErrorCode.value = null
    try {
      if (!localOnly && !deletedOnServer.has(taskId)) {
        const credential = await readTaskCredential(taskId)
        if (!credential) {
          deletionErrorCode.value = 'TASK_ACCESS_REQUIRED'
          return false
        }
        await deleteDesignTask(taskId, credential.accessToken)
        deletedOnServer.add(taskId)
      }
      try {
        await removeLocalTask(taskId)
      } catch {
        deletionErrorCode.value = 'LOCAL_TASK_REMOVE_FAILED'
        return false
      }
      items.value = items.value.filter(item => item.snapshot.id !== taskId)
      return true
    } catch (error) {
      deletionErrorCode.value = getApiErrorCode(error)
      return false
    } finally {
      deletingTaskId.value = null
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
    deletingTaskId,
    deletionErrorCode,
    remove,
    load,
  }
}
