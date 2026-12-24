/* ============================================================
 * modules/index.js — 模块清单（核心注册表）
 * 新增模块 = 新建目录 + 在这里加一行
 * ============================================================ */

import studio from './studio/routes.js'
import caseCenter from './case-center/routes.js'
import databaseModule from './database-query/routes.js'
import toolsModule from './test-tools/routes.js'
import requirementModule from './requirement/routes.js'
import dashboardModule from './dashboard/routes.js'
// import menuExampleModule from './menu-example/routes.js'  // 暂时注释：不显示在菜单
import systemModule from './system/routes.js'
import personalModule from './personal/routes.js'
import projectModule from './project/routes.js'
import knowledgeModule from './knowledge/routes.js'
import environmentModule from './environment/routes.js'
import functionModule from './function/routes.js'
import automationFlowLinearModule from './automation-flow-linear/routes.js'
import automationPlanModule from './automation-plan/routes.js'
import automationReportModule from './automation-report/routes.js'
import manualTestcaseSyncModule from './manual-testcase-sync/routes.js'
import chatModule from './chat/routes.js'
import modelCenterModule from './model-center/routes.js'
import promptCenterModule from './prompt-center/routes.js'
import skillCenterModule from './skill-center/routes.js'
import mcpCenterModule from './mcp-center/routes.js'
import agentCenterModule from './agent-center/routes.js'
import agentSessionModule from './agent-session/routes.js'
import webAutomationModule from './web-automation/routes.js'

// 注册所有模块（按菜单显示顺序）
const modules = [
  studio, caseCenter, webAutomationModule, databaseModule, toolsModule,
  dashboardModule,
  requirementModule,
  environmentModule,
  projectModule,
  knowledgeModule,
  functionModule,
  automationFlowLinearModule,
  automationPlanModule,
  automationReportModule,
  manualTestcaseSyncModule,   // 无菜单入口：仅在 ApitestView/UitestView 里使用 SyncToAutomationButton
  chatModule,
  modelCenterModule,   // 无菜单入口：仅在顶栏 header 里跳转
  promptCenterModule,   // 无菜单入口：仅在顶栏 header 里跳转
  skillCenterModule,   // 无菜单入口：仅在顶栏 header 里跳转
  mcpCenterModule,   // 无菜单入口：仅在顶栏 header 里跳转
  agentCenterModule,   // 无菜单入口：仅在顶栏 header 里跳转
  agentSessionModule,   // 无菜单入口：组件挂在 AI 对话页里用
  // menuExampleModule,  // 暂时注释
  systemModule,
  personalModule
]

/** 把所有模块的 vue-router 路由拍平 */
export function collectAllRoutes() {
  return modules.flatMap(m => m.routes || [])
}

/** 复用模块的路由声明，分组只负责导航。 */
export function collectAllMenus() {
  const entry = (module, title, i = 0) => { const item = module?.menu?.[i]; return item ? { ...item, title } : null }
  const asset = key => studio?.menu?.find(m => m.id === 'studio-' + key) || null
  const group = (id, title, icon, children) => ({ id, title, icon, children: (children || []).filter(Boolean) })
  return [
    ...dashboardModule.menu,
    group('projects', '项目管理', 'FolderChecked', [
      entry(projectModule, '项目列表'),
      entry(environmentModule, '环境与变量'),
      ...projectModule.extra,
    ]),
    group('assets', '工作空间', 'FolderOpened', [
      entry(projectModule, '项目文件', 1),
      ...knowledgeModule.menu,
    ]),
    group('req-library', '需求管理', 'Tickets', requirementModule.menu || []),
    group('case-library', '用例管理', 'DocumentChecked', [
      entry(caseCenter, '用例列表'),
      caseCenter.review,
    ]),
    group('web-automation', 'WEB 自动化', 'Monitor', webAutomationModule.children),
    group('api-automation', 'API 自动化', 'Connection', [
      webAutomationModule.apiRecording, entry(caseCenter,'接口管理',3), asset('api-fragments'), asset('api-cases'),
    ]),
    group('app-automation', 'APP 自动化', 'Iphone', [
      asset('app-snap'), asset('app-elements'), asset('app-fragments'), entry(caseCenter,'自动化用例',2),asset('devices'),
    ]),
    group('execution', '测试执行', 'VideoPlay', [
      asset('scenarios'),
      { id: 'execution-plan', name: 'AutomationPlan', title: '测试计划', icon: 'Calendar', path: '/workspace/automation-plan' },
      asset('runs'),
      { id: 'execution-report', name: 'AutomationReport', title: '测试报告', icon: 'Document', path: '/workspace/automation-report' },
    ]),
    group('database','数据库管理','Coin',[entry(databaseModule,'SQL 查询'),asset('favorite')]),
    group('toolbox', '测试工具', 'Tools', [
      asset('dataset'), entry(toolsModule, '数据转换'),
      entry(functionModule, '动态函数'),
      asset('mock-service'),
    ]),
    systemModule.menu?.[0] ? { ...systemModule.menu[0], children: [ ...(systemModule.menu[0].children || []), asset('node') ].filter(Boolean) } : null,
    ...(personalModule.menu || []),
  ]
}

export { dashboardModule, systemModule, personalModule, projectModule, knowledgeModule, environmentModule, functionModule, automationFlowLinearModule, automationPlanModule, automationReportModule, manualTestcaseSyncModule, chatModule, modelCenterModule, promptCenterModule, skillCenterModule, mcpCenterModule, agentCenterModule, agentSessionModule }

