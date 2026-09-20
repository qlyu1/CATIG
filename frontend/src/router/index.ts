import { createRouter, createWebHistory } from 'vue-router'

import { i18n } from '@/i18n'
import { routes } from '@/router/routes'
import { useAdminStore } from '@/stores/admin'
import { pinia } from '@/stores/pinia'

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: (to, _from, savedPosition) => savedPosition ?? (to.hash ? { el: to.hash, top: 128 } : { top: 0 }),
})

router.afterEach((to) => {
  const productName = i18n.global.t('common.productName')
  document.title = typeof to.meta.title === 'string' ? `${to.meta.title} · ${productName}` : productName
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
