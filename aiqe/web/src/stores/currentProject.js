import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useAuthStore } from './auth.js'
import { useTabsStore } from './tabs.js'
import { projectApi } from '../api/project.js'
import { envApi } from '../api/environment.js'

// 重新登录回到默认项目，同一账号在当前标签页刷新保留手动选择。
export const useCurrentProjectStore = defineStore('currentProject', () => {
  const auth = useAuthStore()
  const tabs = useTabsStore()
  const storageKey = () => 'aiqe:project:' + auth.currentUser?.id
  const currentProject = ref(null)
  const projects = ref([])
  const loading = ref(false)
  const loadError = ref('')
  const currentProjectId = computed(() => currentProject.value?.id || null)
  const isSet = computed(() => Boolean(currentProject.value))
  const currentName = computed(() => currentProject.value?.name || '')
  const environments = ref([])
  const environment = ref('')
  const environmentError = ref('')
  const canManage = computed(() => ['负责人','管理员'].includes(currentProject.value?.role))
  const canWrite = computed(() => isSet.value && currentProject.value.role !== '只读')
  let envRequest = 0
  let generation = 0

  function selectEnvironment(key) {
    if (!environments.value.some(e => e.enabled && e.key === key)) return
    environment.value = key
    sessionStorage.setItem(storageKey() + ':' + currentProjectId.value, key)
  }

  function syncEnvironments(id, list) {
    if (id !== currentProjectId.value) return
    envRequest++
    environmentError.value = ''
    environments.value = list
    const enabled = list.filter(e => e.enabled)
    const saved = sessionStorage.getItem(storageKey() + ':' + id)
    const active = enabled.find(e => e.key === saved) || enabled.find(e => e.isDefault) || enabled[0]
    environment.value = active?.key || ''
    if (!enabled.some(e => e.key === saved)) sessionStorage.removeItem(storageKey() + ':' + id)
  }

  async function loadEnvironments() {
    const id = currentProjectId.value, seq = ++envRequest
    if (!id) return
    try {
      const result = await envApi.list(id)
      if (seq !== envRequest) return
      if (!result.ok) throw new Error(result.message)
      syncEnvironments(id, result.data)
    } catch (e) {
      if (seq === envRequest) environmentError.value = e.message || '加载环境失败'
    }
  }
  let pending

  function setProject(project) {
    const changed = currentProjectId.value !== (project?.id || null)
    if (changed) tabs.closeAll()
    currentProject.value = project || null
    if (changed) {
      environments.value = []
      environment.value = environmentError.value = ''
      loadEnvironments()
    }
    if (project) sessionStorage.setItem(storageKey(), project.id)
    else sessionStorage.removeItem(storageKey())
  }

  function reset() {
    generation++
    pending = null
    loading.value = false
    loadError.value = ''
    projects.value = []
    setProject(null)
    tabs.closeAll()
  }

  function setProjects(list) {
    projects.value = list
    const id = currentProjectId.value || sessionStorage.getItem(storageKey())
    const selected = list.find(p => p.id === id) || list.find(p => p.isDefault) || list[0]
    setProject(selected)
    loadError.value = ''
  }

  function restore() {
    if (!auth.isLoggedIn || isSet.value) return
    if (pending) return pending
    const key = storageKey()
    const seq = ++generation
    const valid = () => seq === generation && key === storageKey() && auth.isLoggedIn
    loading.value = true
    loadError.value = ''
    pending = (async () => {
      try {
        const list = await projectApi.list()
        if (!valid()) return
        // 请求失败和列表为空分别处理，网络故障不能触发新建项目。
        const available = list.length ? list : [await projectApi.ensureDefault()]
        if (valid()) setProjects(available)
      } catch (e) {
        if (valid()) loadError.value = e.message || '获取项目失败'
      } finally {
        if (seq === generation) {
          loading.value = false
          pending = null
        }
      }
    })()
    return pending
  }

  return { currentProjectId, currentProject, projects, isSet, currentName,
    environments, environment, environmentError, selectEnvironment, syncEnvironments, loadEnvironments,
    canManage, canWrite, loading, loadError, setProject, setProjects, restore, reset }
})
