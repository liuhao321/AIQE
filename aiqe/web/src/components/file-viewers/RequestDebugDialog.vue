<template>
  <el-dialog
    :model-value="modelValue"
    @update:model-value="(v) => emit('update:modelValue', v)"
    width="1180"
    top="5vh"
    align-center
    destroy-on-close
    class="postman-dialog"
    :close-on-click-modal="false"
  >
    <template #header>
      <div class="dlg-header">
        <div class="dlg-title">
          <el-icon :size="18" class="dlg-title-icon"><Link /></el-icon>
          <span>在线调试</span>
        </div>
        <el-button
          size="default"
          :icon="Upload"
          :disabled="sending"
          title="把当前调试配置（方法 / URL / 参数 / 请求头 / 请求体）写回接口文档"
          @click="onSyncDoc"
        >同步到文档</el-button>
      </div>
    </template>
    <div class="postman" :class="{ 'is-light': isLight }">
      <!-- 顶栏：Method + URL + Send -->
      <div class="postman-bar">
        <div class="url-input-group">
          <el-select v-model="local.method" size="default" class="method-select" :disabled="sending" popper-class="method-popper">
            <template #label>
              <span class="method-badge" :class="`is-${local.method.toLowerCase()}`">{{ local.method }}</span>
            </template>
            <el-option v-for="m in METHODS" :key="m" :label="m" :value="m">
              <span class="method-badge" :class="`is-${m.toLowerCase()}`">{{ m }}</span>
            </el-option>
          </el-select>
          <el-input
            v-model="local.url"
            placeholder="输入完整 URL"
            size="default"
            class="url-input"
            :disabled="sending"
          />
        </div>
        <el-button
          type="primary"
          size="default"
          class="send-btn"
          :icon="Promotion"
          :loading="sending"
          @click="onSend"
        >{{ sending ? '发送中…' : '发送' }}</el-button>
      </div>

      <!-- 主体：左 params/headers/body  + 右 response -->
      <div class="postman-body">
        <!-- 左：请求配置 -->
        <div class="postman-left">
          <el-tabs v-model="leftTab" class="postman-tabs">
            <!-- Params -->
            <el-tab-pane label="Params" name="params">
              <div class="kv-table">
                <div class="kv-head">
                  <div class="col-key">参数</div>
                  <div class="col-val">值</div>
                  <div class="col-desc">说明</div>
                  <div class="col-act"></div>
                </div>
                <div v-for="(row, i) in local.params" :key="i" class="kv-row">
                  <el-input v-model="row.key" placeholder="key" size="small" />
                  <el-input v-model="row.value" placeholder="value" size="small" />
                  <el-input v-model="row.desc" placeholder="描述" size="small" />
                  <el-button link :icon="Delete" type="danger" @click="removeKv('params', i)" />
                </div>
                <button class="add-row-btn" type="button" :disabled="sending" @click="addKv('params')">
                  <el-icon><Plus /></el-icon><span>添加参数</span>
                </button>

                <!-- Query string preview -->
                <div v-if="queryPreview" class="qs-preview">
                  <span class="qs-label">URL 预览：</span>
                  <code class="qs-code">{{ queryPreview }}</code>
                </div>
              </div>
            </el-tab-pane>

            <!-- Headers -->
            <el-tab-pane label="Headers" name="headers">
              <div class="kv-table">
                <div class="kv-head">
                  <div class="col-key">Header</div>
                  <div class="col-val">值</div>
                  <div class="col-desc">说明</div>
                  <div class="col-act"></div>
                </div>
                <div v-for="(row, i) in local.headers" :key="i" class="kv-row">
                  <el-input v-model="row.key" placeholder="Header Name" size="small" />
                  <el-input v-model="row.value" placeholder="value" size="small" />
                  <el-input v-model="row.desc" placeholder="描述" size="small" />
                  <el-button link :icon="Delete" type="danger" @click="removeKv('headers', i)" />
                </div>
                <button class="add-row-btn" type="button" :disabled="sending" @click="addKv('headers')">
                  <el-icon><Plus /></el-icon><span>添加 Header</span>
                </button>
              </div>
            </el-tab-pane>

            <!-- Body -->
            <el-tab-pane v-if="hasBody" label="Body" name="body">
              <div class="body-tabs">
                <el-radio-group v-model="local.bodyType" size="small">
                  <el-radio-button value="json">JSON</el-radio-button>
                  <el-radio-button value="raw">Raw</el-radio-button>
                  <el-radio-button value="form">Form</el-radio-button>
                </el-radio-group>
                <el-button-group class="body-presets" v-if="local.bodyType === 'json'">
                  <el-button size="small" link @click="formatJsonBody">格式化</el-button>
                </el-button-group>
              </div>
              <el-input
                v-if="local.bodyType !== 'form'"
                v-model="local.body"
                type="textarea"
                :rows="12"
                spellcheck="false"
                class="mono body-textarea"
                placeholder='{ "key": "value" }'
              />
              <div v-else class="kv-table">
                <div class="kv-head">
                  <div class="col-key">字段</div>
                  <div class="col-val">值</div>
                  <div class="col-desc">类型</div>
                  <div class="col-act"></div>
                </div>
                <div v-for="(row, i) in local.formRows" :key="i" class="kv-row">
                  <el-input v-model="row.key" placeholder="key" size="small" />
                  <el-input v-model="row.value" placeholder="value" size="small" />
                  <el-select v-model="row.type" size="small" style="width:100%">
                    <el-option label="Text" value="text" />
                    <el-option label="File" value="file" />
                  </el-select>
                  <el-button link :icon="Delete" type="danger" @click="local.formRows.splice(i, 1)" />
                </div>
                <button class="add-row-btn" type="button" :disabled="sending" @click="addKv('formRows')">
                  <el-icon><Plus /></el-icon><span>添加字段</span>
                </button>
              </div>
            </el-tab-pane>

            <!-- Auth -->
            <el-tab-pane label="Auth" name="auth">
              <el-form label-position="top" size="small">
                <el-form-item label="认证方式">
                  <el-select v-model="local.authType" style="width:240px">
                    <el-option label="无" value="none" />
                    <el-option label="Bearer Token" value="bearer" />
                    <el-option label="Basic Auth" value="basic" />
                  </el-select>
                </el-form-item>
                <el-form-item v-if="local.authType === 'bearer'" label="Token">
                  <el-input v-model="local.authToken" placeholder="自动注入：当前登录用户的 token" show-password />
                </el-form-item>
                <template v-if="local.authType === 'basic'">
                  <el-form-item label="Username">
                    <el-input v-model="local.authUsername" />
                  </el-form-item>
                  <el-form-item label="Password">
                    <el-input v-model="local.authPassword" show-password />
                  </el-form-item>
                </template>
              </el-form>
            </el-tab-pane>
          </el-tabs>
        </div>

        <!-- 右：响应 -->
        <div class="postman-right">
          <el-tabs v-model="rightTab" class="resp-tabs">
            <el-tab-pane label="Body" name="body">
              <div v-if="response" class="resp-body">
                <div class="resp-toolbar">
                  <div class="resp-meta">
                    <span class="status-badge" :class="statusBadgeClass">{{ response.status }} {{ response.statusText }}</span>
                    <span class="meta-text mono">{{ response.time }} ms</span>
                    <span class="meta-text mono">{{ formatSize(response.size) }}</span>
                    <span class="meta-text mono fmt-tag">{{ respFormat.toUpperCase() }}</span>
                  </div>
                  <div class="resp-actions">
                    <button class="icon-btn" type="button" @click="toggleRespView">{{ respView === 'pretty' ? '原始' : '格式化' }}</button>
                    <button class="icon-btn" type="button" @click="copyResponse">复制</button>
                    <button class="icon-btn" type="button" @click="onSend">重发</button>
                  </div>
                </div>
                <pre v-if="respView === 'pretty'" class="resp-pre mono"><code class="hljs" v-html="respHighlighted"></code></pre>
                <el-input
                  v-else
                  :model-value="response.body"
                  type="textarea"
                  :rows="14"
                  readonly
                  spellcheck="false"
                  class="mono resp-textarea"
                  resize="none"
                />
              </div>
              <el-empty v-else description="点击「发送」测试" :image-size="80" />
            </el-tab-pane>
            <el-tab-pane label="Headers" name="headers">
              <pre v-if="response" class="resp-headers mono">{{ response.respHeaders }}</pre>
              <el-empty v-else description="尚无响应" :image-size="80" />
            </el-tab-pane>
          </el-tabs>
        </div>
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { reactive, computed, watch, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Promotion, Delete, Plus, Upload, Link,
} from '@element-plus/icons-vue'
import hljs from 'highlight.js/lib/core'
import jsonLang from 'highlight.js/lib/languages/json'
import xmlLang from 'highlight.js/lib/languages/xml'
import { useThemeStore } from '../../stores/theme.js'
import { useAuthStore } from '../../stores/auth.js'
import { proxyApi } from '../../api/proxy.js'

