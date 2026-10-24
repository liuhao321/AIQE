export default [
  { path: '/system/user/list', name: 'SystemUserList', component: () => import('./views/UserList.vue'), meta: { title: '用户管理' } },
  { path: '/system/user/form', name: 'SystemUserForm', component: () => import('./views/UserForm.vue'), meta: { title: '用户表单' } }
]
