// modules/prompt-center/routes.js
// 提示词中心：入口在顶栏（header），不占侧栏菜单
//
// /prompt-center   列表（表格 + 新增 / 编辑 / 删除弹窗）
export default {
  name: 'prompt-center',
  menu: [],
  routes: [
    {
      path: '/prompt-center',
      name: 'PromptCenter',
      component: () => import('./views/PromptCenter.vue'),
      meta: { title: '提示词中心' }
    }
  ]
}
