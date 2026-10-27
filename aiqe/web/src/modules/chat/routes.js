/* modules/chat/routes.js — AI 对话
 * 路由固定在 /workspace/chat
 */
export default {
  name: 'chat',
  menu: [
    {
      id: 'chat',
      name: 'Chat',
      title: 'AI 对话',
      icon: 'ChatDotRound',
      path: '/workspace/chat',
    },
  ],
  routes: [
    {
      path: '/workspace/chat',
      name: 'Chat',
      component: () => import('./views/ChatView.vue'),
      meta: { title: 'AI 对话' },
    },
  ],
}
