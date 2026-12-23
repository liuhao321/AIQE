const page = { id: 'test-tools', name: 'TestTools', title: '测试工具', icon: 'Tools', path: '/test-tools' }
export default {
  name: page.id, menu: [page],
  recording:{id:'recordings', name:'Recordings',title:'浏览器录制',path:'/recordings',icon:'VideoCamera'},
  routes: [{ path: page.path, name: page.name, component: () => import('./views/Index.vue'), meta: { title: page.title } },
    {path:'/recordings',name:'Recordings',meta:{title:'浏览器录制'},component:()=>import('./views/Recordings.vue')}]
}
