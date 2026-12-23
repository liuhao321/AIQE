/* modules/environment/routes.js — 测试环境（一级菜单）*/
export default {
  name: 'environment',
  menu: [
    {
      id: 'environment',
      name: 'Environment',
      title: '项目环境与变量',
      icon: 'Cpu',
      path: '/environment',
    },
  ],
  routes: [
    {
      path: '/environment',
      name: 'Environment',
      component: () => import('./views/EnvironmentList.vue'),
      meta: { title: '项目环境与变量' },
    },
  ],
}
