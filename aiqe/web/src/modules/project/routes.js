// modules/project/routes.js
export default {
  name: 'project',
  extra: [],
  menu: [
    { id: 'project-center', name: 'ProjectCenterList', title: '项目管理', path: '/project-center', icon: 'List' },
    { id: 'workspace', name: 'Workspace', title: '工作空间', path: '/workspace', icon: 'FolderOpened' }
  ],
  routes: [
    { path: '/project-center', name: 'ProjectCenterList', component: () => import('./views/ProjectCenter.vue'), meta: { title: '项目管理' } },
    { path: '/workspace', name: 'Workspace', component: () => import('./views/Workspace.vue'), meta: { title: '工作空间' } }
  ]
}
