// modules/automation-plan/routes.js
// 测试计划
export default {
  name: 'automation-plan',
  menu: [
    {
      id: 'automation-plan',
      name: 'AutomationPlan',
      title: '测试计划',
      icon: 'Calendar',
      path: '/workspace/automation-plan',
    },
  ],
  routes: [
    {
      path: '/workspace/automation-plan',
      name: 'AutomationPlan',
      component: () => import('./views/PlanList.vue'),
      meta: { title: '测试计划' },
    },
    {
      path: '/workspace/automation-plan/runs/:planId/:runId',
      name: 'AutomationPlanRunDetail',
      component: () => import('./views/RunDetailView.vue'),
      meta: { title: '执行详情' },
    },
  ],
}
