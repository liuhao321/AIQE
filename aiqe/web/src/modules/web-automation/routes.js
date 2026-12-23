const page = { id: 'web-automation', name: 'WebAutomation', title: 'WEB 自动化', icon: 'Monitor', path: '/automation/web' }

const menu = [
  { id: 'web-collection', name: 'WebCollection', title: '页面采集', icon: 'DocumentAdd', path: '/automation/web/collection' },
  ...[
    ['element','页面元素','Aim'],['fragment','公共操作','Collection'],
    ['scenario','自动化用例','Tickets'],['flow','WEB 流程','Operation'],
    ['schedule','测试计划','Calendar'],['runs','测试报告','DataAnalysis']
  ].map(([kind,title,icon])=>({kind,title,icon,id:'web-'+kind,name:'Web-'+kind,
    path:kind==='scenario'?page.path:page.path+'/'+kind})),
  { id: 'web-browser', name: 'WebBrowser', title: '浏览器管理', icon: 'Platform', path: '/automation/web/browsers' },
]
const apiRecording = { id: 'api-recording', name: 'ApiRecording', title: '接口录制', icon: 'VideoCamera', path: '/automation/api/recording' }

export default {
  name: 'web-automation',
  menu: [page],
  children: menu.filter(m=>!['flow','schedule','runs'].includes(m.kind)),
  execution: menu.filter(m=>['schedule','runs'].includes(m.kind)),
  apiRecording,
  routes: [
    ...menu.filter(m=>m.kind).map(m=>({path:m.path,name:m.name,meta:{title:m.title},
      props:{kind:m.kind,title:m.title},component:()=>import('./views/WebWorkbench.vue')})),
    { path: '/automation/web/collection', name: 'WebCollection', meta: { title: '页面采集' }, component: () => import('./views/PageCollection.vue') },
    { path: '/automation/web/browsers', name: 'WebBrowser', meta: { title: '浏览器管理' }, component: () => import('./views/BrowserManager.vue') },
    { path: apiRecording.path, name: apiRecording.name, meta: { title: apiRecording.title }, component: () => import('./views/ApiCollection.vue') },
  ]
}