hljs.registerLanguage('json', jsonLang)
hljs.registerLanguage('xml', xmlLang) // xml 语言同时覆盖 html

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  /** 接口文档解析结果（可选，用于自动填充） */
  doc: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['update:modelValue', 'sync-doc'])

const theme = useThemeStore()
const isLight = computed(() => theme.mode === 'light')

const auth = useAuthStore()
const METHODS = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'HEAD', 'OPTIONS']
const DEFAULT_BASE_URL = 'http://127.0.0.1:8001'

const leftTab = ref('params')
const rightTab = ref('body')
const sending = ref(false)
const response = ref(null)
const respView = ref('pretty') // 格式化 / 原始

const local = reactive({
  method: 'POST',
  url: '',
  params: [],
  headers: [],
  bodyType: 'json',
  body: '',
  formRows: [],
  authType: 'none',
  authToken: '',
  authUsername: '',
  authPassword: '',
})

const hasBody = computed(() => ['POST', 'PUT', 'PATCH'].includes(local.method))

const queryPreview = computed(() => {
  const pairs = local.params.filter(r => r.key).map((k) => {
    const v = k.value == null ? '' : String(k.value)
    return `${encodeURIComponent(k.key)}=${encodeURIComponent(v)}`
  })
  return pairs.length ? `?${pairs.join('&')}` : ''
})

