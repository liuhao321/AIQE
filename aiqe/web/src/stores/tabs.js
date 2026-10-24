/* ============================================================
 * stores/tabs.js — Tab 状态
 * 配合 Vue Router + keep-alive 使用
 * 每个 tab: { id, name, title, path, query, closable, cached }
 * ============================================================ */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

const HOME_ID = 'dashboard'
const HOME_NAME = 'Dashboard'

export const useTabsStore = defineStore('tabs', () => {
  const tabs = ref([
    { id: HOME_ID, name: HOME_NAME, title: '仪表盘', path: '/dashboard', query: {}, closable: false }
  ])
  const activeId = ref(HOME_ID)

  const activeTab = computed(() => tabs.value.find(t => t.id === activeId.value) || null)

  /** 已缓存的路由 name 列表（用于 keep-alive include） */
  const cachedNames = computed(() =>
    tabs.value.filter(t => t.closable !== false).map(t => t.name).filter(Boolean)
  )

  function findIndex(id) { return tabs.value.findIndex(t => t.id === id) }

  function open({ id, name, title, path, query = {} }) {
    if (!id || !path) { console.warn('[tabs.open] id/path required'); return }
    const idx = findIndex(id)
    if (idx >= 0) {
      tabs.value[idx].title = title || tabs.value[idx].title
      tabs.value[idx].path  = path  || tabs.value[idx].path
      tabs.value[idx].query = query
    } else {
      tabs.value.push({ id, name: name || id, title, path, query, closable: true })
    }
    activeId.value = id
  }

  function close(id) {
    const idx = findIndex(id)
    if (idx < 0) return
    if (tabs.value[idx].closable === false) return  // home 不可关
    tabs.value.splice(idx, 1)
    if (activeId.value === id) {
      const next = tabs.value[idx] || tabs.value[idx - 1] || tabs.value[0] || null
      activeId.value = next ? next.id : null
    }
  }

  function closeOther(keepId) {
    tabs.value = tabs.value.filter(t => t.id === keepId || t.closable === false)
    activeId.value = keepId
  }

  function closeAll() {
    tabs.value = tabs.value.filter(t => t.closable === false)
    activeId.value = tabs.value[0]?.id || null
  }

  function active(id) {
    if (findIndex(id) < 0) return
    activeId.value = id
  }

  function getActive() { return activeTab.value }

  return {
    tabs, activeId, activeTab, cachedNames,
    open, close, closeOther, closeAll, active, getActive,
    HOME_ID
  }
})
