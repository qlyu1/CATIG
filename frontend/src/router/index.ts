import { createRouter, createWebHistory } from 'vue-router'

import { routes } from '@/router/routes'
import { useAdminStore } from '@/stores/admin'
import { pinia } from '@/stores/pinia'

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0, behavior: 'smooth' }),
})

router.afterEach((to) => {
  document.title = typeof to.meta.title === 'string' ? `${to.meta.title} · Vivo-sgRNA` : 'Vivo-sgRNA'
})

router.beforeEach(async (to) => {
  const admin = useAdminStore(pinia)
  if (to.meta.requiresAdmin) {
    const authenticated = await admin.ensureSession()
    if (!authenticated) {
      return { name: 'admin-login', query: { redirect: to.fullPath } }
    }
  }
  if (to.name === 'admin-login' && await admin.ensureSession()) {
    return { name: 'admin-dashboard' }
  }
  return true
})
