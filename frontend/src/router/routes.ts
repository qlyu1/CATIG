import type { RouteRecordRaw } from 'vue-router'

export const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('@/layouts/PublicLayout.vue'),
    children: [
      {
        path: '',
        name: 'home',
        component: () => import('@/views/home/HomeView.vue'),
        meta: { title: 'Home' },
      },
      {
        path: 'methods',
        name: 'methods',
        component: () => import('@/views/information/InformationView.vue'),
        props: { page: 'methods' },
        meta: { title: 'Methods' },
      },
      {
        path: 'help',
        name: 'help',
        component: () => import('@/views/information/InformationView.vue'),
        props: { page: 'help' },
        meta: { title: 'Help' },
      },
      {
        path: 'license',
        name: 'license',
        component: () => import('@/views/information/InformationView.vue'),
        props: { page: 'license' },
        meta: { title: 'License' },
      },
      {
        path: 'privacy',
        name: 'privacy',
        component: () => import('@/views/information/InformationView.vue'),
        props: { page: 'privacy' },
        meta: { title: 'Privacy' },
      },
      {
        path: 'contact',
        name: 'contact',
        component: () => import('@/views/information/ContactView.vue'),
        meta: { title: 'Contact' },
      },
      {
        path: 'design/:draftId?',
        name: 'design',
        component: () => import('@/views/design/DesignWorkspaceView.vue'),
        meta: { title: 'Design' },
      },
      {
        path: 'tasks',
        name: 'task-history',
        component: () => import('@/views/tasks/TaskHistoryView.vue'),
        meta: { title: 'Task history' },
      },
      {
        path: 'tasks/:taskId',
        name: 'task-workspace',
        component: () => import('@/views/tasks/TaskWorkspaceView.vue'),
        meta: { title: 'Task' },
      },
      {
        path: 'examples/:taskId',
        name: 'public-example',
        component: () => import('@/views/tasks/PublicExampleView.vue'),
        meta: { title: 'Example results' },
      },
      {
        path: 'admin/login',
        name: 'admin-login',
        component: () => import('@/views/admin/AdminLoginView.vue'),
        meta: { title: 'Admin' },
      },
    ],
  },
  {
    path: '/admin',
    component: () => import('@/layouts/AdminLayout.vue'),
    meta: { requiresAdmin: true },
    children: [
      {
        path: '',
        name: 'admin-dashboard',
        component: () => import('@/views/admin/AdminDashboardView.vue'),
        meta: { title: 'Admin dashboard', requiresAdmin: true },
      },
      {
        path: 'tasks',
        name: 'admin-tasks',
        component: () => import('@/views/admin/AdminTasksView.vue'),
        meta: { title: 'Admin tasks', requiresAdmin: true },
      },
      {
        path: 'tasks/:taskId',
        name: 'admin-task-detail',
        component: () => import('@/views/admin/AdminTaskDetailView.vue'),
        meta: { title: 'Admin task', requiresAdmin: true },
      },
      {
        path: 'settings',
        name: 'admin-settings',
        component: () => import('@/views/admin/AdminSettingsView.vue'),
        meta: { title: 'Admin settings', requiresAdmin: true },
      },
      {
        path: 'system',
        name: 'admin-system',
        component: () => import('@/views/admin/AdminSystemView.vue'),
        meta: { title: 'Admin system', requiresAdmin: true },
      },
      {
        path: 'audit',
        name: 'admin-audit',
        component: () => import('@/views/admin/AdminAuditView.vue'),
        meta: { title: 'Admin audit', requiresAdmin: true },
      },
      {
        path: 'administrators',
        name: 'admin-administrators',
        component: () => import('@/views/admin/AdminAdministratorsView.vue'),
        meta: { title: 'Administrators', requiresAdmin: true },
      },
    ],
  },
]
