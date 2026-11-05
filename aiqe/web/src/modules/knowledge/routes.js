/* modules/knowledge/routes.js — 知识库（一级菜单）*/
export default {
  name: 'knowledge',
  menu: [
    {
      id: 'knowledge',
      name: 'Knowledge',
      title: '知识库',
      icon: 'Reading',
      path: '/knowledge',
    },
  ],
  routes: [
    {
      path: '/knowledge',
      name: 'Knowledge',
      component: () => import('./views/KnowledgeBase.vue'),
      meta: { title: '知识库' },
    },
  ],
}
