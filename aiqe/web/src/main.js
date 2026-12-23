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
useAuthStore(pinia).restoreFromStorage()
app.use(router)
app.use(ElementPlus, { locale: zhCn })

// 全局注册所有 Element Plus 图标（按需引用也行，这里全量方便）
for (const [name, comp] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, comp)
}

app.mount('#app')
