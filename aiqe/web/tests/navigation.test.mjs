import test from 'node:test'
import assert from 'node:assert/strict'
import {collectAllMenus, collectAllRoutes} from '../src/modules/index.js'

const menus = collectAllMenus()
const routes = collectAllRoutes()
const leaves = menus.flatMap(m => m.children || [m])

test('每个菜单入口唯一并对应实际路由', () => {
  assert.equal(new Set(leaves.map(x => x.path)).size, leaves.length)
  assert.equal(new Set(leaves.map(x => x.id)).size, leaves.length)
  for (const item of leaves) {
    assert.ok(routes.some(r => r.path === item.path && r.name === item.name), item.path)
  }
})

test('三端独立，流程、计划、记录及报告集中到测试执行', () => {
  assert.deepEqual(menus.find(m=>m.id==='app-automation').children.map(x=>x.title),
    ['页面采集','页面元素','公共操作','自动化用例','设备管理'])
  assert.ok(menus.find(m=>m.id==='toolbox').children.some(m=>m.path==='/studio/mock-service'))
  for (const key of ['web','api','app']) {
    const group = menus.find(m => m.id === key+'-automation')
    assert.ok(group.children.some(x => x.title === '自动化用例'))
    assert.ok(!group.children.some(x => ['测试计划','流程编排','测试报告'].includes(x.title)))
  }
  assert.deepEqual(menus.find(m=>m.id==='execution').children.map(x=>x.title),
    ['流程编排','测试计划','执行记录','测试报告'])
  for (const path of ['/automation/web/legacy','/automation/web/flow','/workspace/automation-flow-linear',
    '/workspace/automation-plan','/workspace/automation-report','/studio/resources']) {
    assert.ok(routes.some(r=>r.path===path),path)
  }
})
