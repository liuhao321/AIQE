// api/http.js — 统一 HTTP 请求客户端
// - 自动注入 Bearer token
// - 统一响应：{ok, message, data}
// - 401 自动跳登录
// - 支持 raw 模式（返回 Blob，用于下载）
import { ElMessage } from 'element-plus'
import { API_BASE, TOKEN_KEY, USER_KEY } from '../config.js'

function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

/**
 * 通用 fetch 包装
 * @param {string} path - 例如 '/auth/login'
 * @param {object} options - { method, body, headers, query, raw, responseType }
 *   - responseType: 'json'（默认）| 'blob' | 'text'
 * @returns {Promise<{ok, message, data, status}>}
 */
export async function request(path, options = {}) {
  const { method = 'GET', body, headers = {}, query, responseType = 'json' } = options

  // query 拼到 URL
  let url = API_BASE + path
  if (query) {
    const qs = new URLSearchParams()
    Object.entries(query).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v)
    })
    const s = qs.toString()
    if (s) url += '?' + s
  }

  // 注入 token
  const token = getToken()
  const finalHeaders = { ...headers }
  if (token) finalHeaders['Authorization'] = `Bearer ${token}`
  if (body !== undefined && !(body instanceof FormData)) {
    finalHeaders['Content-Type'] = 'application/json'
  }

  const res = await fetch(url, {
    method,
    headers: finalHeaders,
    body: body === undefined ? undefined
      : body instanceof FormData ? body
      : JSON.stringify(body)
  })

  // 401：未登录或 token 失效
  if (res.status === 401) {
    setToken(null)
    // 同时清除持久化用户信息，并通知 auth store 清空内存态，
    // 否则路由守卫仍判定为已登录，跳转 /login 时会被弹回主页
    localStorage.removeItem(USER_KEY)
    window.dispatchEvent(new CustomEvent('auth:expired'))
    if (!location.hash.includes('/login')) {
      ElMessage.error('登录已失效，请重新登录')
      location.hash = '#/login'
    }
    return { ok: false, message: '未登录或登录已失效', data: null, status: 401 }
  }

  // text 模式：直接返回文本（用于 SSE 兜底的 log-file 等 text/plain 端点）
  if (responseType === 'text') {
    const text = await res.text()
    if (!res.ok) return { ok: false, message: '请求失败', data: null, status: res.status }
    return { ok: true, message: 'ok', data: text, status: res.status }
  }

  // blob 模式：直接返回 Blob（用于下载/图片预览），业务失败用 ok:false 包装
  if (responseType === 'blob') {
    const blob = await res.blob()
    if (!res.ok) {
      // 后端失败也会返回 JSON，转成 ok:false 让上层用 ElMessage 处理
      try {
        const text = await blob.text()
        const j = JSON.parse(text)
        return { ...j, status: res.status }
      } catch {
        return { ok: false, message: '下载失败', data: null, status: res.status }
      }
    }
    return {
      ok: true,
      message: 'ok',
      data: blob,
      status: res.status,
      headers: Object.fromEntries(res.headers.entries()),
    }
  }

  let payload
  try {
    payload = await res.json()
  } catch {
    return { ok: false, message: '响应解析失败', data: null, status: res.status }
  }

  return { ...payload, status: res.status }
}

export const http = {
  get:   (path, opts = {}) => request(path, { ...opts, method: 'GET' }),
  post:  (path, body, opts = {}) => request(path, { ...opts, method: 'POST', body }),
  put:   (path, body, opts = {}) => request(path, { ...opts, method: 'PUT', body }),
  del:   (path, opts = {}) => request(path, { ...opts, method: 'DELETE' }),
}

export { getToken, setToken }
