/* ============================================================
 * composables/useTabs.js — Tab 操作 hook
 * 子页面可用 window.parent 访问此 hook
 * ============================================================ */

import { useTabsStore } from '../stores/tabs.js'

export function useTabs() {
  const tabs = useTabsStore()

  function openMenu({ id, title, path, name }) {
    tabs.open({ id, name, title, path, query: {} })
  }
  function openSelf({ id, title, path, name, query = {} }) {
    tabs.open({ id, name, title, path, query })
  }
  function closeSelf(currentId) {
    tabs.close(currentId)
  }
  return {
    tabs,
    openMenu,
    openSelf,
    closeSelf,
    closeOther: (id) => tabs.closeOther(id),
    closeAll: () => tabs.closeAll()
  }
}
