/* ============================================================
 * stores/theme.js — 主题切换（深色 / 浅色）
 * 通过 documentElement[data-theme] + localStorage 持久化
 * ============================================================ */

import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

const STORAGE_KEY = 'theme-mode'
const VALID = ['dark', 'light']

function applyToDom(mode) {
  if (typeof document !== 'undefined') {
    document.documentElement.setAttribute('data-theme', mode)
  }
}

function readInitial() {
  if (typeof localStorage === 'undefined') return 'light'
  const saved = localStorage.getItem(STORAGE_KEY)
  return VALID.includes(saved) ? saved : 'light'
}

export const useThemeStore = defineStore('theme', () => {
  const mode = ref(readInitial())
  applyToDom(mode.value)

  function setMode(next) {
    if (!VALID.includes(next)) return
    mode.value = next
  }

  function toggle() {
    setMode(mode.value === 'dark' ? 'light' : 'dark')
  }

  watch(mode, (m) => {
    applyToDom(m)
    try { localStorage.setItem(STORAGE_KEY, m) } catch (e) { /* ignore */ }
  })

  return { mode, setMode, toggle }
})
