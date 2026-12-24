/* 模块注册表 */
import dashboardModule from './dashboard/routes.js'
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

const modules = [
  dashboardModule, environmentModule, projectModule, knowledgeModule, functionModule,
  automationFlowLinearModule, automationPlanModule, automationReportModule,
  manualTestcaseSyncModule, chatModule, modelCenterModule, promptCenterModule,
  skillCenterModule, mcpCenterModule, agentCenterModule, agentSessionModule,
  systemModule, personalModule
]

export function collectAllRoutes() {
  return modules.flatMap(module => module.routes || [])
}

export function collectAllMenus() {
  const entry = (module, title, index = 0) => {
    const item = module.menu?.[index]
    return item ? { ...item, title } : null
  }
  const group = (id, title, icon, children) => ({ id, title, icon, children: children.filter(Boolean) })
  return [
    ...(dashboardModule.menu || []),
    group('projects', '项目管理', 'FolderChecked', [
      entry(projectModule, '项目列表'),
      entry(environmentModule, '环境与变量'),
      ...(projectModule.extra || [])
    ]),
    group('assets', '工作空间', 'FolderOpened', [
      entry(projectModule, '项目文件', 1),
      ...(knowledgeModule.menu || [])
    ]),
    ...(functionModule.menu || []),
    ...(automationFlowLinearModule.menu || []),
    ...(automationPlanModule.menu || []),
    ...(automationReportModule.menu || []),
    ...(systemModule.menu || []),
    ...(personalModule.menu || [])
  ]
}

export {
  dashboardModule, systemModule, personalModule, projectModule, knowledgeModule,
  environmentModule, functionModule, automationFlowLinearModule, automationPlanModule,
  automationReportModule, manualTestcaseSyncModule, chatModule, modelCenterModule,
  promptCenterModule, skillCenterModule, mcpCenterModule, agentCenterModule,
  agentSessionModule
}
