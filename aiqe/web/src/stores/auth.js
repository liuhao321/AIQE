// stores/auth.js — 认证状态（调用后端）
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { authApi } from '../api/auth.js'
import { getToken } from '../api/http.js'
import { USER_KEY } from '../config.js'

export const useAuthStore = defineStore('auth', () => {
  const currentUser = ref(null)
  const loading = ref(false)

  const isLoggedIn = computed(() => !!currentUser.value)
  /** token 仅作为"有 token"的判定标志（实际 token 在 http.js 内从 localStorage 读取） */
  const token = computed(() => getToken())

  async function login(credentials) {
    loading.value = true
    try {
      const r = await authApi.login(credentials)
      if (r.ok) {
        currentUser.value = r.user
        // 持久化用户信息，刷新后路由守卫可继续判定为登录态
        try { localStorage.setItem(USER_KEY, JSON.stringify(r.user)) } catch {}
        return { ok: true, message: r.message }
      }
      return { ok: false, message: r.message }
    } catch (e) {
      return { ok: false, message: e.message || '网络错误' }
    } finally {
      loading.value = false
    }
  }

  async function register(data) {
    loading.value = true
    try {
      const r = await authApi.register(data)
      if (r.ok) return { ok: true, message: r.message }
      return { ok: false, message: r.message }
    } catch (e) {
      return { ok: false, message: e.message || '网络错误' }
    } finally {
      loading.value = false
    }
  }

  async function fetchMe() {
    const original = getToken()
    if (!original) return false
    const r = await authApi.me()
    if (original !== getToken()) return false
    if (r.ok) {
      currentUser.value = r.user
      try { localStorage.setItem(USER_KEY, JSON.stringify(r.user)) } catch {}
    } else if (r.status === 401) {
      // token 失效 → 清掉 user 持久化
      localStorage.removeItem(USER_KEY)
    }
    return r.ok
  }

  function logout() {
    authApi.logout()
    currentUser.value = null
    localStorage.removeItem(USER_KEY)
  }

  /**
   * 从 localStorage 恢复 currentUser（在 main.js / store 创建后立即调用）
   * - 仅在当前 currentUser 为空、且 localStorage 里有 user 时填充
   * - 真正的有效性由后续 fetchMe / 受保护接口 401 兜底
   */
  function restoreFromStorage() {
    if (currentUser.value) return
    const raw = localStorage.getItem(USER_KEY)
    if (!raw) return
    try {
      currentUser.value = JSON.parse(raw)
    } catch {
      localStorage.removeItem(USER_KEY)
    }
  }

  // 登录失效（http.js 收到 401 时派发）：清空内存态，路由守卫才能放行跳转登录页
  window.addEventListener('auth:expired', () => {
    currentUser.value = null
    localStorage.removeItem(USER_KEY)
  })

  return { currentUser, isLoggedIn, loading, token, login, register, fetchMe, logout, restoreFromStorage }
})
