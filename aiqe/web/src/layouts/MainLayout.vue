<template>
  <div class="app-home">
    <!-- 顶部栏 -->
    <header class="app-header">
      <div class="header-left">
        <div class="header-toggle" @click="toggleSidebar" title="折叠菜单">
          <el-icon><Menu /></el-icon>
        </div>
        <div class="header-logo">
          <div class="logo-icon">A</div>
          <span>AIQE</span>
        </div>
      </div>

      <div class="header-right">
        <!-- 核心功能导航：胶囊背景组（当前页白底高亮） -->
        <div class="header-nav-pill">
          <div class="nav-pill-item" :class="{ active: route.path === '/model' }" @click="goModelCenter">
            <el-icon><Cpu /></el-icon>
            <span>模型中心</span>
          </div>
          <div class="nav-pill-item" :class="{ active: route.path === '/prompt-center' }" @click="goPromptCenter">
            <el-icon><Document /></el-icon>
            <span>提示词中心</span>
          </div>
          <div class="nav-pill-item" :class="{ active: route.path === '/knowledge' }" @click="goKnowledge">
            <el-icon><Reading /></el-icon>
            <span>知识库</span>
          </div>
          <div class="nav-pill-item" :class="{ active: route.path === '/skill' }" @click="goSkillCenter">
            <el-icon><Collection /></el-icon>
            <span>Skill 中心</span>
          </div>
          <div class="nav-pill-item" :class="{ active: route.path === '/mcp' }" @click="goMcpCenter">
            <el-icon><Connection /></el-icon>
            <span>MCP 中心</span>
          </div>
          <div class="nav-pill-item" :class="{ active: route.path === '/agent' }" @click="goAgentCenter">
            <el-icon><Avatar /></el-icon>
            <span>智能体中心</span>
          </div>
        </div>
        <div class="header-divider"></div>
        <el-tooltip :content="chatStore.panelOpen ? '收起 AI 对话' : '展开 AI 对话'" placement="bottom">
          <div class="header-icon-btn" :class="{ active: chatStore.panelOpen }" @click="chatStore.togglePanel()">
            <el-icon><ChatDotRound /></el-icon>
          </div>
        </el-tooltip>
        <el-tooltip :content="theme.mode === 'dark' ? '切换到浅色' : '切换到深色'" placement="bottom">
          <div class="header-icon-btn" @click="onToggleTheme">
            <el-icon v-if="theme.mode === 'dark'"><Sunny /></el-icon>
            <el-icon v-else><Moon /></el-icon>
          </div>
        </el-tooltip>
        <el-tooltip content="全屏" placement="bottom">
          <div class="header-icon-btn" @click="toggleFullscreen">
            <el-icon><FullScreen /></el-icon>
          </div>
        </el-tooltip>
        <el-tooltip content="消息" placement="bottom">
          <div class="header-icon-btn" @click="onMsg">
            <el-icon><Bell /></el-icon>
            <span class="badge"></span>
          </div>
        </el-tooltip>

        <!-- 项目切换下拉 -->
        <el-dropdown trigger="click" @command="onProjectSwitch" placement="bottom-end">
          <div class="header-project">
            <el-icon class="project-icon"><Folder /></el-icon>
            <span class="project-name" :class="{ 'is-empty': !currentProjectName }">
              {{ currentProjectName || '选择项目' }}
            </span>
            <el-icon class="arrow"><CaretBottom /></el-icon>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <div class="project-dropdown-header">切换项目</div>
              <el-dropdown-item v-for="p in projects" :key="p.id" :command="p.id">
                <div class="project-item">
                  <el-icon><FolderOpened /></el-icon>
                  <span class="name">{{ p.name }}</span>
                  <el-tag v-if="p.isDefault" type="warning" size="small">默认</el-tag>
                  <el-icon v-if="p.id === currentProjectId" class="check"><Select /></el-icon>
                </div>
              </el-dropdown-item>
              <div v-if="!projects.length" class="project-empty">暂无可用项目</div>
              <el-dropdown-item divided @click="$router.push({ name: 'ProjectCenterList' })">
                <el-icon><Plus /></el-icon> 管理项目
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>

        <el-dropdown trigger="click" @command="onUserCmd">
          <div class="header-user">
            <div class="avatar">{{ userInitial }}</div>
            <span class="username">{{ userName }}</span>
            <el-icon><CaretBottom /></el-icon>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="profile">
                <el-icon><User /></el-icon> 个人中心
              </el-dropdown-item>
              <el-dropdown-item command="logout" divided>
                <el-icon><SwitchButton /></el-icon> 退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </header>

    <!-- 主体：侧栏 + Tab 内容 -->
    <div class="app-body">
      <!-- 左侧菜单 -->
      <aside class="app-sidebar" :class="{ collapsed: sidebarCollapsed }">
        <el-menu
          :default-active="activeMenu"
          :default-openeds="defaultOpeneds"
          :collapse="sidebarCollapsed"
          :collapse-transition="false"
          @select="onMenuSelect"
          class="app-menu"
        >
          <template v-for="item in menus" :key="item.id">
            <!-- 有子菜单 -->
            <el-sub-menu v-if="item.children && item.children.length" :index="item.id">
              <template #title>
                <el-icon><component :is="item.icon || 'Document'" /></el-icon>
                <span>{{ item.title }}</span>
              </template>
              <el-menu-item v-for="child in item.children" :key="child.id" :index="child.path">
                <el-icon><component :is="child.icon || 'Document'" /></el-icon>
                <template #title>{{ child.title }}</template>
              </el-menu-item>
            </el-sub-menu>
            <!-- 单项 -->
            <el-menu-item v-else :index="item.path">
              <el-icon><component :is="item.icon || 'Document'" /></el-icon>
              <template #title>{{ item.title }}</template>
            </el-menu-item>
          </template>
        </el-menu>
        <div class="sidebar-footer">
          <span class="status-dot"></span>
          <span v-if="!sidebarCollapsed">v1.0.0 · 2026.10</span>
        </div>
      </aside>

      <!-- 右侧 Tab + 路由出口 -->
      <section class="app-content">
        <div class="app-tabs">
          <div v-if="canScrollLeft" class="app-tab-scroll" title="向左滚动" @click="scrollTabsLeft">
            <el-icon><DArrowLeft /></el-icon>
          </div>
          <div class="app-tabs-strip" ref="tabsStripEl" @scroll="updateStripState">
            <div
              v-for="tab in tabsStore.tabs"
              :key="tab.id"
              class="app-tab"
              :class="{ active: tab.id === tabsStore.activeId, home: !tab.closable }"
              @click="onTabClick(tab)"
              :title="tab.title"
            >
              <span class="title">{{ tab.title }}</span>
              <span v-if="tab.closable !== false" class="close" @click.stop="tabsStore.close(tab.id)">×</span>
            </div>
          </div>
          <div class="app-tab-actions">
            <el-dropdown v-if="hasOverflow" trigger="click" popper-class="tab-overflow-popper" @command="onOverflowCmd">
              <span class="action-btn" title="更多标签页">
                <el-icon><DArrowRight /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item
                    v-for="t in tabsStore.tabs"
                    :key="t.id"
                    :command="t.id"
                    :class="{ active: t.id === tabsStore.activeId }"
                  >
                    <div class="tab-overflow-item">
                      <span class="t-title">{{ t.title }}</span>
                      <span v-if="t.closable !== false" class="t-close" @click.stop="tabsStore.close(t.id)">×</span>
                    </div>
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <span class="action-btn" @click="refreshActive" title="刷新当前">
              <el-icon><Refresh /></el-icon>
            </span>
            <el-dropdown trigger="click" @command="onTabCmd">
              <span class="action-btn" title="更多">
                <el-icon><MoreFilled /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="closeOther">关闭其他</el-dropdown-item>
                  <el-dropdown-item command="closeAll">关闭所有</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
        <div class="app-tab-content">
          <!-- 面包屑：跟随页面内容区（每个页面最上面），滚动时吸附在顶部 -->
          <div class="page-breadcrumb mono">
            <span v-for="(seg, idx) in breadcrumb" :key="idx" :class="idx === breadcrumb.length - 1 ? 'current' : ''">
              {{ seg }}
              <span v-if="idx < breadcrumb.length - 1" class="sep">/</span>
            </span>
          </div>
          <router-view v-slot="{ Component, route }">
            <keep-alive :include="tabsStore.cachedNames">
              <component :is="Component" :key="route.fullPath" class="tab-page-view" />
            </keep-alive>
          </router-view>
        </div>
      </section>

      <!-- 右侧停靠的 AI 对话面板（挤压式：主内容区自动变窄） -->
      <ChatPanel />
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Menu, FullScreen, Bell, CaretBottom, User, SwitchButton,
  Refresh, MoreFilled, Sunny, Moon, Folder, FolderOpened, Select, Plus, ChatDotRound, Cpu, Document, Collection, Connection, Avatar, Reading, DArrowRight, DArrowLeft
} from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth.js'
import { useTabsStore } from '../stores/tabs.js'
import { useThemeStore } from '../stores/theme.js'
import { useCurrentProjectStore } from '../stores/currentProject.js'
import { useChatStore } from '../stores/chat.js'
import { collectAllMenus } from '../modules/index.js'
import { projectApi } from '../api/project.js'
import ChatPanel from '../modules/chat/components/ChatPanel.vue'

