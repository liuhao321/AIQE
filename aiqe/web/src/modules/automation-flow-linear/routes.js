// modules/automation-flow-linear/routes.js
// 一级菜单：AI-自动化流程编排（V1：列表 + 文件读写）
export default {
  name: 'automation-flow-linear',
  menu: [
    {
      id: 'automation-flow-linear',
      name: 'AutomationFlowLinear',
      title: 'AI-自动化流程编排',
      icon: 'Connection',
      path: '/workspace/automation-flow-linear',
    },
  ],
  routes: [
    {
      path: '/workspace/automation-flow-linear',
      name: 'AutomationFlowLinear',
      component: () => import('./views/AutomationFlowList.vue'),
      meta: { title: 'AI-自动化流程编排' },
    },
  ],
}
