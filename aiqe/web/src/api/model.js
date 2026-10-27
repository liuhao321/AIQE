// api/model.js — 模型中心（后端 /api/models/*）
import { http } from './http.js'

/** 接口类型下拉选项（后端取不到时的兜底，保证下拉永远有值） */
export const FALLBACK_PROVIDERS = [
  { value: 'openai', label: 'OpenAI' },
  { value: 'anthropic', label: 'Anthropic' },
  { value: 'deepseek', label: 'DeepSeek' },
  { value: 'dashscope', label: 'DashScope（阿里灵积）' },
  { value: 'moonshot', label: 'Moonshot（Kimi）' },
  { value: 'volcengine', label: 'Volcengine（火山方舟）' },
  { value: 'gemini', label: 'Gemini（Google）' },
  { value: 'xai', label: 'xAI（Grok）' },
  { value: 'minimax', label: 'MiniMax' },
  { value: 'ollama', label: 'Ollama（本地）' }
]

export const modelApi = {
  /** 列表 */
  async list() {
    const r = await http.get('/models')
    if (r.ok) return r.data
    throw new Error(r.message || '获取模型列表失败')
  },

  /** 接口类型下拉选项 */
  async providers() {
    const r = await http.get('/models/providers')
    if (r.ok && Array.isArray(r.data) && r.data.length) return r.data
    return FALLBACK_PROVIDERS
  },

  /** 详情 */
  async find(id) {
    const r = await http.get(`/models/${id}`)
    if (r.ok) return r.data
    return null
  },

  /** 新增 */
  async add(data) {
    const r = await http.post('/models', data)
    if (r.ok) return { ok: true, model: r.data }
    return { ok: false, message: r.message }
  },

  /** 编辑（api_key 传空 = 保持原值） */
  async update(id, data) {
    const r = await http.put(`/models/${id}`, data)
    if (r.ok) return { ok: true, model: r.data }
    return { ok: false, message: r.message }
  },

  /** 删除 */
  async remove(id) {
    const r = await http.del(`/models/${id}`)
    if (r.ok) return { ok: true, message: r.message }
    return { ok: false, message: r.message }
  },

  /** 设为默认（同 provider 的其它记录自动取消默认） */
  async setDefault(id) {
    const r = await http.post(`/models/${id}/default`)
    if (r.ok) return { ok: true, model: r.data }
    return { ok: false, message: r.message }
  }
}
