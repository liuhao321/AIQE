/* modules/personal/routes.js — 个人中心 */
export default {
  name: 'personal',
  menu: [
    { id: 'profile', name: 'Profile', title: '个人中心', path: '/profile', icon: 'User' }
  ],
  routes: [
    { path: '/profile', name: 'Profile', component: () => import('./views/Profile.vue'), meta: { title: '个人中心' } }
  ]
}
