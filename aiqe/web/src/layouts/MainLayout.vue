<template>
  <div class="app-home">
    <!-- 顶部栏 -->
    <header class="app-header">
      <div class="header-left">
        <div class="header-toggle" @click="toggleSidebar" :title="sidebarCollapsed ? '展开菜单' : '折叠菜单'">
          <el-icon><Menu /></el-icon>
        </div>
        <div class="header-logo">
          <div class="logo-icon">A</div>
          <span>AIQE</span>
        </div>
      </div>

      <div class="header-right">
        <button v-if="currentProjectId" class="nav-link knowledge-link" @click="$router.push('/knowledge')"><el-icon><Reading /></el-icon>知识库</button>
        <el-dropdown v-if="currentProjectId" trigger="click" @command="path => $router.push(path)">
          <button class="nav-link" aria-label="AI 配置">
            <el-icon><Setting /></el-icon><span>AI 配置</span><el-icon><CaretBottom /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-for="item in aiLinks" :key="item.path" :command="item.path"
                :class="{ 'is-active': route.path === item.path }">
                <el-icon><component :is="item.icon" /></el-icon>{{ item.title }}
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <button v-if="currentProjectId && route.name !== 'Chat'" class="nav-link chat-link" :aria-pressed="chatStore.panelOpen" aria-label="AI 对话" @click="chatStore.togglePanel()">
          <el-icon><ChatDotRound /></el-icon><span>AI 对话</span>
        </button>
        <div class="header-divider"></div>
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

        <el-dropdown v-if="currentProjectId" trigger="click" @command="selectEnvironment">
          <button class="header-project env-switch" aria-label="切换环境">
            <span class="project-name">{{ environmentName }}</span><el-icon><CaretBottom /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <div class="project-dropdown-header">当前环境 · {{ currentProjectName }}</div>
              <el-dropdown-item v-for="e in currentProjectStore.environments" :key="e.key" :disabled="!e.enabled" :command="e.key">
                {{ e.name }}（{{ e.key }}）{{ e.enabled ? '' : '已禁用' }}
                <el-icon v-if="currentProjectStore.environment === e.key"><Select /></el-icon>
              </el-dropdown-item>
              <el-dropdown-item v-if="currentProjectStore.environmentError" @click="currentProjectStore.loadEnvironments()">重新加载</el-dropdown-item>
              <el-dropdown-item divided @click="$router.push('/environment')">管理环境与变量</el-dropdown-item>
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
          :key="(currentProjectId || 'global') + (sidebarCollapsed ? '-icons' : '-full')"
          :default-active="activeMenu"
          :unique-opened="false"
          :default-openeds="defaultOpeneds"
          :collapse="sidebarCollapsed"
          :collapse-transition="false"
          @select="onMenuSelect"
          class="app-menu"
        >
          <template v-for="item in visibleMenus" :key="item.id">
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
          <span v-if="!sidebarCollapsed">AIQE</span>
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
              v-for="tab in visibleTabs"
              :key="tab.id"
              class="app-tab"
              :class="{ active: tab.id === tabsStore.activeId, home: !tab.closable }"
              @click="onTabClick(tab)"
              :title="tab.title"
            >
              <span class="title">{{ tab.title }}</span>
              <span v-if="tab.closable !== false" class="close" @click.stop="closeTab(tab.id)">×</span>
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
                      <span v-if="t.closable !== false" class="t-close" @click.stop="closeTab(t.id)">×</span>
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
          <div v-if="route.name !== 'Dashboard'" class="page-breadcrumb mono">
            <span v-for="(seg, idx) in breadcrumb" :key="idx" :class="idx === breadcrumb.length - 1 ? 'current' : ''">
              {{ seg }}
              <span v-if="idx < breadcrumb.length - 1" class="sep">/</span>
            </span>
          </div>
          <nav v-if="sectionLinks" class="execution-links" aria-label="切换执行视图">
            <router-link v-for="[path,label] in sectionLinks" :key="path" :to="path">{{ label }}</router-link>
          </nav>
          <router-view v-if="!switchingProject" v-slot="{ Component, route }">
            <keep-alive :key="currentProjectId || 'projects'" :include="tabsStore.cachedNames">
              <component :is="Component" :key="route.fullPath + ':' + (refreshVersion[route.fullPath] || 0)" class="tab-page-view" />
            </keep-alive>
          </router-view>
        </div>
      </section>

      <!-- 右侧停靠的 AI 对话面板（挤压式：主内容区自动变窄） -->
      <ChatPanel v-if="currentProjectId && route.name !== 'Chat'" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, nextTick, onMounted, onBeforeUnmount, provide } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Menu, FullScreen, Setting, CaretBottom, User, SwitchButton,
  Refresh, MoreFilled, Sunny, Moon, Folder, FolderOpened, Select, Plus, ChatDotRound, Reading, DArrowRight, DArrowLeft
} from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth.js'
import { useTabsStore } from '../stores/tabs.js'
import { useThemeStore } from '../stores/theme.js'
import { useCurrentProjectStore } from '../stores/currentProject.js'
import { useChatStore } from '../stores/chat.js'
import { collectAllMenus } from '../modules/index.js'
import ChatPanel from '../modules/chat/components/ChatPanel.vue'

