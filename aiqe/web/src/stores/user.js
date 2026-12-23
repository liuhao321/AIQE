// stores/user.js — 用户管理（调用后端）
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { userApi } from '../api/user.js'

export const useUserStore = defineStore('user', () => {
  const roles = ref([
    { value: '超级管理员', label: '超级管理员' },
    { value: '测试工程师', label: '测试工程师' },
    { value: '开发工程师', label: '开发工程师' },
    { value: '普通用户',   label: '普通用户' },
    { value: '只读用户',   label: '只读用户' }
  ])

  async function ensureRoles() {
    if (roles.value.length > 0) return roles.value
    try {
      const r = await userApi.roles()
      if (r && r.length) roles.value = r
    } catch { /* 用默认值 */ }
    return roles.value
  }

  async function list(params)         { return await userApi.list(params) }
  async function find(id)             { return await userApi.find(id) }
  async function add(data)            { const r = await userApi.add(data); return r }
  async function update(id, data)     { const r = await userApi.update(id, data); return r }
  async function remove(id)           { const r = await userApi.remove(id); return r }
  async function resetPassword(id, p) { const r = await userApi.resetPassword(id, p); return r }
  async function toggleStatus(id)     { const r = await userApi.toggleStatus(id); return r }

  return { roles, ensureRoles, list, find, add, update, remove, resetPassword, toggleStatus }
})
