<template>
  <div class="settings-page">
    <!-- 页头 -->
    <header class="settings-header">
      <div class="header-text">
        <h1>系统设置</h1>
        <p class="text-2">管理平台基础配置、外观偏好与本地数据</p>
      </div>
      <el-button type="primary" :icon="Check" @click="onSave">保存设置</el-button>
    </header>

    <div class="settings-layout">
      <!-- 左侧分类导航 -->
      <aside class="settings-nav">
        <button
          v-for="s in sections"
          :key="s.id"
          class="nav-item"
          :class="{ active: activeSection === s.id }"
          @click="scrollTo(s.id)"
        >
          <el-icon><component :is="s.icon" /></el-icon>
          <span>{{ s.label }}</span>
        </button>
      </aside>

      <!-- 右侧设置面板 -->
      <main class="settings-content">
        <!-- 通用 -->
        <section id="sec-general" class="set-card">
          <div class="set-card-head">
            <span class="set-icon"><el-icon><Setting /></el-icon></span>
            <div>
              <h3>通用</h3>
              <p class="text-3">平台名称与列表展示偏好</p>
            </div>
          </div>
          <div class="set-body">
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">平台名称</span>
                <span class="row-desc text-3">显示在登录页与浏览器标题中</span>
              </div>
              <el-input v-model="form.siteName" class="row-control input-w" placeholder="请输入平台名称" />
            </div>
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">每页条数</span>
                <span class="row-desc text-3">列表页默认的分页大小</span>
              </div>
              <el-select v-model="form.pageSize" class="row-control input-w">
                <el-option v-for="n in [10, 20, 50, 100]" :key="n" :label="n + ' 条/页'" :value="String(n)" />
              </el-select>
            </div>
          </div>
        </section>

        <!-- 外观 -->
        <section id="sec-appearance" class="set-card">
          <div class="set-card-head">
            <span class="set-icon"><el-icon><Brush /></el-icon></span>
            <div>
              <h3>外观</h3>
              <p class="text-3">选择界面主题风格</p>
            </div>
          </div>
          <div class="set-body">
            <div class="theme-cards">
              <div
                class="theme-card"
                :class="{ selected: theme.mode === 'dark' }"
                @click="selectTheme('dark')"
              >
                <div class="theme-preview dark">
                  <span class="tp-bar"></span>
                  <span class="tp-block"></span>
                  <span class="tp-line"></span>
                </div>
                <div class="theme-meta">
                  <span class="theme-name">深色 · 蓝白科技 <el-tag v-if="theme.mode === 'dark'" size="small" type="primary" effect="light">当前</el-tag></span>
                  <span class="row-desc text-3">深蓝背景 + 科技蓝点缀</span>
                </div>
              </div>
              <div
                class="theme-card"
                :class="{ selected: theme.mode === 'light' }"
                @click="selectTheme('light')"
              >
                <div class="theme-preview light">
                  <span class="tp-bar"></span>
                  <span class="tp-block"></span>
                  <span class="tp-line"></span>
                </div>
                <div class="theme-meta">
                  <span class="theme-name">浅色 · 蓝白 <el-tag v-if="theme.mode === 'light'" size="small" type="primary" effect="light">当前</el-tag></span>
                  <span class="row-desc text-3">浅色背景，清爽护眼</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <!-- 通知 -->
        <section id="sec-notify" class="set-card">
          <div class="set-card-head">
            <span class="set-icon"><el-icon><Bell /></el-icon></span>
            <div>
              <h3>通知</h3>
              <p class="text-3">控制消息提醒方式</p>
            </div>
          </div>
          <div class="set-body">
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">系统通知</span>
                <span class="row-desc text-3">开启新消息的站内提醒</span>
              </div>
              <el-switch v-model="form.notify" />
            </div>
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">邮件通知</span>
                <span class="row-desc text-3">通过邮件接收重要消息</span>
                <el-tag size="small" type="info" effect="plain">规划中</el-tag>
              </div>
              <el-switch v-model="form.email" disabled />
            </div>
          </div>
        </section>

        <!-- 数据管理 -->
        <section id="sec-data" class="set-card danger-card">
          <div class="set-card-head">
            <span class="set-icon danger"><el-icon><Delete /></el-icon></span>
            <div>
              <h3>数据管理</h3>
              <p class="text-3">清空本地演示数据，操作不可恢复</p>
            </div>
          </div>
          <div class="set-body">
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">清空所有演示数据</span>
                <span class="row-desc text-3">删除浏览器 localStorage 中的全部 aiqe 数据（包括用户、当前会话等），清空后跳转登录页</span>
              </div>
              <el-button type="danger" plain :icon="Delete" @click="onResetData">清空数据</el-button>
            </div>
          </div>
        </section>

        <!-- 关于 -->
        <section id="sec-about" class="set-card">
          <div class="set-card-head">
            <span class="set-icon"><el-icon><InfoFilled /></el-icon></span>
            <div>
              <h3>关于</h3>
              <p class="text-3">版本与技术栈信息</p>
            </div>
          </div>
          <div class="set-body about-body">
            <div class="about-row"><span class="about-key">版本</span><span class="about-val mono">v2.0.0-demo</span></div>
            <div class="about-row"><span class="about-key">技术栈</span><span class="about-val">Vue 3 + Vite + Element Plus + Pinia + Vue Router</span></div>
            <div class="about-row"><span class="about-key">数据存储</span><span class="about-val">浏览器 localStorage</span></div>
            <div class="about-row"><span class="about-key">目录结构</span><span class="about-val">模块化分层，业务模块自包含，扩展新功能不改旧代码</span></div>
          </div>
        </section>
      </main>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Check, Setting, Brush, Bell, Delete, InfoFilled } from '@element-plus/icons-vue'
