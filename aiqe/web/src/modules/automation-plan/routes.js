// modules/automation-plan/routes.js
// 一级菜单：AI-自动化测试计划（V1：列表 + 文件读写；V3：执行 + 记录）
export default {
  name: 'automation-plan',
  menu: [
    {
      id: 'automation-plan',
      name: 'AutomationPlan',
      title: 'AI-自动化测试计划',
      icon: 'Calendar',
      path: '/workspace/automation-plan',
    },
  ],
  routes: [
    {
      path: '/workspace/automation-plan',
      name: 'AutomationPlan',
      component: () => import('./views/PlanList.vue'),
      meta: { title: 'AI-自动化测试计划' },
    },
    {
      path: '/workspace/automation-plan/runs/:planId/:runId',
      name: 'AutomationPlanRunDetail',
      component: () => import('./views/RunDetailView.vue'),
      meta: { title: '执行详情' },
    },
  ],
}