const auth = useAuthStore()
const tabsStore = useTabsStore()
const theme = useThemeStore()
const currentProjectStore = useCurrentProjectStore()
const chatStore = useChatStore()
const routerInstance = useRouter()
const route = useRoute()
watch(() => route.path, () => {
  if (window.matchMedia('(max-width: 1080px)').matches && chatStore.panelOpen) chatStore.togglePanel()
})

const menus = collectAllMenus()
const sidebarKey = 'aiqe:sidebar-collapsed'
const sidebarCollapsed = ref(localStorage.getItem(sidebarKey) === '1')
const defaultOpeneds = menus.filter(m => m.children?.length).map(m => m.id)

const userName = computed(() => auth.currentUser?.name || auth.currentUser?.username || 'User')
const userInitial = computed(() => (auth.currentUser?.name || auth.currentUser?.username || 'U').slice(0, 1).toUpperCase())

const executionViews = [
  [['/studio/scenarios','跨端流程'],['/automation/web/flow','WEB 流程'],['/workspace/automation-flow-linear','文件流程']],
  [['/automation/web/schedule','项目计划'],['/workspace/automation-plan','文件计划']],
  [['/automation/web/runs','项目报告'],['/workspace/automation-report','文件报告']],
]
const sectionLinks = computed(()=>executionViews.find(group=>group.some(([path])=>path===route.path)))
const activeMenu = computed(() => {
  if (route.path.startsWith('/workspace/automation-plan/runs/')) return '/automation/web/schedule'
  if (route.path==='/automation/web/legacy') return '/automation/web'
  return sectionLinks.value?.[0][0] || route.path
})
provide('switchProject', onProjectSwitch)

const breadcrumb = computed(() => {
  const path = activeMenu.value
  if (path === '/dashboard') return ['首页', '仪表盘']
  // 跟踪父级链：parent -> current
  let parentTitle = null
  let currentTitle = null
  function find(items) {
    for (const m of items) {
      if (m.path === path) { currentTitle = m.title; return true }
      if (m.children) {
        if (find(m.children)) { parentTitle = m.title; return true }
      }
    }
    return false
  }
  find(menus)
  if (!currentTitle) currentTitle = route.meta?.title || path
  return parentTitle ? ['首页', parentTitle, currentTitle] : ['首页', currentTitle]
})

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value
  localStorage.setItem(sidebarKey, sidebarCollapsed.value ? '1' : '0')
}

// ===== 项目切换下拉 =====
const currentProjectId = computed(() => currentProjectStore.currentProjectId)
const currentProjectName = computed(() => currentProjectStore.currentName)
const projects = computed(() => currentProjectStore.projects)
const environmentName = computed(() => currentProjectStore.environments.find(e => e.key===currentProjectStore.environment)?.name ||
  (currentProjectStore.environmentError ? '环境加载失败' : '选择环境'))
function selectEnvironment(key) {
  if (typeof key !== 'string') return
  currentProjectStore.selectEnvironment(key)
  if (route.query.env && ['/environment','/database'].includes(route.path)) routerInstance.replace({path:route.path})
}
const visibleMenus = computed(() => currentProjectId.value ? menus.map(m=>
  m.id==='database' && !currentProjectStore.canWrite ? {...m,children:m.children.filter(x=>x.id!=='studio-favorite')}:m) :
  menus.filter(m => ['dashboard', 'projects', 'profile', 'system'].includes(m.id))
    .map(m=>m.id==='system'?{...m,children:m.children.filter(x=>x.id!=='studio-node')}:m)
    .map(m => m.id === 'projects' ? { ...m, children: m.children.filter(c => c.id === 'project-center') } : m))
const visibleTabs = computed(() => currentProjectId.value ? tabsStore.tabs :
  tabsStore.tabs.filter(t => ['dashboard','project-center','profile','system-user','system-settings'].includes(t.id)))

