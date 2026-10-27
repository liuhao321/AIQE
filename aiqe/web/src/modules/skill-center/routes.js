// modules/skill-center/routes.js
// Skill 中心：入口在顶栏（header），不占侧栏菜单
//
// /skill            列表（卡片）
// /skill/:name      详情页（查看 / 编辑 SKILL.md）
//                   query.mode = 'view'（只读）| 'edit'（可编辑）
export default {
  name: 'skill-center',
  menu: [],
  routes: [
    {
      path: '/skill',
      name: 'SkillCenter',
      component: () => import('./views/SkillCenter.vue'),
      meta: { title: 'Skill 中心' }
    },
    {
      path: '/skill/:name',
      name: 'SkillDetail',
      component: () => import('./views/SkillDetail.vue'),
      meta: { title: 'Skill 详情' }
    }
  ]
}
