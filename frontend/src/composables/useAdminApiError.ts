import { getApiErrorCode } from '@/api/http'
import { useAdminStore } from '@/stores/admin'
import { useRouter } from 'vue-router'

const AUTHENTICATION_ERRORS = new Set([
  'ADMIN_AUTHENTICATION_REQUIRED',
  'ADMIN_SESSION_INVALID',
  'ADMIN_SESSION_EXPIRED',
])

export function useAdminApiError() {
  const admin = useAdminStore()
  const router = useRouter()

  async function capture(error: unknown): Promise<string> {
    const code = getApiErrorCode(error)
    if (AUTHENTICATION_ERRORS.has(code)) {
      admin.invalidate()
      await router.replace({
        name: 'admin-login',
        query: { redirect: router.currentRoute.value.fullPath },
      })
    }
    return code
  }

  return { capture }
}