/* ============================================================
 * 响应格式检测 + 高亮（json / html / xml / text）
 * ============================================================ */
const respFormat = computed(() => {
  const resp = response.value
  if (!resp) return 'text'
  const ct = String(resp.contentType || '').toLowerCase()
  const body = String(resp.body || '')
  const trimmed = body.trim()
  if (ct.includes('json') || /^[{[]/.test(trimmed)) {
    try { JSON.parse(body); return 'json' } catch { /* 落到后面继续判断 */ }
  }
  if (ct.includes('html') || /<!doctype\s+html|<html[\s>]/i.test(trimmed)) return 'html'
  if (ct.includes('xml') || /^<\?xml/i.test(trimmed)) return 'xml'
  return 'text'
})

const respPrettyText = computed(() => {
  const resp = response.value
  if (!resp) return ''
  if (respFormat.value === 'json') {
    try { return JSON.stringify(JSON.parse(resp.body), null, 2) } catch { return resp.body }
  }
  return resp.body || ''
})

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

const respHighlighted = computed(() => {
  const text = respPrettyText.value
  if (!text) return ''
  const langMap = { json: 'json', html: 'xml', xml: 'xml' }
  const lang = langMap[respFormat.value]
  if (!lang) return escapeHtml(text)
  try { return hljs.highlight(text, { language: lang }).value } catch { return escapeHtml(text) }
})

/* ============================================================
 * KV 表操作
 * ============================================================ */
function addKv(target, preset = {}) {
  if (target === 'formRows') local.formRows.push({ key: '', value: '', type: 'text' })
  else local[target].push({ key: '', value: '', desc: '', ...preset })
}
function removeKv(target, idx) {
  local[target].splice(idx, 1)
}

/* ============================================================
 * 自动填充：从 doc 抓基本信息
 * ============================================================ */
/** 把 urlencoded 示例文本解析成 form 行 */
function parseUrlencodedToRows(text) {
  const rows = []
  for (const seg of String(text || '').split('&')) {
    if (!seg) continue
    const eq = seg.indexOf('=')
    const k = eq >= 0 ? seg.slice(0, eq) : seg
    const v = eq >= 0 ? seg.slice(eq + 1) : ''
    let key, val
    try { key = decodeURIComponent(k.replace(/\+/g, ' ')) } catch { key = k }
    try { val = decodeURIComponent(v.replace(/\+/g, ' ')) } catch { val = v }
    rows.push({ key, value: val, type: 'text' })
  }
  return rows
}

function autoFillFromDoc() {
  const d = props.doc || {}
  if (d.basic) {
    local.method = (d.basic.请求方法 || 'POST').toUpperCase()
    // 优先用文档里的完整 URL 示例，其次用请求路径拼默认 host
    const fullUrl = (d.basic['完整URL示例'] || '').trim()
    if (fullUrl && /^https?:\/\//i.test(fullUrl)) {
      local.url = fullUrl
    } else {
      local.url = joinUrl(DEFAULT_BASE_URL, d.basic.请求路径 || '/')
    }
  }
  // 根据 Content-Type 决定 Body 类型（表单接口必须发表单体）
  const ctRow = (d.headers?.rows || []).find(r => /^content-type$/i.test((r[0] || '').trim()))
  const ct = (ctRow?.[1] || '').toLowerCase()
  const isForm = ct.includes('x-www-form-urlencoded') || ct.includes('multipart/form-data')
  const docHeaders = (d.headers?.rows || [])
    .filter(r => !/^无$|^-$/i.test((r[0] || '').trim()))
    .map(r => ({ key: r[0] || '', value: r[1] || '', desc: r[2] || '' }))
  if (docHeaders.length) {
    local.headers = docHeaders
  } else if (!local.headers.length) {
    local.headers = [{ key: 'Content-Type', value: isForm ? 'application/x-www-form-urlencoded' : 'application/json', desc: '' }]
  }
  if (d.urlParams?.rows?.length) {
    local.params = d.urlParams.rows
      .filter(r => !/^无$|^-$/i.test((r[0] || '').trim()))
      .map(r => ({ key: r[0] || '', value: r[1] || '', desc: r[2] || '' }))
  }
  const example = d.reqExample?.text || ''
  if (isForm) {
    // 表单接口：解析 urlencoded 示例为可编辑的 KV 行
    local.bodyType = 'form'
    local.formRows = parseUrlencodedToRows(example)
    local.body = example
  } else {
    local.bodyType = 'json'
    local.body = example
  }
}

function joinUrl(base, p) {
  const b = (base || '').replace(/\/+$/, '')
  const pp = p || '/'
  return b + (pp.startsWith('/') ? pp : '/' + pp)
}

/* ============================================================
 * 发送
 * ============================================================ */
async function onSend() {
  let url = (local.url || '').trim()
  if (!url) { ElMessage.warning('请填写 URL'); return }
  // 相对路径 → 拼接默认 host（Params 页签的查询参数由代理统一拼接）
  if (!/^https?:\/\//i.test(url)) {
    url = joinUrl(DEFAULT_BASE_URL, url.startsWith('/') ? url : '/' + url)
  }

  const headersObj = {}
  for (const r of local.headers) if (r.key) headersObj[r.key] = r.value

  // Auth
  if (local.authType === 'bearer') {
    const token = local.authToken || auth.token
    if (token && !headersObj['Authorization']) headersObj['Authorization'] = `Bearer ${token}`
  } else if (local.authType === 'basic') {
    if (local.authUsername) {
      headersObj['Authorization'] = 'Basic ' + btoa(`${local.authUsername}:${local.authPassword || ''}`)
    }
  }

  // Body
  let body = null
  if (hasBody.value) {
    if (local.bodyType === 'json' || local.bodyType === 'raw') {
      body = local.body
    } else if (local.bodyType === 'form') {
      // 表单：拼 urlencoded 原文（File 类型走代理暂不支持，按文本值发送）
      const pairs = local.formRows
        .filter(r => r.key)
        .map(r => `${encodeURIComponent(r.key)}=${encodeURIComponent(r.value ?? '')}`)
      body = pairs.join('&')
    }
  }

  // 查询参数：params dict 交给代理拼接
  const paramsObj = {}
  for (const r of local.params) if (r.key) paramsObj[r.key] = r.value ?? ''

  sending.value = true
  const t0 = Date.now()
  try {
    // 走后端代理转发（服务端直连目标站点，无浏览器 CORS 限制）
    const r = await proxyApi.request({
      method: local.method,
      url,
      headers: headersObj,
      params: paramsObj,
      body: (body !== null && body !== '') ? body : null,
      bodyType: local.bodyType,
      timeout: 30,
    })
    const elapsed = Date.now() - t0
    const data = r?.data || {}
    const okFlag = data.status >= 200 && data.status < 300
    let respHeaders = ''
    let contentType = ''
    const hdrs = data.headers || {}
    for (const k of Object.keys(hdrs)) {
      respHeaders += `${k}: ${hdrs[k]}\n`
      if (k.toLowerCase() === 'content-type') contentType = String(hdrs[k])
    }
    response.value = {
      status: data.status ?? 0, statusText: data.statusText || '', ok: okFlag,
      time: data.time ?? elapsed, size: data.size ?? new Blob([data.body || '']).size,
      body: data.body ?? '', respHeaders, contentType,
      redirected: !!data.redirected,
      finalUrl: data.url || url,
    }
    if (!okFlag && !data.status) {
      ElMessage.error(r?.message || '转发失败')
    }
  } catch (e) {
    response.value = {
      status: 0, statusText: 'Proxy Error', ok: false,
      time: Date.now() - t0, size: 0,
      body: `请求失败：${e?.message || e}\n\n提示：请确认后端服务已启动，且目标地址可达。`,
      respHeaders: '',
    }
  } finally {
    sending.value = false
  }
}

function formatJsonBody() {
  try { local.body = JSON.stringify(JSON.parse(local.body || '{}'), null, 2) }
  catch { ElMessage.warning('Body 不是合法 JSON') }
}

/* ============================================================
 * 同步到接口文档：把调试面板当前配置写回父组件的 parsed
 * ============================================================ */
function onSyncDoc() {
  const basic = { ...(props.doc?.basic || {}) }
  basic.请求方法 = local.method
  const rawUrl = (local.url || '').trim()
  try {
    const u = new URL(rawUrl)
    basic.请求路径 = u.pathname
    basic['完整URL示例'] = u.origin + u.pathname + u.search
  } catch {
    basic['完整URL示例'] = rawUrl
  }
  const urlParamsRows = local.params
    .filter(r => (r.key || '').trim())
    .map(r => [r.key.trim(), r.value ?? '', r.desc || ''])
  const headerRows = local.headers
    .filter(r => (r.key || '').trim())
    .map(r => [r.key.trim(), r.value ?? '', r.desc || ''])
  // 请求体：form 序列化回 urlencoded 原文，json/raw 原样
  const reqExampleText = local.bodyType === 'form'
    ? local.formRows
        .filter(r => (r.key || '').trim())
        .map(r => `${encodeURIComponent(r.key.trim())}=${encodeURIComponent(r.value ?? '')}`)
        .join('&')
    : (local.body || '').trim()

  emit('sync-doc', { basic, urlParamsRows, headerRows, reqExampleText, bodyType: local.bodyType })
  ElMessage.success('已同步到接口文档（保存请点「保存到磁盘」）')
}
function copyResponse() {
  if (!response.value?.body) return
  navigator.clipboard?.writeText(response.value.body).then(
    () => ElMessage.success('已复制响应'),
    () => ElMessage.warning('复制失败')
  )
}

function toggleRespView() {
  respView.value = respView.value === 'pretty' ? 'raw' : 'pretty'
}

const statusBadgeClass = computed(() => {
  const s = response.value?.status || 0
  if (s >= 200 && s < 300) return 'is-ok'
  if (s >= 400 || s === 0) return 'is-err'
  return 'is-warn'
})
function formatSize(b) {
  if (!b) return '0 B'
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(2)} MB`
}

/* ============================================================
 * 弹窗打开时自动填充
 * ============================================================ */
watch(() => props.modelValue, (v) => {
  if (v) autoFillFromDoc()
})
</script>

<style>
/* method 下拉 popper 挂在 body 上，需要全局样式（teleport 出组件 DOM 之外） */
.method-popper .method-badge {
  display: inline-block;
  font-weight: 700; font-size: 12px; line-height: 20px;
  padding: 0 9px; border-radius: 4px;
  background: color-mix(in srgb, currentColor 14%, transparent);
}
.method-popper .method-badge.is-get { color: #10b981 !important; -webkit-text-fill-color: #10b981 !important; }
.method-popper .method-badge.is-post { color: #f97316 !important; -webkit-text-fill-color: #f97316 !important; }
.method-popper .method-badge.is-put { color: #3b82f6 !important; -webkit-text-fill-color: #3b82f6 !important; }
.method-popper .method-badge.is-delete { color: #ef4444 !important; -webkit-text-fill-color: #ef4444 !important; }
.method-popper .method-badge.is-patch { color: #a855f7 !important; -webkit-text-fill-color: #a855f7 !important; }
.method-popper .method-badge.is-head,
.method-popper .method-badge.is-options { color: #94a3b8 !important; -webkit-text-fill-color: #94a3b8 !important; }
</style>

<style scoped>
/* ============ 弹窗头部 ============ */
.dlg-header { display: flex; align-items: center; justify-content: space-between; padding-right: 40px; }
.dlg-title { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 600; color: var(--color-text); }
.dlg-title-icon { color: var(--color-primary); }

/* ============ 布局 ============ */
.postman { display: flex; flex-direction: column; height: 70vh; min-height: 540px; gap: 12px; }
.postman-body {
  flex: 1; min-height: 0;
  display: flex; gap: 12px;
  overflow: hidden;
}

/* ============ URL 输入组（一体式边框） ============ */
.postman-bar { display: flex; gap: 12px; }
.url-input-group {
  flex: 1; display: flex; align-items: stretch;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  overflow: hidden;
  background: var(--bg-surface);
  transition: border-color 0.2s, box-shadow 0.2s;
}
.url-input-group:focus-within {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--color-primary) 15%, transparent);
}
/* 去掉 select / input 自带边框，融入外层容器 */
.url-input-group :deep(.el-select__wrapper),
.url-input-group :deep(.el-input__wrapper) {
  box-shadow: none !important;
  border-radius: 0;
  background: transparent;
  height: 40px;
}
.url-input-group :deep(.el-select__wrapper) {
  min-height: 40px;
  padding: 0 10px;
  background: rgba(148, 163, 184, 0.08);
  border-right: 1px solid var(--color-border);
}
.postman.is-light .url-input-group :deep(.el-select__wrapper) { background: #fafafa; }
.method-select { width: 128px; flex-shrink: 0; }
.url-input { flex: 1; }
.url-input :deep(.el-input__inner) { font-family: var(--font-mono); font-size: 13px; }
.send-btn { height: 40px; padding: 0 24px; border-radius: 8px; font-weight: 500; }

/* method 徽章彩色文字（wrapper 保持普通输入框样式，不做整块变色） */
.method-select :deep(.method-badge),
.method-badge {
  display: inline-block;
  font-weight: 700; font-size: 12px; line-height: 20px;
  padding: 0 9px; border-radius: 4px;
  background: color-mix(in srgb, currentColor 14%, transparent);
}
.method-badge.is-get { color: #10b981 !important; -webkit-text-fill-color: #10b981 !important; }
.method-badge.is-post { color: #f97316 !important; -webkit-text-fill-color: #f97316 !important; }
.method-badge.is-put { color: #3b82f6 !important; -webkit-text-fill-color: #3b82f6 !important; }
.method-badge.is-delete { color: #ef4444 !important; -webkit-text-fill-color: #ef4444 !important; }
.method-badge.is-patch { color: #a855f7 !important; -webkit-text-fill-color: #a855f7 !important; }
.method-badge.is-head,
.method-badge.is-options { color: #94a3b8 !important; -webkit-text-fill-color: #94a3b8 !important; }

/* ============ 左右面板 ============ */
.postman-left, .postman-right {
  flex: 1; min-width: 0;
  display: flex; flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: var(--bg-surface);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}
.postman-tabs { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.postman-tabs :deep(.el-tabs__content) { flex: 1; min-height: 0; overflow: auto; padding: 10px 14px; }
/* 第一个 tab 头离左边缘太近 — 给 tabs 头容器整体加左内边距：
   nav 内部坐标系不变，tab 文字与 active-bar 的相对位置永远同步（改 item 的
   margin/padding 都会干扰 Element Plus 对 bar 的 offsetLeft 计算） */
.postman-tabs :deep(.el-tabs__header),
.resp-tabs :deep(.el-tabs__header) { padding-left: 14px; margin-bottom: 0; }
.postman-tabs :deep(.el-tabs__item),
.resp-tabs :deep(.el-tabs__item) { height: 42px; font-size: 13px; }
.postman-tabs :deep(.el-tab-pane) { height: 100%; }

/* KV 表 */
.kv-table { display: flex; flex-direction: column; gap: 6px; }
.kv-head, .kv-row {
  display: grid;
  grid-template-columns: 1.2fr 1.5fr 1fr 36px;
  gap: 6px; align-items: center;
}
.kv-head { font-size: 12px; color: var(--color-text-3); padding: 0 2px 2px; }
.col-act { display: flex; justify-content: center; }

/* 虚线添加按钮 */
.add-row-btn {
  margin-top: 4px; width: 100%; padding: 9px;
  background: transparent;
  border: 1px dashed var(--color-border);
  border-radius: 6px;
  color: var(--color-primary);
  font-size: 13px; font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  display: flex; align-items: center; justify-content: center; gap: 6px;
}
.add-row-btn:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: color-mix(in srgb, var(--color-primary) 6%, transparent);
}
.add-row-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.qs-preview {
  margin-top: 12px;
  padding: 8px 10px;
  background: rgba(0, 212, 255, 0.05);
  border: 1px solid rgba(0, 212, 255, 0.2);
  border-radius: var(--radius-sm);
  font-size: 12px;
}
.qs-label { color: var(--color-text-3); margin-right: 4px; }
.qs-code { font-family: var(--font-mono); color: var(--color-primary); word-break: break-all; }

.body-tabs { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.body-presets { display: flex; gap: 4px; }
.body-textarea :deep(textarea) { font-family: var(--font-mono); font-size: 12px; line-height: 1.5; }

/* ============ 右：响应 ============ */
.resp-tabs { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.resp-tabs :deep(.el-tabs__content) { flex: 1; min-height: 0; overflow: auto; padding: 10px 14px; }

.resp-body { display: flex; flex-direction: column; height: 100%; gap: 8px; }
.resp-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 7px 10px;
  border-bottom: 1px solid var(--color-border);
  background: rgba(148, 163, 184, 0.06);
  border-radius: var(--radius-sm);
  flex-shrink: 0;
}
.postman.is-light .resp-toolbar { background: #fafafa; }
.resp-meta { display: flex; align-items: center; gap: 12px; font-size: 12px; min-width: 0; flex-wrap: wrap; }
.status-badge {
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
  font-size: 12px;
  font-family: var(--font-mono);
  white-space: nowrap;
}
.status-badge.is-ok { color: #52c41a; background: rgba(82, 196, 26, 0.1); border: 1px solid rgba(82, 196, 26, 0.3); }
.status-badge.is-err { color: #ef4444; background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); }
.status-badge.is-warn { color: #f59e0b; background: rgba(245, 158, 11, 0.1); border: 1px solid rgba(245, 158, 11, 0.3); }
.meta-text { color: var(--color-text-3); font-size: 12px; white-space: nowrap; }
.fmt-tag { opacity: 0.8; }

.icon-btn {
  background: transparent;
  border: 1px solid transparent;
  padding: 4px 10px;
  border-radius: 4px;
  color: var(--color-text-3);
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
}
.icon-btn:hover { background: var(--color-border); color: var(--color-text); }
.resp-actions { display: flex; gap: 4px; justify-content: flex-end; flex-shrink: 0; }

/* 格式化响应：等宽 + 主题高亮配色（token 由全局 hljs-overrides.css 提供） */
.resp-pre {
  flex: 1; min-height: 0;
  margin: 0;
  padding: 12px;
  overflow: auto;
  background: rgba(2, 6, 23, 0.6);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: 12px; line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}
/* code.hljs 会吃到全局 atom-one-dark 主题的深色背景，浅色主题下变深底深字不可见 —
   强制透明，继承 pre 的主题背景（深色 rgba(2,6,23,.6) / 浅色 #f8fafc） */
.resp-pre :deep(code.hljs) {
  background: transparent !important;
  padding: 0;
  border-radius: 0;
}
.postman.is-light .resp-pre { background: #f8fafc; }
.resp-textarea { flex: 1; min-height: 0; }
.resp-textarea :deep(textarea) { font-family: var(--font-mono); font-size: 12px; height: 100%; }
.resp-headers {
  margin: 0; padding: 12px;
  background: rgba(2, 6, 23, 0.6);
  color: var(--color-text);
  font-size: 12px; line-height: 1.5;
  border-radius: var(--radius-sm);
  white-space: pre-wrap;
}
.postman.is-light .resp-headers { background: #f1f5f9; color: #000; }
.mono { font-family: var(--font-mono); }

/* ============ 自定义滚动条 ============ */
.postman-tabs :deep(.el-tabs__content)::-webkit-scrollbar,
.resp-tabs :deep(.el-tabs__content)::-webkit-scrollbar,
.resp-pre::-webkit-scrollbar,
.resp-headers::-webkit-scrollbar { width: 8px; height: 8px; }
.postman-tabs :deep(.el-tabs__content)::-webkit-scrollbar-thumb,
.resp-tabs :deep(.el-tabs__content)::-webkit-scrollbar-thumb,
.resp-pre::-webkit-scrollbar-thumb,
.resp-headers::-webkit-scrollbar-thumb { background: rgba(148, 163, 184, 0.35); border-radius: 4px; }
.postman-tabs :deep(.el-tabs__content)::-webkit-scrollbar-thumb:hover,
.resp-tabs :deep(.el-tabs__content)::-webkit-scrollbar-thumb:hover,
.resp-pre::-webkit-scrollbar-thumb:hover,
.resp-headers::-webkit-scrollbar-thumb:hover { background: rgba(148, 163, 184, 0.55); }
</style>