/* ============================================================
 * modules/index.js — 模块清单（核心注册表）
 * 新增模块 = 新建目录 + 在这里加一行
 * ============================================================ */

import dashboardModule from './dashboard/routes.js'
// import menuExampleModule from './menu-example/routes.js'  // 暂时注释：不显示在菜单
import systemModule from './system/routes.js'
import personalModule from './personal/routes.js'
import projectModule from './project/routes.js'
import environmentModule from './environment/routes.js'
import functionModule from './function/routes.js'
import automationFlowLinearModule from './automation-flow-linear/routes.js'
import automationPlanModule from './automation-plan/routes.js'
import automationReportModule from './automation-report/routes.js'
import manualTestcaseSyncModule from './manual-testcase-sync/routes.js'

// 注册所有模块（按菜单显示顺序）
const modules = [
  dashboardModule,
  projectModule,
  environmentModule,
  functionModule,
  automationFlowLinearModule,
  automationPlanModule,
  automationReportModule,
  manualTestcaseSyncModule,   // 无菜单入口：仅在 ApitestView/UitestView 里使用 SyncToAutomationButton
  // menuExampleModule,  // 暂时注释
  systemModule,
  personalModule
]

/** 把所有模块的 vue-router 路由拍平 */
export function collectAllRoutes() {
  return modules.flatMap(m => m.routes || [])
}

/** 隐藏菜单入口的模块（仅不在侧栏显示，路由保留可直连访问） */
const HIDDEN_MENU_MODULES = []

/** 把所有模块的菜单拍平（用于侧栏渲染） */
export function collectAllMenus() {
  return modules
    .filter(m => !HIDDEN_MENU_MODULES.includes(m.name))
    .flatMap(m => m.menu || [])
}

export { dashboardModule, systemModule, personalModule, projectModule, environmentModule, functionModule, automationFlowLinearModule, automationPlanModule, automationReportModule, manualTestcaseSyncModule }
