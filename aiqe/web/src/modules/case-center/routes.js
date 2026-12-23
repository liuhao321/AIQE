const entries = [
  ['manual', '用例列表', 'DocumentChecked', '/cases'],
  ['web', '旧版 WEB 用例', 'Monitor', '/automation/web/legacy'],
  ['app', 'APP 自动化用例', 'Iphone', '/automation/app'],
  ['api', '接口管理', 'Connection', '/automation/api'],
]
const menu = entries.map(([kind, title, icon, path]) => ({ id: 'cases-' + kind, name: 'Cases-' + kind, title, icon, path }))
const review = { id:'case-review', name:'CaseReview', path:'/cases/review', title:'用例评审', icon:'Checked' }
const component = () => import('./views/CaseLibrary.vue')
export default {
  name: 'case-center', menu, review,
  routes: menu.map(({ name, path, title }, i) => ({
    name, path, meta: { title }, props: { kind: entries[i][0], title },
    component
  })).concat({
    name: review.name, path: review.path, meta: { title: review.title },
    props: { kind: 'manual', title: review.title }, component
  })
}
