/* ============================================================
 * utils/storage.js — localStorage 封装
 * ============================================================ */

const PREFIX = 'aiqe:'

function k(key) { return PREFIX + key }

export const storage = {
  get(key, defaultValue) {
    try {
      const raw = localStorage.getItem(k(key))
      if (raw == null) return defaultValue
      return JSON.parse(raw)
    } catch (e) {
      console.warn('[storage.get] parse failed:', key, e)
      return defaultValue
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(k(key), JSON.stringify(value))
      return true
    } catch (e) {
      console.error('[storage.set] failed:', key, e)
      return false
    }
  },
  remove(key) { localStorage.removeItem(k(key)) },
  has(key) { return localStorage.getItem(k(key)) != null },
  keys() {
    return Object.keys(localStorage)
      .filter(k => k.startsWith(PREFIX))
      .map(k => k.slice(PREFIX.length))
  }
}
