// stores/currentProject.js — 当前项目（全局共享响应式状态）
//
// 由 MainLayout 在挂载时 init + setProjects 初始化
// 业务组件（Workspace / FileManager）通过 watch / 事件 监听变化，不要直接读 localStorage
//
// 持久化策略：
//   - 项目 ID 保存在 localStorage[aiqe:current-project-id]
//   - 项目对象本身保存在内存；每次 setProjects 时按 id 重新关联
//   - 切换项目（setProject）时同步写入 localStorage
//   - 首次进入平台（无持久化 id）→ 自动选 isDefault 的项目
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

const STORAGE_KEY = 'aiqe:current-project-id'

export const useCurrentProjectStore = defineStore('currentProject', () => {
  const currentProjectId = ref(null)
  const currentProject = ref(null)
  const projects = ref([])

  /** 从 localStorage 恢复 currentProjectId（仅恢复 id，不恢复对象） */
  function init() {
    const raw = localStorage.getItem(STORAGE_KEY)
    currentProjectId.value = raw || null
    currentProject.value = null  // 等 setProjects 时再按 id 关联
  }

  /** 设置当前项目（同时持久化） */
  function setProject(p) {
    currentProject.value = p || null
    currentProjectId.value = p ? p.id : null
    if (p) localStorage.setItem(STORAGE_KEY, p.id)
    else localStorage.removeItem(STORAGE_KEY)
  }

  /**
   * 设置全局项目列表，同时决定 currentProject
   * 优先级：
   *   1) 已保存的 currentProjectId（用户上次手动选过的）
   *   2) 没有持久化 → 选 isDefault=1 的项目
   *   3) 都没有 → 选列表第一个
   */
  function setProjects(list) {
    projects.value = Array.isArray(list) ? list : []

    if (currentProjectId.value) {
      const found = projects.value.find(x => x.id === currentProjectId.value)
      if (found) {
        currentProject.value = found
        return
      }
      // 持久化的 id 不在当前列表里 → 清掉
      currentProjectId.value = null
      localStorage.removeItem(STORAGE_KEY)
    }

    // 默认：isDefault=1 的项目
    const def =
      projects.value.find(x => x.isDefault) || projects.value[0] || null
    if (def) {
      setProject(def)
    } else {
      currentProject.value = null
    }
  }

  const isSet = computed(() => !!currentProject.value)
  const currentName = computed(() => currentProject.value?.name || '')

  return {
    currentProjectId, currentProject, projects,
    isSet, currentName,
    init, setProject, setProjects,
  }
})
