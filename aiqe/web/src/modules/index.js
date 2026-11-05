/* ============================================================
 * modules/index.js — 模块清单（核心注册表）
 * 新增模块 = 新建目录 + 在这里加一行
 * ============================================================ */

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

// 注册所有模块（按菜单显示顺序）
const modules = [
  dashboardModule,
  projectModule,
  knowledgeModule,
  environmentModule,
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

/** 隐藏菜单入口的模块（仅不在侧栏显示，路由保留可直连访问） */
const HIDDEN_MENU_MODULES = ['chat', 'knowledge', 'model-center', 'prompt-center', 'skill-center', 'mcp-center', 'agent-center']

/** "AI 自动化" 父级菜单收纳的模块（按注册顺序收进其子级） */
const AI_GROUP_MODULE_NAMES = ['environment', 'function', 'automation-flow-linear', 'automation-plan', 'automation-report']

/** 把所有模块的菜单拍平（用于侧栏渲染）；AI 相关模块统一收进 "AI 自动化" 二级菜单（默认展开） */
export function collectAllMenus() {
  const menus = []
  let aiGroupAdded = false
  for (const m of modules) {
    if (HIDDEN_MENU_MODULES.includes(m.name)) continue
    if (AI_GROUP_MODULE_NAMES.includes(m.name)) {
      if (!aiGroupAdded) {
        aiGroupAdded = true
        menus.push({
          id: 'ai-automation',
          name: 'AiAutomation',
          title: 'AI 自动化',
          icon: 'MagicStick',
          path: '',   // 父级菜单无自身页面
          children: modules
            .filter(x => AI_GROUP_MODULE_NAMES.includes(x.name))
            .flatMap(x => x.menu || []),
        })
      }
      continue
    }
    menus.push(...(m.menu || []))
  }
  return menus
}

export { dashboardModule, systemModule, personalModule, projectModule, knowledgeModule, environmentModule, functionModule, automationFlowLinearModule, automationPlanModule, automationReportModule, manualTestcaseSyncModule, chatModule, modelCenterModule, promptCenterModule, skillCenterModule, mcpCenterModule, agentCenterModule, agentSessionModule }
