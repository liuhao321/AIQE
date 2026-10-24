/* ============================================================
 * router/index.js — 主路由
 * 合并 modules/index.js 的所有路由，加守卫
 * ============================================================ */

import { createRouter, createWebHashHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import { useTabsStore } from '../stores/tabs.js'
import { collectAllRoutes, collectAllMenus } from '../modules/index.js'

import AuthLayout from '../layouts/AuthLayout.vue'
import MainLayout from '../layouts/MainLayout.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    {
      path: '/login',
      component: AuthLayout,
      children: [{ path: '', name: 'Login', component: () => import('../modules/auth/views/Login.vue') }]
    },
    {
      path: '/register',
      component: AuthLayout,
      children: [{ path: '', name: 'Register', component: () => import('../modules/auth/views/Register.vue') }]
    },
    {
      path: '/',
      component: MainLayout,
      redirect: '/dashboard',
      children: collectAllRoutes()
    },
    { path: '/:pathMatch(.*)*', redirect: '/dashboard' }
  ]
})

// 全局：把所有模块的菜单挂到 router，方便 layout 取用
router.appMenus = collectAllMenus()

// 守卫：登录态
router.beforeEach((to, from, next) => {
  const auth = useAuthStore()
  const isPublic = to.path === '/login' || to.path === '/register'

  if (isPublic) {
    // 已登录访问登录页 → 跳主页
    if (auth.isLoggedIn) return next('/dashboard')
    return next()
  }

  // 受保护页面
  if (!auth.isLoggedIn) {
    return next({ path: '/login', query: { redirect: to.fullPath } })
  }

  next()
})

// 路由切换后：同步到 tabs store
router.afterEach((to, from) => {
  const auth = useAuthStore()
  if (!auth.isLoggedIn) return
  if (to.path === '/login' || to.path === '/register') return
  if (!to.name) return

  const tabs = useTabsStore()

  // 找到对应 tab 配置
  const menus = router.appMenus.flatMap(m => m.children ? [m, ...m.children] : [m])
  const menu = menus.find(m => m.path === to.path) ||
               menus.find(m => m.name === to.name)

  const id = menu?.id || to.name
  const name = to.name
  const title = menu?.title || to.meta?.title || (to.name + '')
  const path = to.path
  const query = to.query

  tabs.open({ id, name, title, path, query })
})

export default router
