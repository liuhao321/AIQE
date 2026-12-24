/* ============================================================
 * router/index.js — 主路由
 * 合并 modules/index.js 的所有路由，加守卫
 * ============================================================ */

import { createRouter, createWebHashHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import { useCurrentProjectStore } from '../stores/currentProject.js'
import { useTabsStore } from '../stores/tabs.js'
import { collectAllRoutes, collectAllMenus } from '../modules/index.js'

import AuthLayout from '../layouts/AuthLayout.vue'
import MainLayout from '../layouts/MainLayout.vue'
import NotFound from '../views/NotFound.vue'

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
    { path: '/:pathMatch(.*)*', component: NotFound, meta: { title: '页面不存在' } }
  ]
})

// 全局：把所有模块的菜单挂到 router，方便 layout 取用
router.appMenus = collectAllMenus()

// 守卫：登录态
router.beforeEach(async (to, from, next) => {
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

  const project = useCurrentProjectStore()
  if (!project.isSet) {
    const globalPage = ['/dashboard', '/project-center', '/profile'].includes(to.path) || to.path.startsWith('/system/')
    await project.restore()
    if (!auth.isLoggedIn) return next('/login')
    if (!project.isSet && !globalPage) return next('/dashboard')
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
  const parent = router.appMenus.find(m=>m.children?.includes(menu))
  const title = parent && ['自动化用例','公共操作','页面元素','页面采集'].includes(menu?.title)
    ? parent.title.split(' ')[0] + ' ' + menu.title
    : menu?.title || to.meta?.title || (to.name + '')
  const path = to.path
  const query = to.query

  tabs.open({ id, name, title, path, query })
})

export default router