const switchingProject = ref(false)
async function onProjectSwitch(projectId) {
  if (switchingProject.value) return
  // command 默认值是空对象（如「管理项目」项未设 command），直接忽略，只处理真实的项目 id
  if (projectId == null || typeof projectId === 'object' || projectId === '') return
  if (projectId === currentProjectStore.currentProjectId) return routerInstance.push('/dashboard')
  const target = currentProjectStore.projects.find(x => x.id === projectId)
  if (!target) {
    ElMessage.warning('所选项目不存在或已失效')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定要切换到项目「${target.name}」吗？切换后会刷新项目数据，请先保存编辑中的内容。${chatStore.sending ? '正在生成的 AI 回复将被中断。' : ''}`,
      '切换项目',
      { confirmButtonText: '确定切换', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return  // 用户取消
  }
  // 切换期间卸载原页面，避免旧路由中的环境和资源编号在新项目中发起请求。
  const maintainEnvironment = ['/environment','/project-members'].includes(route.path)
  switchingProject.value = true
  try {
    currentProjectStore.setProject(target)
    // setProject 已清空页签，同路径也要触发路由同步并去掉原项目的查询参数。
    await routerInstance.replace({ path: maintainEnvironment ? route.path : '/dashboard', force: true })
  } finally {
    switchingProject.value = false
  }
  ElMessage.success({ message: `已切换到「${target.name}」`, duration: 1300 })
}

function toggleFullscreen() {
  if (!document.fullscreenElement) document.documentElement.requestFullscreen()
  else document.exitFullscreen()
}

function onToggleTheme() { theme.toggle() }

const aiLinks = [
  { title: '智能体中心', path: '/agent', icon: 'Avatar' },
  { title: '模型中心', path: '/model', icon: 'Cpu' },
  { title: '提示词中心', path: '/prompt-center', icon: 'Document' },
  { title: '技能中心 · Skill', path: '/skill', icon: 'Collection' },
  { title: 'MCP 中心', path: '/mcp', icon: 'Connection' },
  { title: '知识库', path: '/knowledge', icon: 'Reading' },
]
onMounted(() => {
  // 0) 标签条溢出检测（>> 更多标签按钮），并监听容器宽度变化（侧栏折叠/对话面板开合）
  updateStripState()
  if (tabsStripEl.value) {
    stripResizeObserver = new ResizeObserver(updateStripState)
    stripResizeObserver.observe(tabsStripEl.value)
  }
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
      confirmButtonText: '退出', cancelButtonText: '取消', type: 'warning', modalClass: 'logout-overlay'
    }).then(() => {
      currentProjectStore.reset()
      auth.logout()
      routerInstance.replace('/login')
    }).catch(() => {})
  }
}

function onMenuSelect(path) {
  if (path !== route.fullPath) routerInstance.push(path).catch(() => {})
}

function onTabClick(tab) {
  if (tab.id !== tabsStore.activeId) {
    tabsStore.active(tab.id)
    routerInstance.push({ path: tab.path, query: tab.query || {} }).catch(() => {})
  }
}

function closeTab(id) {
  const active = tabsStore.activeId === id
  tabsStore.close(id)
  if (active && tabsStore.activeTab) {
    const { path, query } = tabsStore.activeTab
    routerInstance.replace({ path, query })
  }
}

const refreshVersion = ref({})
function refreshActive() {
  const key = route.fullPath
  refreshVersion.value[key] = (refreshVersion.value[key] || 0) + 1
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
/* 登录表单已经挂载时，退出确认框的离场动画不能再拦截点击。 */
:global(.logout-overlay.fade-in-linear-leave-active) {
  pointer-events: none;
}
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
.header-left { display: flex; align-items: center; gap: 12px; flex-shrink: 0; }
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
.nav-link {
  display: inline-flex; gap: 6px; align-items: center; padding: 0 11px; height: 34px;
  color: var(--color-text-2); border-radius: var(--radius); white-space: nowrap;
}
.nav-link:hover, .chat-link { background: var(--bg-hover); color: var(--color-primary); }
.chat-link[aria-pressed="true"] { box-shadow: inset 0 0 0 1px var(--color-border-glow); }
.env-switch { font:inherit; font-size:13px; max-width:145px; }
@media (max-width: 920px) {
  .env-switch { max-width:95px; }
  .knowledge-link, .header-user .username, .header-divider { display: none; }
  .app-header { padding: 0 6px; }
}
@media (max-width: 710px) {
  .header-right .header-icon-btn, .header-logo span, .nav-link span, .header-user > i { display: none; }
  .header-right .header-project { max-width: 27vw; padding: 0 5px; }
  .header-right .header-user, .nav-link { padding: 0 5px; }
  .header-left { gap: 3px; }
}
/* 导航组与辅助工具区分隔线 */
.header-divider {
  width: 1px; height: 20px;
  background: var(--color-border);
  margin: 0 8px;
  flex-shrink: 0;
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
.execution-links{display:flex;gap:22px;padding:0 24px;background:var(--bg-surface-2);border-bottom:1px solid var(--color-border);flex:none}
.execution-links a{padding:10px 0;color:var(--color-text-2);text-decoration:none;border-bottom:2px solid transparent;font-size:14px}
.execution-links a.router-link-active{color:var(--el-color-primary);border-color:currentColor;font-weight:600}
.app-menu {
  flex: 1; overflow-y: auto; border-right: none !important;
  padding: 10px 0;
  min-height: 0;
  --el-menu-item-height: 36px;
  --el-menu-sub-item-height: 30px;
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
  min-width: 0;
  margin-block: 0;
  color: var(--color-text-2) !important;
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
  background: var(--bg-hover) !important;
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
