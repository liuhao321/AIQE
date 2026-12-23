const page = { id: 'database-query', name: 'DatabaseQuery', title: '数据库管理', icon: 'Coin', path: '/database' }
export default {
  name: page.id, menu: [page],
  routes: [{ path: page.path, name: page.name, component: () => import('./views/Index.vue'), meta: { title: page.title } }]
}
