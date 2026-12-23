const menu = [
  ['scenarios', '流程编排', 'Operation'],
  ['resources', '自动化资产', 'Collection'],
  ['runs', '执行记录', 'VideoPlay'],
  ['dataset', '数据工厂', 'DataAnalysis'],
  ['mock', 'Mock 响应', 'SetUp'],
  ['mock-service','Mock 服务','Connection'],
  ['app-snap','页面采集','Camera'],
  ['devices','设备管理','Iphone'],
  ['favorite', 'SQL 收藏', 'Star'],
  ['node', '执行节点', 'Monitor'],
  ['api-fragments', '公共操作', 'Collection'],
  ['app-fragments', '公共操作', 'Collection'],
  ['app-elements', '页面元素', 'Aim'],
  ['api-cases', '自动化用例', 'Tickets'],
].map(([key, title, icon]) => ({
  id: 'studio-' + key,
  name: 'Studio-' + key,
  path: '/studio/' + key,
  title,
  icon,
}))
export default {
  name: 'studio',
  menu,
  routes: menu.map(({ path, name, title }) => ({
    path,
    name,
    meta: { title },
    component: ({
      'Studio-mock-service':()=>import('./MockService.vue'),
      'Studio-devices':()=>import('./Devices.vue'),
      'Studio-app-snap':()=>import('./AppSnap.vue'),
    })[name] || (() => import('./Studio.vue')),
  })),
}
