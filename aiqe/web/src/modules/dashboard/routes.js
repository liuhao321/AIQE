/* modules/dashboard/routes.js — 仪表盘模块 */
export default {
  name: 'dashboard',
  menu: [
    { id: 'dashboard', name: 'Dashboard', title: '仪表盘', path: '/dashboard', icon: 'Odometer' }
  ],
  routes: [
    {
      path: '/dashboard',
      name: 'Dashboard',
      component: () => import('./views/Index.vue'),
      meta: { title: '仪表盘' }
    }
  ]
}
