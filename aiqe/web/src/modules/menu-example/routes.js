/* modules/menu-example/routes.js — 菜单示例模块 */
export default {
  name: 'menu-example',
  menu: [
    {
      id: 'menu-example', name: 'MenuExample', title: '菜单示例', icon: 'Files',
      children: [
        { id: 'menu-example-list',   name: 'MenuExampleList',   title: '列表页', path: '/menu-example/list',   icon: 'Document' },
        { id: 'menu-example-detail', name: 'MenuExampleDetail', title: '详情页', path: '/menu-example/detail', icon: 'Notebook' }
      ]
    }
  ],
  routes: [
    { path: '/menu-example/list',   name: 'MenuExampleList',   component: () => import('./views/List.vue'),   meta: { title: '菜单示例 - 列表' } },
    { path: '/menu-example/detail', name: 'MenuExampleDetail', component: () => import('./views/Detail.vue'), meta: { title: '菜单示例 - 详情' } }
  ]
}
