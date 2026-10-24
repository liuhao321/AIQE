/* modules/environment/routes.js — 测试环境（一级菜单）*/
export default {
  name: 'environment',
  menu: [
    {
      id: 'environment',
      name: 'Environment',
      title: 'AI-测试环境',
      icon: 'Cpu',
      path: '/environment',
    },
  ],
  routes: [
    {
      path: '/environment',
      name: 'Environment',
      component: () => import('./views/EnvironmentList.vue'),
      meta: { title: 'AI-测试环境' },
    },
  ],
}
