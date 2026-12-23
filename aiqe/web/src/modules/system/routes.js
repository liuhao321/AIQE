/* modules/system/routes.js — 系统管理模块（用户 + 设置；角色先隐藏） */
import userRoutes from './user/routes.js'
import settingsRoutes from './settings/routes.js'
// import roleRoutes from './role/routes.js'  // 暂时隐藏

export default {
  name: 'system',
  menu: [
    {
      id: 'system', name: 'System', title: '系统管理', icon: 'Setting',
      children: [
        { id: 'system-user', name: 'SystemUserList', title: '用户管理', path: '/system/user/list', icon: 'UserFilled' },
        { id: 'system-settings', name: 'Settings', title: '系统设置', path: '/system/settings', icon: 'Tools' }
        // { id: 'system-role', name: 'SystemRole', title: '角色管理', path: '/system/role/list', icon: 'Shield' }
      ]
    }
  ],
  routes: [
    ...userRoutes,
    ...settingsRoutes
    // ...roleRoutes
  ]
}
