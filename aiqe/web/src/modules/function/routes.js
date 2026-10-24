/* modules/function/routes.js — AI-动态函数管理（一级菜单）*/
export default {
  name: 'function',
  menu: [
    {
      id: 'function',
      name: 'Function',
      title: 'AI-动态函数',
      icon: 'MagicStick',
      path: '/function',
    },
  ],
  routes: [
    {
      path: '/function',
      name: 'Function',
      component: () => import('./views/FunctionList.vue'),
      meta: { title: 'AI-动态函数管理' },
    },
  ],
}
