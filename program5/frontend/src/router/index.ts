import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { title: '登录' } },
    {
      path: '/change-password',
      name: 'change-password',
      component: () => import('@/views/ChangePasswordView.vue'),
      meta: { title: '修改密码', requiresAuth: true },
    },
    {
      path: '/profile/edit',
      name: 'profile-edit',
      component: () => import('@/views/ProfileEditView.vue'),
      meta: { title: '编辑资料', requiresAuth: true },
    },
    {
      path: '/',
      component: () => import('@/layouts/MobileLayout.vue'),
      children: [
        { path: '', redirect: '/home' },
        { path: 'home', name: 'home', component: () => import('@/views/HomeView.vue'), meta: { title: '首页' } },
        { path: 'lost', name: 'lost', component: () => import('@/views/LostListView.vue'), meta: { title: '失物招领' } },
        { path: 'trade', name: 'trade', component: () => import('@/views/TradeListView.vue'), meta: { title: '二手交易' } },
        {
          path: 'search',
          name: 'search',
          component: () => import('@/views/SearchListView.vue'),
          meta: { title: '检索结果' },
        },
        {
          path: 'publish',
          name: 'publish',
          component: () => import('@/views/ItemPublishView.vue'),
          meta: { title: '发布信息', requiresAuth: true },
        },
        {
          path: 'publish/:id/edit',
          name: 'publish-edit',
          component: () => import('@/views/ItemPublishView.vue'),
          meta: { title: '编辑信息', requiresAuth: true },
        },
        {
          path: 'items/:id/claims',
          name: 'item-claims',
          component: () => import('@/views/ItemClaimsView.vue'),
          meta: { title: '认领申请', requiresAuth: true },
        },
        {
          path: 'items/:id',
          name: 'item-detail',
          component: () => import('@/views/ItemDetailView.vue'),
          meta: { title: '信息详情' },
        },
        {
          path: 'my/claims',
          name: 'my-claims',
          component: () => import('@/views/MyClaimsView.vue'),
          meta: { title: '我的认领', requiresAuth: true },
        },
        {
          path: 'my/bids',
          name: 'my-bids',
          component: () => import('@/views/MyBidsView.vue'),
          meta: { title: '我的出价与订单', requiresAuth: true },
        },
        {
          path: 'my/orders',
          name: 'my-orders',
          component: () => import('@/views/OrdersView.vue'),
          meta: { title: '我的订单', requiresAuth: true },
        },
        {
          path: 'my/items',
          name: 'my-items',
          component: () => import('@/views/MyItemsView.vue'),
          meta: { title: '我的发布', requiresAuth: true },
        },
        {
          path: 'my/favorites',
          name: 'my-favorites',
          component: () => import('@/views/FavoritesView.vue'),
          meta: { title: '我的收藏', requiresAuth: true },
        },
        {
          path: 'notifications',
          name: 'notifications',
          component: () => import('@/views/NotificationsView.vue'),
          meta: { title: '消息中心', requiresAuth: true },
        },
        {
          path: 'reports/new',
          name: 'report-new',
          component: () => import('@/views/ReportView.vue'),
          meta: { title: '提交举报', requiresAuth: true },
        },
        {
          path: 'mine',
          name: 'mine',
          component: () => import('@/views/MineView.vue'),
          meta: { title: '我的', requiresAuth: true },
        },
      ],
    },
    {
      path: '/admin',
      component: () => import('@/layouts/AdminLayout.vue'),
      children: [
        { path: '', redirect: '/admin/stats' },
        {
          path: 'stats',
          name: 'admin-stats',
          component: () => import('@/views/admin/AdminStatsView.vue'),
          meta: { title: '数据看板', requiresAdmin: true },
        },
        {
          path: 'items/pending',
          name: 'admin-pending',
          component: () => import('@/views/admin/AdminPendingView.vue'),
          meta: { title: '待审工作台', requiresAdmin: true },
        },
        {
          path: 'reports',
          name: 'admin-reports',
          component: () => import('@/views/admin/AdminReportsView.vue'),
          meta: { title: '举报工单', requiresAdmin: true },
        },
        {
          path: 'users',
          name: 'admin-users',
          component: () => import('@/views/admin/AdminUsersView.vue'),
          meta: { title: '用户管理', requiresAdmin: true, requiresSuperAdmin: true },
        },
        {
          path: 'dict',
          name: 'admin-dict',
          component: () => import('@/views/admin/AdminDictView.vue'),
          meta: { title: '字典管理', requiresAdmin: true, requiresSuperAdmin: true },
        },
        {
          path: 'audit',
          name: 'admin-audit',
          component: () => import('@/views/admin/AdminAuditView.vue'),
          meta: { title: '审计日志', requiresAdmin: true, requiresSuperAdmin: true },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFoundView.vue') },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  const auth = useAuthStore()

  if ((to.meta.requiresAuth || to.meta.requiresAdmin) && !auth.isLoggedIn) {
    // 登录态过期后跳转登录并保留原目标地址
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (auth.isLoggedIn && auth.mustChangePassword && to.name !== 'change-password') {
    return { path: '/change-password' }
  }
  if (to.meta.requiresAdmin && !auth.isAdmin) {
    return { path: '/home' }
  }
  if (to.meta.requiresSuperAdmin && !auth.isSuperAdmin) {
    return { path: '/admin/stats' }
  }
  return true
})

router.afterEach((to) => {
  const title = (to.meta.title as string | undefined) ?? ''
  document.title = title ? `${title} · 校园失物招领与二手交易平台` : '校园失物招领与二手交易平台'
})

export default router
