// modules/model-center/routes.js
// 模型中心：入口在顶栏（header），不占侧栏菜单
export default {
  name: 'model-center',
  menu: [],
  routes: [
    {
      path: '/model',
      name: 'ModelCenter',
      component: () => import('./views/ModelCenter.vue'),
      meta: { title: '模型中心' }
    }
  ]
}
