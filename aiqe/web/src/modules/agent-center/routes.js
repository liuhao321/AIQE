// modules/agent-center/routes.js
// 智能体中心：入口在顶栏（header），不占侧栏菜单
//
// /agent        列表（表格 + 新增 / 编辑弹窗 + 删除）
export default {
  name: 'agent-center',
  menu: [],
  routes: [
    {
      path: '/agent',
      name: 'AgentCenter',
      component: () => import('./views/AgentCenter.vue'),
      meta: { title: '智能体中心' }
    }
  ]
}
