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
  const item = (id, title, path, name = 'Workspace', icon = 'Document') => ({ id, title, path, name, icon })
  const entry = (module, title, i = 0) => { const value = module?.menu?.[i]; return value ? { ...value, title } : null }
  const group = (id, title, icon, children) => ({ id, title, icon, children: (children || []).filter(Boolean) })
  return [
    ...(dashboardModule.menu || []),
    group('projects', '项目管理', 'FolderChecked', [entry(projectModule, '项目列表'), entry(environmentModule, '环境与变量')]),
    group('assets', '工作空间', 'FolderOpened', [entry(projectModule, '项目文件', 1), ...(knowledgeModule.menu || [])]),
    group('req-library', '需求管理', 'Tickets', [item('requirements','需求列表','/requirements','Requirements','Tickets'), item('requirement-review','需求评审','/requirements/review','RequirementReview','DocumentChecked')]),
    group('case-library', '用例管理', 'DocumentChecked', [item('case-list','用例列表','/requirements','Requirements','Document'), item('case-review','用例评审','/requirements/review','RequirementReview','DocumentChecked')]),
    group('web-automation', 'WEB 自动化', 'Monitor', [item('web-collection','页面采集','/automation/web/collection','PageCollection','VideoCamera'), item('web-browser','浏览器管理','/automation/web/browser','BrowserManagement','Monitor'), item('web-cases','用例管理','/requirements','Requirements','Document'), item('web-flow','流程编排','/workspace/automation-flow-linear','AutomationFlowLinear','Operation'), item('web-plan','测试计划','/workspace/automation-plan','AutomationPlan','Calendar'), item('web-report','测试报告','/workspace/automation-report','AutomationReport','Document')]),
    group('api-automation', 'API 自动化', 'Connection', [item('api-recording','接口录制','/automation/api/recording','ApiRecording','VideoCamera'), item('api-cases','接口用例','/requirements','Requirements','Document'), item('api-flow','流程编排','/workspace/automation-flow-linear','AutomationFlowLinear','Operation')]),
    group('app-automation', 'APP 自动化', 'Iphone', [item('app-recording','页面采集','/automation/app/collection','AppCollection','VideoCamera'), item('app-devices','设备管理','/automation/app/devices','AppDevices','Iphone'), item('app-cases','自动化用例','/requirements','Requirements','Document')]),
    group('execution', '测试执行', 'VideoPlay', [item('execution-flow','流程编排','/workspace/automation-flow-linear','AutomationFlowLinear','Operation'), item('execution-plan','测试计划','/workspace/automation-plan','AutomationPlan','Calendar'), item('execution-report','测试报告','/workspace/automation-report','AutomationReport','Document')]),
    group('database', '数据库管理', 'Coin', [item('database-query','SQL 查询','/function','Function','Coin'), item('database-favorite','收藏查询','/function','Function','Star')]),
    group('toolbox', '测试工具', 'Tools', [item('tool-data','数据转换','/function','Function','Tools'), item('tool-function','动态函数','/function','Function','MagicStick'), item('tool-mock','Mock 服务','/function','Function','Connection')]),
    systemModule.menu?.[0] ? { ...systemModule.menu[0], children: [...(systemModule.menu[0].children || [])] } : null,
    ...(personalModule.menu || []),
  ].filter(Boolean)
}
export { dashboardModule, systemModule, personalModule, projectModule, knowledgeModule, environmentModule, functionModule, automationFlowLinearModule, automationPlanModule, automationReportModule, manualTestcaseSyncModule, chatModule, modelCenterModule, promptCenterModule, skillCenterModule, mcpCenterModule, agentCenterModule, agentSessionModule }


