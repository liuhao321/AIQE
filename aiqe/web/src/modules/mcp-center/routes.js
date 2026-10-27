// modules/mcp-center/routes.js
// MCP 中心：入口在顶栏（header），不占侧栏菜单
//
// /mcp        列表（表格 + 新增 / 编辑 / 查看弹窗 + 删除）
// /mcp/:name  兼容旧链接 → 跳回列表（新增 / 编辑 / 查看都走弹窗，不再有详情页）
export default {
  name: 'mcp-center',
  menu: [],
  routes: [
    {
      path: '/mcp',
      name: 'McpCenter',
      component: () => import('./views/McpCenter.vue'),
      meta: { title: 'MCP 中心' }
    },
    {
      path: '/mcp/:name',
      redirect: '/mcp'
    }
  ]
}
