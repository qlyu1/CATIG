import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { getApiErrorCode } from '@/api/http'
import {
  getAdminSession,
  loginAdmin,
  logoutAdmin,
  type AdminSession,
} from '@/services/admin'

export const useAdminStore = defineStore('admin', () => {
  const session = ref<AdminSession | null>(null)
  const initialized = ref(false)
  const loading = ref(false)
  const errorCode = ref<string | null>(null)
  const isAuthenticated = computed(() => session.value !== null)

  async function ensureSession(): Promise<boolean> {
    if (initialized.value) return isAuthenticated.value
    loading.value = true
    errorCode.value = null
    try {
      session.value = await getAdminSession()
    } catch {
      session.value = null
    } finally {
      initialized.value = true
      loading.value = false
    }
    return isAuthenticated.value
  }

  async function login(username: string, password: string): Promise<boolean> {
    loading.value = true
    errorCode.value = null
    try {
      session.value = await loginAdmin(username, password)
      initialized.value = true
      return true
    } catch (error) {
      session.value = null
      initialized.value = true
      errorCode.value = getApiErrorCode(error)
      return false
    } finally {
      loading.value = false
    }
  }

  async function logout(): Promise<void> {
    loading.value = true
    try {
      await logoutAdmin()
      session.value = null
      initialized.value = true
    } finally {
      loading.value = false
    }
  }

  function invalidate(): void {
    session.value = null
    initialized.value = true
  }

  return {
    session,
    initialized,
    loading,
    errorCode,
    isAuthenticated,
    ensureSession,
    login,
    logout,
    invalidate,
  }
})