const auth = useAuthStore()
const tabsStore = useTabsStore()
const theme = useThemeStore()
const currentProjectStore = useCurrentProjectStore()
const chatStore = useChatStore()
const routerInstance = useRouter()
const route = useRoute()

const menus = collectAllMenus()
const sidebarCollapsed = ref(true) // 左侧菜单默认折叠
// 默认展开的父级菜单（如 "AI 自动化"）
const defaultOpeneds = menus.filter(m => m.children && m.children.length && m.id === 'ai-automation').map(m => m.id)

const userName = computed(() => auth.currentUser?.name || auth.currentUser?.username || 'User')
const userInitial = computed(() => (auth.currentUser?.name || auth.currentUser?.username || 'U').slice(0, 1).toUpperCase())

const activeMenu = computed(() => route.path)

const breadcrumb = computed(() => {
  const path = route.path
  if (path === '/dashboard') return ['首页', '仪表盘']
  // 跟踪父级链：parent -> current
  let parentTitle = null
  let currentTitle = null
  function find(items) {
    for (const m of items) {
      if (m.path === path) { currentTitle = m.title; return true }
      if (m.children) {
        const before = currentTitle
        if (find(m.children)) { parentTitle = m.title; return true }
      }
    }
    return false
  }
  find(menus)
  if (!currentTitle) currentTitle = route.meta?.title || path
  return parentTitle ? ['首页', parentTitle, currentTitle] : ['首页', currentTitle]
})