import { useAuthStore } from '../../../../stores/auth.js'
import { useTabsStore } from '../../../../stores/tabs.js'
import { useThemeStore } from '../../../../stores/theme.js'
import { storage } from '../../../../utils/storage.js'

const router = useRouter()
const auth = useAuthStore()
const tabs = useTabsStore()
const theme = useThemeStore()

const sections = [
  { id: 'sec-general', label: '通用', icon: Setting },
  { id: 'sec-appearance', label: '外观', icon: Brush },
  { id: 'sec-notify', label: '通知', icon: Bell },
  { id: 'sec-data', label: '数据管理', icon: Delete },
  { id: 'sec-about', label: '关于', icon: InfoFilled },
]
const activeSection = ref('sec-general')

const form = reactive({ siteName: 'AIQE 测试管理平台', pageSize: '10', notify: true, email: false })

onMounted(() => {
  const saved = storage.get('site-settings', null)
  if (saved) Object.assign(form, saved)
})

function scrollTo(id) {
  activeSection.value = id
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

/** 切换主题：立即生效并持久化（stores/theme.js） */
function selectTheme(mode) {
  theme.setMode(mode)
}

function onSave() {
  storage.set('site-settings', { ...form })
  ElMessage.success('设置已保存（本地）')
}

function onResetData() {
  ElMessageBox.confirm('此操作会清空所有 localStorage 演示数据（包括用户、当前会话等），确定继续？', '清空所有数据', {
    confirmButtonText: '清空', cancelButtonText: '取消', type: 'warning'
  }).then(() => {
    Object.keys(localStorage).filter(k => k.startsWith('aiqe:')).forEach(k => localStorage.removeItem(k))
    auth.logout()
    tabs.closeAll()
    ElMessage.success('已清空，3 秒后跳转到登录页')
    setTimeout(() => router.push('/login'), 3000)
  }).catch(() => {})
}
</script>

<style scoped>
.settings-page { display: block; width: 100%; padding: 0 0 32px; }

/* 页头：与内容区同宽对齐（参考环境页 page-action-bar） */
.settings-header {
  display: flex; align-items: center; justify-content: space-between;
  max-width: 1440px;
  margin: 0 auto 20px;
}
.header-text h1 {
  margin: 0 0 4px;
  font-size: 22px; font-weight: 700;
  color: var(--color-text);
  display: flex; align-items: center; gap: 10px;
}
.header-text h1::before {
  content: "";
  width: 4px; height: 20px;
  background: var(--color-primary);
  border-radius: 2px;
}
.header-text p { margin: 0; font-size: 13px; }

/* 布局：左导航 + 右内容（宽度限制仅作用于内容区，头部不动） */
.settings-layout {
  display: flex; gap: 20px;
  align-items: flex-start;
  max-width: 1440px;
  margin: 0 auto;
}

/* 左侧导航 */
.settings-nav {
  width: 168px;
  flex-shrink: 0;
  position: sticky;
  top: 16px;
  display: flex; flex-direction: column; gap: 4px;
  padding: 10px 8px;
  background: rgba(148, 163, 184, 0.04);
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.nav-item {
  display: flex; align-items: center; gap: 10px;
  width: 100%;
  padding: 10px 12px;
  border: none; border-radius: 8px;
  background: transparent;
  color: var(--color-text-2);
  font-size: 13.5px;
  cursor: pointer;
  transition: var(--transition);
  text-align: left;
}
.nav-item:hover { background: rgba(148, 163, 184, 0.08); color: var(--color-text); }
.nav-item.active {
  background: color-mix(in srgb, var(--color-primary) 14%, transparent);
  color: var(--color-primary);
  font-weight: 500;
}
.nav-item .el-icon { font-size: 16px; }

/* 右侧内容 */
.settings-content { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 16px; scroll-behavior: smooth; }

/* 设置卡片 */
.set-card {
  background: rgba(148, 163, 184, 0.04);
  border: 1px solid var(--color-border);
  border-radius: 10px;
  overflow: hidden;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
  scroll-margin-top: 16px;
}
.set-card-head {
  display: flex; align-items: center; gap: 12px;
  padding: 14px 20px;
  border-bottom: 1px solid var(--color-border);
}
.set-card-head h3 { margin: 0; font-size: 15px; font-weight: 600; color: var(--color-text); }
.set-card-head p { margin: 2px 0 0; font-size: 12px; }
.set-icon {
  width: 34px; height: 34px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  border-radius: 8px;
  background: color-mix(in srgb, var(--color-primary) 14%, transparent);
  color: var(--color-primary);
  font-size: 17px;
}
.set-icon.danger {
  background: rgba(244, 63, 94, 0.12);
  color: #f43f5e;
}
.danger-card { border-color: rgba(244, 63, 94, 0.35); }

.set-body { padding: 6px 20px; }

/* 设置行 */
.set-row {
  display: flex; align-items: center; justify-content: space-between; gap: 24px;
  padding: 14px 0;
}
.set-row + .set-row { border-top: 1px solid rgba(148, 163, 184, 0.08); }
.row-text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row-label { font-size: 13.5px; font-weight: 500; color: var(--color-text); display: flex; align-items: center; gap: 8px; }
.row-desc { font-size: 12px; line-height: 1.6; }
.row-control { flex-shrink: 0; }
.input-w { width: 320px; max-width: 45%; }

/* 主题选择卡片 */
.theme-cards { display: flex; gap: 14px; padding: 14px 0; flex-wrap: wrap; }
.theme-card {
  width: 220px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  padding: 12px;
  display: flex; flex-direction: column; gap: 10px;
  transition: var(--transition);
  cursor: pointer;
  background: rgba(148, 163, 184, 0.03);
}
.theme-card.selected {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 1px var(--color-primary);
}
.theme-card.disabled { opacity: 0.55; cursor: not-allowed; }
.theme-card:not(.selected):hover {
  border-color: color-mix(in srgb, var(--color-primary) 55%, var(--color-border));
  transform: translateY(-2px);
}
.theme-preview {
  height: 84px;
  border-radius: 6px;
  padding: 10px;
  display: flex; flex-direction: column; gap: 6px;
  border: 1px solid rgba(148, 163, 184, 0.25);
}
.theme-preview.dark { background: #0b1526; }
.theme-preview.light { background: #f1f5f9; }
.tp-bar { width: 40%; height: 8px; border-radius: 4px; background: var(--color-primary); opacity: 0.85; }
.tp-block { width: 100%; flex: 1; border-radius: 4px; background: rgba(148, 163, 184, 0.25); }
.tp-line { width: 70%; height: 6px; border-radius: 3px; background: rgba(148, 163, 184, 0.35); }
.theme-meta { display: flex; flex-direction: column; gap: 2px; }
.theme-name { font-size: 13px; font-weight: 500; color: var(--color-text); display: flex; align-items: center; gap: 8px; }

/* 关于 */
.about-body { padding: 10px 20px 14px; }
.about-row {
  display: flex; gap: 16px;
  padding: 9px 0;
  font-size: 13px;
  line-height: 1.7;
}
.about-row + .about-row { border-top: 1px solid rgba(148, 163, 184, 0.08); }
.about-key { width: 72px; flex-shrink: 0; color: var(--color-text-3); }
.about-val { color: var(--color-text); word-break: break-all; }

/* 浅色主题适配（预留） */
:global(.is-light) .set-card { background: #ffffff; }
:global(.is-light) .settings-nav { background: #ffffff; }
:global(.is-light) .theme-card { background: #f8fafc; }
</style>
