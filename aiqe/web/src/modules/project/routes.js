// modules/project/routes.js
// 菜单：一级目录（不再嵌套），包含 项目列表 + 工作空间（= 文件管理）
export default {
  name: 'project',
  menu: [
    { id: 'project-center', name: 'ProjectCenterList', title: '项目列表', path: '/project-center', icon: 'List' },
    { id: 'workspace',       name: 'Workspace',         title: '工作空间', path: '/workspace',       icon: 'FolderOpened' }
  ],
  routes: [
    { path: '/project-center', name: 'ProjectCenterList', component: () => import('./views/ProjectCenter.vue'), meta: { title: '项目列表' } },
    { path: '/workspace',       name: 'Workspace',        component: () => import('./views/Workspace.vue'),     meta: { title: '工作空间' } }
  ]
}