function toggleSidebar() { sidebarCollapsed.value = !sidebarCollapsed.value }

// ===== 项目切换下拉 =====
const currentProjectId = computed(() => currentProjectStore.currentProjectId)
const currentProjectName = computed(() => currentProjectStore.currentName)
const projects = computed(() => currentProjectStore.projects)

async function loadProjects() {
  try {
    const list = await projectApi.list()
    currentProjectStore.setProjects(list)
  } catch { /* 静默失败 */ }
}

async function onProjectSwitch(projectId) {
  // command 默认值是空对象（如「管理项目」项未设 command），直接忽略，只处理真实的项目 id
  if (projectId == null || typeof projectId === 'object' || projectId === '') return
  if (projectId === currentProjectStore.currentProjectId) return
  const target = currentProjectStore.projects.find(x => x.id === projectId)
  if (!target) {
    ElMessage.warning('所选项目不存在或已失效')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定要切换到项目「${target.name}」吗？切换后会刷新当前项目相关的文件树与数据。`,
      '切换项目',
      { confirmButtonText: '确定切换', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return  // 用户取消
  }
  currentProjectStore.setProject(target)
  ElMessage.success(`已切换到「${target.name}」`)
  // 派发事件，让所有依赖 currentProject 的业务组件（Workspace / FileManager 等）自行刷新
  window.dispatchEvent(new CustomEvent('aiqe:project-switched', { detail: { projectId } }))
  window.dispatchEvent(new CustomEvent('aiqe:current-project-changed', { detail: { project: target } }))
}

function toggleFullscreen() {
  if (!document.fullscreenElement) document.documentElement.requestFullscreen()
  else document.exitFullscreen()
}

function onToggleTheme() { theme.toggle() }

function onMsg() { ElMessage.info('暂无新消息（演示）') }

// ===== 模型中心（顶栏入口）=====
function goModelCenter() {
  routerInstance.push('/model').catch(() => {})
}

// ===== 提示词中心（顶栏入口）=====
function goPromptCenter() {
  routerInstance.push('/prompt-center').catch(() => {})
}

// ===== 知识库（顶栏入口）=====
function goKnowledge() {
  routerInstance.push('/knowledge').catch(() => {})
}

// ===== Skill 中心（顶栏入口）=====
function goSkillCenter() {
  routerInstance.push('/skill').catch(() => {})
}

// ===== MCP 中心（顶栏入口）=====
function goMcpCenter() {
  routerInstance.push('/mcp').catch(() => {})
}

// ===== 智能体中心（顶栏入口）=====
function goAgentCenter() {
  routerInstance.push('/agent').catch(() => {})
}

onMounted(() => {
  // 0) 标签条溢出检测（>> 更多标签按钮），并监听容器宽度变化（侧栏折叠/对话面板开合）
  updateStripState()
  if (tabsStripEl.value) {
    stripResizeObserver = new ResizeObserver(updateStripState)
    stripResizeObserver.observe(tabsStripEl.value)
  }
  // 1) 从 localStorage 恢复当前项目 id
  currentProjectStore.init()
  // 2) 拉项目列表（setProjects 会按 id 自动恢复 currentProject）
  loadProjects()
  // 3) 静默拉一次当前用户（不刷新跳登录）
  if (auth.token) auth.fetchMe().catch(() => {})
})

onBeforeUnmount(() => {
  stripResizeObserver?.disconnect()
  stripResizeObserver = null
})

function onUserCmd(cmd) {
  if (cmd === 'profile') {
    routerInstance.push({ name: 'Profile', query: { t: Date.now() } }).catch(() => {})
  } else if (cmd === 'logout') {
    ElMessageBox.confirm('确定要退出当前账号吗？', '退出登录', {
      confirmButtonText: '退出', cancelButtonText: '取消', type: 'warning'
    }).then(() => {
      auth.logout()
      tabsStore.closeAll()
      routerInstance.replace('/login')
    }).catch(() => {})
  }
}

function onMenuSelect(path) {
  if (path !== route.path) routerInstance.push(path).catch(() => {})
}

function onTabClick(tab) {
  if (tab.id !== tabsStore.activeId) {
    tabsStore.active(tab.id)
    routerInstance.push({ path: tab.path, query: tab.query || {} }).catch(() => {})
  }
}

function refreshActive() {
  // 通过 key 强制重渲染：router.go(0) 简单粗暴但有效
  // Vue 提供的最佳方式：使用 provide/inject 让组件重置，这里用 key 切换
  location.reload()
}

function onTabCmd(cmd) {
  if (cmd === 'closeOther') tabsStore.closeOther(tabsStore.activeId)
  else if (cmd === 'closeAll') {
    tabsStore.closeAll()
    if (tabsStore.tabs[0]) routerInstance.push(tabsStore.tabs[0].path).catch(() => {})
  }
}

// ===== 标签页溢出：超宽时隐藏尾部标签，「>>」下拉查看；左侧「<<」滚动回看 =====
const tabsStripEl = ref(null)
const hasOverflow = ref(false)
const canScrollLeft = ref(false)
let stripResizeObserver = null

function updateStripState() {
  nextTick(() => {
    const el = tabsStripEl.value
    if (!el) return
    hasOverflow.value = el.scrollWidth > el.clientWidth + 1
    canScrollLeft.value = el.scrollLeft > 2
  })
}

function scrollTabsLeft() {
  tabsStripEl.value?.scrollBy({ left: -240, behavior: 'smooth' })
}

// 标签数量/标题变化时重新测量
watch(
  () => tabsStore.tabs.map(t => `${t.id}:${t.title}`).join('|'),
  updateStripState
)

// 切换激活 tab 时自动滚动到可见区域
watch(() => tabsStore.activeId, () => {
  nextTick(() => {
    tabsStripEl.value?.querySelector('.app-tab.active')
      ?.scrollIntoView({ behavior: 'smooth', inline: 'nearest', block: 'nearest' })
  })
})

function onOverflowCmd(id) {
  const tab = tabsStore.tabs.find(t => t.id === id)
  if (!tab || tab.id === tabsStore.activeId) return
  tabsStore.active(tab.id)
  routerInstance.push({ path: tab.path, query: tab.query || {} }).catch(() => {})
}
</script>

<style scoped>
.app-home { display: flex; flex-direction: column; height: 100vh; overflow: hidden; background: transparent; }

/* 顶部栏 */
.app-header {
  height: 56px; flex-shrink: 0;
  background: rgba(2, 6, 23, 0.7);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border-bottom: 1px solid var(--color-border);
  display: flex; align-items: center;
  padding: 0 16px;
  position: relative; z-index: 10;
}
.app-header::after {
  content: '';
  position: absolute; left: 0; right: 0; bottom: -1px; height: 1px;
  background: linear-gradient(90deg, transparent, var(--color-border-glow) 30%, var(--color-border-purple) 70%, transparent);
  opacity: 0.6;
}
.header-left { display: flex; align-items: center; gap: 12px; width: 220px; flex-shrink: 0; }
.header-toggle {
  width: 32px; height: 32px; border-radius: var(--radius);
  display: flex; align-items: center; justify-content: center;
  color: var(--color-text-2); cursor: pointer; transition: var(--transition);
}
.header-toggle:hover { color: var(--color-primary); background: var(--bg-hover); }
.header-logo { display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600; color: var(--color-text); }
.header-logo .logo-icon {
  width: 32px; height: 32px; border-radius: var(--radius);
  background: linear-gradient(135deg, var(--color-primary), var(--color-secondary));
  color: #02131e; display: flex; align-items: center; justify-content: center;
  font-size: 16px; font-weight: 700;
  box-shadow: 0 0 16px var(--glow-primary), inset 0 0 8px rgba(255,255,255,0.2);
}
.header-right { display: flex; align-items: center; gap: 4px; margin-left: auto; }
.header-icon-btn {
  width: 36px; height: 36px; border-radius: var(--radius);
  display: flex; align-items: center; justify-content: center;
  color: var(--color-text-2); cursor: pointer; transition: var(--transition);
  position: relative;
  font-size: 16px;
}
.header-icon-btn:hover { background: var(--bg-hover); color: var(--color-primary); }
/* AI 对话面板展开时高亮 */
.header-icon-btn.active { color: var(--color-primary); background: rgba(0, 212, 255, 0.12); }
/* 核心功能导航：胶囊背景组（参考稿方案一：整体浅底胶囊 + 当前页高亮浮起） */
.header-nav-pill {
  display: flex; align-items: center; gap: 4px;
  padding: 4px; border-radius: 8px;
  background: var(--bg-surface-2);
  border: 1px solid var(--color-border);
}
.nav-pill-item {
  display: flex; align-items: center; gap: 6px;
  height: 28px; padding: 0 12px; border-radius: 6px;
  font-size: 13px; color: var(--color-text-2);
  cursor: pointer; transition: var(--transition);
  white-space: nowrap;
}
.nav-pill-item:hover { color: var(--color-text); background: var(--bg-hover); }
.nav-pill-item.active {
  background: var(--bg-surface);
  color: var(--color-primary);
  font-weight: 500;
  box-shadow: var(--shadow-sm);
}
/* 导航组与辅助工具区分隔线 */
.header-divider {
  width: 1px; height: 20px;
  background: var(--color-border);
  margin: 0 8px;
  flex-shrink: 0;
}
.header-icon-btn .badge {
  position: absolute; top: 8px; right: 8px;
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--color-danger);
  box-shadow: 0 0 8px var(--glow-danger);
  animation: pulse-glow 2s ease-in-out infinite;
}
.header-user {
  display: flex; align-items: center; gap: 8px;
  padding: 0 12px; height: 40px; border-radius: var(--radius);
  cursor: pointer; transition: var(--transition);
  margin-left: 4px; outline: none;
}
.header-user:hover { background: var(--bg-hover); }

/* 项目切换下拉（顶栏） */
.header-project {
  display: flex; align-items: center; gap: 6px;
  height: 36px;
  padding: 0 12px;
  border-radius: var(--radius);
  background: var(--bg-surface);
  border: 1px solid var(--color-border-glow);
  cursor: pointer;
  transition: var(--transition);
  max-width: 200px;
  margin-left: 4px;
  box-shadow: 0 0 8px rgba(0, 212, 255, 0.1);
}
.header-project:hover { background: var(--bg-hover); box-shadow: 0 0 12px rgba(0, 212, 255, 0.25); }
.header-project .project-icon { color: var(--color-primary); font-size: 14px; flex-shrink: 0; }
.header-project .project-name {
  font-size: 13px; color: var(--color-text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  max-width: 140px;
}
.header-project .project-name.is-empty { color: var(--color-text-3); font-style: italic; }
.header-project .arrow { color: var(--color-text-3); font-size: 10px; flex-shrink: 0; }
.project-dropdown-header {
  padding: 8px 16px 4px; font-size: 11px; color: var(--color-text-3);
  font-family: var(--font-mono); letter-spacing: 0.5px;
  text-transform: uppercase;
}
.project-item {
  display: flex; align-items: center; gap: 8px;
  min-width: 200px;
  padding: 2px 0;
}
.project-item .name { flex: 1; }
.project-item .check { color: var(--color-accent); }
.project-empty { padding: 12px 16px; color: var(--color-text-3); font-size: 12px; text-align: center; }
.header-user .avatar {
  width: 28px; height: 28px; border-radius: 50%;
  background: linear-gradient(135deg, var(--color-primary), var(--color-secondary));
  color: #02131e; font-size: 12px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 0 12px var(--glow-primary);
}
.header-user .username { color: var(--color-text); font-size: 13px; }

/* 主体 */
.app-body { flex: 1; display: flex; min-height: 0; }

/* 侧栏 */
.app-sidebar {
  width: 220px; flex-shrink: 0;
  background: linear-gradient(180deg, rgba(2, 6, 23, 0.95), rgba(10, 14, 39, 0.95));
  border-right: 1px solid var(--color-border);
  display: flex; flex-direction: column;
  transition: width 0.2s ease;
  position: relative;
  overflow: hidden;
}
.app-sidebar::before {
  content: '';
  position: absolute; left: 0; top: 0; bottom: 0; width: 1px;
  background: linear-gradient(180deg, transparent, var(--color-border-glow) 50%, transparent);
  opacity: 0.5;
}
.app-sidebar.collapsed { width: 64px; }
.app-menu {
  flex: 1; overflow-y: auto; border-right: none !important;
  padding: 10px 0;
  --el-menu-item-height: 40px;
  --el-menu-sub-item-height: 32px;
}
.app-menu::-webkit-scrollbar { width: 4px; }
.app-menu::-webkit-scrollbar-thumb { background: rgba(0, 212, 255, 0.2); border-radius: 2px; }

/* ===== 参考稿「优化版（层次感）」 =====
   一级：500 字重 + hover 浅底；选中淡色底 + 品牌色 + 左侧圆角竖条
   二级：缩进 + 小字号 + 次级灰；选中仅品牌色文字（无底框、无竖条）
   顶层分组之间：细分隔线 */
.app-menu :deep(.el-menu-item),
.app-menu :deep(.el-sub-menu__title) {
  margin: 2px 8px;
  border-radius: 8px;
}

/* 一级：独立菜单项 */
.app-menu > :deep(.el-menu-item) {
  color: var(--color-text) !important;
  font-size: 14px;
  font-weight: 500;
}
.app-menu > :deep(.el-menu-item:hover) {
  color: var(--color-text) !important;
  background: var(--bg-hover) !important;
}
.app-menu > :deep(.el-menu-item.is-active) {
  color: var(--color-primary) !important;
  background: rgba(0, 212, 255, 0.10) !important;
}
/* 选中项左侧 60% 高圆角竖条 */
.app-menu > :deep(.el-menu-item.is-active)::after {
  content: '';
  position: absolute;
  left: 0; top: 50%; transform: translateY(-50%);
  width: 3px; height: 60%;
  border-radius: 0 4px 4px 0;
  background: var(--color-primary);
  box-shadow: 0 0 8px var(--glow-primary);
}

/* 一级：分组折叠标题 */
.app-menu > :deep(.el-sub-menu > .el-sub-menu__title) {
  color: var(--color-text) !important;
  font-size: 14px;
  font-weight: 500;
}
.app-menu > :deep(.el-sub-menu > .el-sub-menu__title:hover) {
  background: var(--bg-hover) !important;
}
.app-menu > :deep(.el-sub-menu > .el-sub-menu__title > span) {
  color: inherit !important;
  font-weight: 500;
}
.app-menu > :deep(.el-sub-menu.is-active > .el-sub-menu__title .el-icon:first-child) {
  color: var(--color-primary);
}

/* 二级菜单：缩进 + 小字号 + 次级灰 */
.app-menu :deep(.el-sub-menu .el-menu-item) {
  color: var(--color-text-3) !important;
  font-size: 13px;
  font-weight: 400;
}
.app-menu :deep(.el-sub-menu .el-menu-item .el-icon) {
  font-size: 14px;
}
.app-menu :deep(.el-sub-menu .el-menu-item:hover) {
  color: var(--color-text) !important;
  background: var(--bg-hover) !important;
}
.app-menu :deep(.el-sub-menu .el-menu-item.is-active) {
  color: var(--color-primary) !important;
  background: transparent !important;
  font-weight: 500;
}

/* 顶层分组分隔线（折叠时隐藏） */
.app-menu > :deep(.el-sub-menu),
.app-menu > :deep(.el-sub-menu + li) {
  position: relative;
  margin-top: 6px;
}
.app-menu > :deep(.el-sub-menu)::before,
.app-menu > :deep(.el-sub-menu + li)::before {
  content: '';
  position: absolute;
  top: -4px; left: 14px; right: 14px;
  height: 1px;
  background: var(--color-border);
  opacity: 0.7;
}
.app-sidebar.collapsed .app-menu > :deep(.el-sub-menu)::before,
.app-sidebar.collapsed .app-menu > :deep(.el-sub-menu + li)::before {
  display: none;
}

/* 折叠时：保持选中可辨识 */
.app-sidebar.collapsed .app-menu :deep(.el-menu-item.is-active) {
  color: var(--color-primary) !important;
  background: rgba(0, 212, 255, 0.16) !important;
}
.app-sidebar.collapsed .app-menu :deep(.el-sub-menu.is-active > .el-sub-menu__title) {
  color: var(--color-primary) !important;
  background: rgba(0, 212, 255, 0.16) !important;
}

.sidebar-footer {
  padding: 12px 16px;
  border-top: 1px solid var(--color-border);
  font-size: 11px;
  color: var(--color-text-4);
  font-family: var(--font-mono);
  display: flex; align-items: center; gap: 8px;
}
.sidebar-footer .status-dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--color-accent);
  box-shadow: 0 0 6px var(--glow-success);
  animation: pulse-glow 2s ease-in-out infinite;
}

/* Tab */
.app-content { flex: 1; display: flex; flex-direction: column; min-width: 0; background: transparent; }
.app-tabs {
  height: 40px; flex-shrink: 0;
  background: rgba(2, 6, 23, 0.5);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--color-border);
  display: flex; align-items: center;
  padding: 0 8px;
  overflow: hidden;
}
/* 标签条：超宽部分隐藏，由「>>」更多标签下拉承载 */
.app-tabs-strip {
  display: flex; align-items: center;
  flex: 1; min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
}
.app-tabs-strip::-webkit-scrollbar { display: none; }
/* 左侧「<<」滚动按钮：标签条向右滚过后出现 */
.app-tab-scroll {
  width: 22px; height: 26px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  margin-right: 4px;
  border-radius: var(--radius-sm);
  color: var(--color-text-3); cursor: pointer;
  font-size: 12px;
  transition: var(--transition);
}
.app-tab-scroll:hover { background: var(--bg-hover); color: var(--color-primary); }
.app-tab {
  display: inline-flex; align-items: center; gap: 6px;
  height: 28px; padding: 0 12px;
  margin-right: 4px;
  border: 1px solid transparent;
  background: transparent;
  border-radius: var(--radius);
  font-size: 12px; color: var(--color-text-3);
  cursor: pointer; user-select: none;
  transition: var(--transition);
  white-space: nowrap;
}
.app-tab:hover { color: var(--color-text); background: rgba(0, 212, 255, 0.06); }
.app-tab.active {
  color: var(--color-primary);
  background: rgba(0, 212, 255, 0.1);
  border-color: var(--color-border-glow);
  box-shadow: 0 0 12px rgba(0, 212, 255, 0.15);
}
.app-tab .close {
  width: 14px; height: 14px; border-radius: 50%;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 10px; transition: var(--transition);
  margin-left: 2px;
}
.app-tab .close:hover { background: rgba(244, 63, 94, 0.2); color: var(--color-danger); }

.app-tab.home .close { display: none; }
.app-tab-actions { display: flex; align-items: center; gap: 2px; padding-left: 8px; border-left: 1px solid var(--color-border); margin-left: 4px; flex-shrink: 0; }
.app-tab-actions .action-btn {
  width: 26px; height: 26px; border-radius: var(--radius-sm);
  display: flex; align-items: center; justify-content: center;
  color: var(--color-text-3); cursor: pointer; transition: var(--transition);
  font-size: 12px;
}
.app-tab-actions .action-btn:hover { background: var(--bg-hover); color: var(--color-primary); }

.app-tab-content {
  flex: 1; position: relative; min-height: 0; overflow: auto;
  display: flex; flex-direction: column;
}

/* 页面级面包屑：位于每个页面内容最上面，滚动时吸附在 tab 内容区顶部 */
.page-breadcrumb {
  position: sticky; top: 0; z-index: 5;
  flex: none;
  padding: 10px 20px;
  font-size: 13px;
  color: var(--color-text-3);
  background: var(--bg-base);
  border-bottom: 1px solid var(--color-border);
}
.page-breadcrumb .sep { margin: 0 6px; color: var(--color-text-4); }
.page-breadcrumb .current { color: var(--color-text); }

/* 路由页面：占满面包屑以外的受约束空间；全高页面（对话/表格）内部自行滚动，
   普通页面内容超出时由 .app-tab-content 滚动 */
.tab-page-view {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
</style>
