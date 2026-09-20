import type { DesignTaskSnapshot } from '@/services/tasks'

const DATABASE_NAME = 'vivo-sgrna-v2'
const DATABASE_VERSION = 3
const DRAFT_STORE = 'design-drafts'
const TASK_CREDENTIAL_STORE = 'task-credentials'
const TASK_HISTORY_STORE = 'task-history'
const DRAFT_FALLBACK_PREFIX = 'vivo-sgrna-v2:draft:'

export interface StoredTaskCredential {
  taskId: string
  accessToken: string
  savedAt: string
}

export interface StoredTaskHistoryItem {
  snapshot: DesignTaskSnapshot
  savedAt: string
}

let databasePromise: Promise<IDBDatabase> | undefined

function openDatabase(): Promise<IDBDatabase> {
  if (databasePromise) return databasePromise

  databasePromise = new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE_NAME, DATABASE_VERSION)
    request.onupgradeneeded = (event) => {
      const database = request.result
      if (!database.objectStoreNames.contains(DRAFT_STORE)) database.createObjectStore(DRAFT_STORE)
      if (!database.objectStoreNames.contains(TASK_CREDENTIAL_STORE)) {
        database.createObjectStore(TASK_CREDENTIAL_STORE)
      }
      if (!database.objectStoreNames.contains(TASK_HISTORY_STORE)) {
        database.createObjectStore(TASK_HISTORY_STORE)
      }
      if (event.oldVersion < 3 && database.objectStoreNames.contains(TASK_CREDENTIAL_STORE)) {
        const store = request.transaction?.objectStore(TASK_CREDENTIAL_STORE)
        const cursorRequest = store?.openCursor()
        if (cursorRequest) {
          cursorRequest.onsuccess = () => {
            const cursor = cursorRequest.result
            if (!cursor) return
            const value = cursor.value as StoredTaskCredential & { idempotencyKey?: string }
            if (value.idempotencyKey) {
              cursor.update({
                taskId: value.taskId,
                accessToken: value.accessToken,
                savedAt: value.savedAt,
              } satisfies StoredTaskCredential)
            }
            cursor.continue()
          }
        }
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => {
      databasePromise = undefined
      reject(request.error ?? new Error('IndexedDB could not be opened'))
    }
    request.onblocked = () => {
      databasePromise = undefined
      reject(new Error('IndexedDB upgrade is blocked by another tab'))
    }
  })
  return databasePromise
}

async function readValue<T>(storeName: string, key: string): Promise<T | undefined> {
  const database = await openDatabase()
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(storeName, 'readonly')
    const request = transaction.objectStore(storeName).get(key)
    request.onsuccess = () => resolve(request.result as T | undefined)
    request.onerror = () => reject(request.error ?? new Error('IndexedDB value could not be read'))
  })
}

async function writeValue(storeName: string, key: string, value: unknown): Promise<void> {
  const database = await openDatabase()
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(storeName, 'readwrite')
    transaction.objectStore(storeName).put(value, key)
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('IndexedDB value could not be saved'))
    transaction.onabort = () => reject(transaction.error ?? new Error('IndexedDB transaction was aborted'))
  })
}

async function listValues<T>(storeName: string): Promise<T[]> {
  const database = await openDatabase()
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(storeName, 'readonly')
    const request = transaction.objectStore(storeName).getAll()
    request.onsuccess = () => resolve(request.result as T[])
    request.onerror = () => reject(request.error ?? new Error('IndexedDB values could not be read'))
  })
}

export async function readDesignDraft<T>(draftId: string): Promise<T | undefined> {
  let indexedValue: T | undefined
  try {
    indexedValue = await readValue<T>(DRAFT_STORE, draftId)
  } catch {
    indexedValue = undefined
  }
  try {
    const value = window.localStorage.getItem(`${DRAFT_FALLBACK_PREFIX}${draftId}`)
    const fallbackValue = value ? (JSON.parse(value) as T) : undefined
    if (!indexedValue) return fallbackValue
    if (!fallbackValue || typeof indexedValue !== 'object' || typeof fallbackValue !== 'object') {
      return indexedValue
    }
    const indexedUpdatedAt = (indexedValue as { updatedAt?: string }).updatedAt ?? ''
    const fallbackUpdatedAt = (fallbackValue as { updatedAt?: string }).updatedAt ?? ''
    return fallbackUpdatedAt > indexedUpdatedAt ? fallbackValue : indexedValue
  } catch {
    return indexedValue
  }
}

export async function saveDesignDraft(draftId: string, draft: unknown): Promise<void> {
  try {
    await writeValue(DRAFT_STORE, draftId, draft)
  } catch (error) {
    try {
      window.localStorage.setItem(`${DRAFT_FALLBACK_PREFIX}${draftId}`, JSON.stringify(draft))
    } catch {
      throw error
    }
  }
}

export function readTaskCredential(taskId: string): Promise<StoredTaskCredential | undefined> {
  return readValue<StoredTaskCredential>(TASK_CREDENTIAL_STORE, taskId)
}

export function listTaskCredentials(): Promise<StoredTaskCredential[]> {
  return listValues<StoredTaskCredential>(TASK_CREDENTIAL_STORE)
}

export async function saveTaskAccess(
  credential: StoredTaskCredential,
  snapshot: DesignTaskSnapshot,
): Promise<void> {
  const database = await openDatabase()
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(
      [TASK_CREDENTIAL_STORE, TASK_HISTORY_STORE],
      'readwrite',
    )
    transaction.objectStore(TASK_CREDENTIAL_STORE).put(credential, credential.taskId)
    transaction.objectStore(TASK_HISTORY_STORE).put(
      { snapshot, savedAt: new Date().toISOString() } satisfies StoredTaskHistoryItem,
      snapshot.id,
    )
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('Task access could not be saved'))
    transaction.onabort = () => reject(transaction.error ?? new Error('Task access save was aborted'))
  })
}

export function listTaskHistory(): Promise<StoredTaskHistoryItem[]> {
  return listValues<StoredTaskHistoryItem>(TASK_HISTORY_STORE)
}

export function saveTaskHistory(snapshot: DesignTaskSnapshot): Promise<void> {
  const item: StoredTaskHistoryItem = { snapshot, savedAt: new Date().toISOString() }
  return writeValue(TASK_HISTORY_STORE, snapshot.id, item)
}

export async function removeLocalTask(taskId: string): Promise<void> {
  const database = await openDatabase()
  return new Promise((resolve, reject) => {
    const transaction = database.transaction([TASK_CREDENTIAL_STORE, TASK_HISTORY_STORE], 'readwrite')
    transaction.objectStore(TASK_CREDENTIAL_STORE).delete(taskId)
    transaction.objectStore(TASK_HISTORY_STORE).delete(taskId)
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('Local task could not be removed'))
    transaction.onabort = () => reject(transaction.error ?? new Error('Local task removal was aborted'))
  })
}
