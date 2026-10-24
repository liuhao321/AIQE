// modules/automation-report/routes.js
// 一级菜单：AI-自动化测试报告
// 左：测试计划列表；右：汇总 + 执行记录列表（执行时间 / 报告ID / 用例总数 / 耗时 / 操作）
export default {
  name: 'automation-report',
  menu: [
    {
      id: 'automation-report',
      name: 'AutomationReport',
      title: 'AI-自动化测试报告',
      icon: 'Document',
      path: '/workspace/automation-report',
    },
  ],
  routes: [
    {
      path: '/workspace/automation-report',
      name: 'AutomationReport',
      component: () => import('./views/ReportList.vue'),
      meta: { title: 'AI-自动化测试报告' },
    },
  ],
}
