// modules/project/routes.js
// 菜单：一级目录（不再嵌套），包含 项目列表 + 工作空间（= 文件管理）
const pages = [
  ['project-members','ProjectMembers','项目成员','User'],
].map(([id,name,title,icon])=>({id,name,title,icon,path:'/'+id}))

export default {
  name: 'project',
  extra: pages,
  menu: [
    { id: 'project-center', name: 'ProjectCenterList', title: '项目管理', path: '/project-center', icon: 'List' },
    { id: 'workspace',       name: 'Workspace',         title: '工作空间', path: '/workspace',       icon: 'FolderOpened' }
  ],
  routes: [
    ...pages.map(({path,name,title})=>({path,name,meta:{title},
      component:()=>import('./views/ProjectDetails.vue')})),
    { path: '/project-center', name: 'ProjectCenterList', component: () => import('./views/ProjectCenter.vue'), meta: { title: '项目管理' } },
    { path: '/workspace',       name: 'Workspace',        component: () => import('./views/Workspace.vue'),     meta: { title: '工作空间' } }
  ]
}
