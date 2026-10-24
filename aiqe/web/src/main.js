import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth.js'

import './styles/index.css'
import './styles/element-overrides.css'
import './styles/hljs-overrides.css'
import './styles/tech-theme.css'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)
app.use(ElementPlus, { locale: zhCn })

// 全局注册所有 Element Plus 图标（按需引用也行，这里全量方便）
for (const [name, comp] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, comp)
}

// ★ 关键：在路由注册之前先恢复登录态
// 之前刷新页面会跳登录，是因为 currentUser 仅在内存中，刷新后丢失导致路由守卫误判。
// 现在 auth.login 已把 user 持久化到 localStorage，这里在挂载前从 localStorage 恢复即可。
useAuthStore(pinia).restoreFromStorage()

app.mount('#app')
