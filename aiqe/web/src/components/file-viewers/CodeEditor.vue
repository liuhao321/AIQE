<template>
  <div class="code-editor" :class="{ 'is-dirty': isDirty, 'is-fixed-dark': !isLight, 'is-light': isLight }">
    <div class="code-toolbar">
      <span class="toolbar-info">
        <el-icon><Document /></el-icon>
        <span>{{ languageLabel }}</span>
        <el-tag size="small" effect="plain" class="lang-tag">{{ extension || 'plain' }}</el-tag>
        <el-tag v-if="isDirty" type="warning" size="small" effect="plain" class="dirty-tag">未保存</el-tag>
        <el-tag v-else-if="savedAt" type="success" size="small" effect="plain" class="dirty-tag">已保存</el-tag>
        <el-tag v-if="isJson && formattedJson" size="small" effect="plain" class="lang-tag">已格式化显示</el-tag>
      </span>
      <div class="toolbar-actions">
        <el-button-group>
          <el-button size="small" :type="mode === 'highlight' ? 'primary' : ''" @click="mode = 'highlight'">
            高亮只读
          </el-button>
          <el-button size="small" :type="mode === 'edit' ? 'primary' : ''" @click="mode = 'edit'">
            编辑
          </el-button>
        </el-button-group>
        <el-button
          type="primary"
          size="small"
          :icon="Check"
          :disabled="!canSave"
          :loading="saving"
          @click="onSave"
        >
          保存当前文件
        </el-button>
      </div>
    </div>

    <div v-if="mode === 'highlight'" class="code-body">
      <pre class="code-pre" :class="{ wrap: shouldWrap }"><code ref="codeEl" class="hljs" :class="langClass">{{ highlightContent }}</code></pre>
    </div>
    <div v-else class="code-body edit-mode">
      <textarea
        ref="editorEl"
        v-model="displayContent"
        class="code-textarea"
        spellcheck="false"
        @input="onInput"
      ></textarea>
      <pre class="code-pre"><code ref="codeEl2" class="hljs" :class="langClass">{{ displayContent }}</code></pre>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, defineExpose } from 'vue'
import { Document, Check } from '@element-plus/icons-vue'
import { useThemeStore } from '../../stores/theme.js'
import hljs from 'highlight.js/lib/core'
import 'highlight.js/styles/atom-one-dark.css'

import javascript from 'highlight.js/lib/languages/javascript'
import typescript from 'highlight.js/lib/languages/typescript'
import python from 'highlight.js/lib/languages/python'
import json from 'highlight.js/lib/languages/json'
import xml from 'highlight.js/lib/languages/xml'
import yaml from 'highlight.js/lib/languages/yaml'
import bash from 'highlight.js/lib/languages/bash'
import sql from 'highlight.js/lib/languages/sql'
import css from 'highlight.js/lib/languages/css'
import plaintext from 'highlight.js/lib/languages/plaintext'

hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('js', javascript)
hljs.registerLanguage('typescript', typescript)
hljs.registerLanguage('ts', typescript)
hljs.registerLanguage('python', python)
hljs.registerLanguage('py', python)
hljs.registerLanguage('json', json)
hljs.registerLanguage('xml', xml)
hljs.registerLanguage('html', xml)
hljs.registerLanguage('yaml', yaml)
hljs.registerLanguage('yml', yaml)
hljs.registerLanguage('bash', bash)
hljs.registerLanguage('sh', bash)
hljs.registerLanguage('sql', sql)
hljs.registerLanguage('css', css)
hljs.registerLanguage('plaintext', plaintext)
hljs.registerLanguage('text', plaintext)

const props = defineProps({
  path: { type: String, required: true },
  content: { type: String, default: '' },
  extension: { type: String, default: '' },
  language: { type: String, default: '' },  // 显式指定语言
})
const emit = defineEmits(['save'])

const displayContent = ref(props.content || '')
const originalContent = ref(props.content || '')
const saving = ref(false)
const savedAt = ref(0)
const mode = ref('highlight')  // 'highlight' | 'edit'
const codeEl = ref(null)
const codeEl2 = ref(null)
const editorEl = ref(null)
const theme = useThemeStore()
const isLight = computed(() => theme.mode === 'light')

watch(() => props.content, (v) => {
  displayContent.value = v || ''
  originalContent.value = v || ''
  savedAt.value = 0
})

watch([displayContent, () => props.path, () => props.language], () => {
  // 在编辑模式下，右侧同步显示高亮
  highlightAll()
})

onMounted(() => {
  highlightAll()
})

function highlightAll() {
  // 只读区显示格式化后的内容；编辑区始终与文本框原文一致
  const targets = [[codeEl.value, highlightContent.value], [codeEl2.value, displayContent.value]]
  for (const [el, text] of targets) {
    if (!el) continue
    el.removeAttribute('data-highlighted')
    const lang = effectiveLang()
    try {
        if (lang && hljs.getLanguage(lang)) {
          hljs.highlightElement(el)
        } else {
          el.classList.add('hljs')
          // 用 plaintext 防止未知语言报错
          const result = hljs.highlight(text || '', { language: 'plaintext' })
          el.innerHTML = result.value
        }
    } catch (e) {
      // fallback
      el.textContent = text || ''
    }
  }
}

function effectiveLang() {
  if (props.language) return props.language
  // 按扩展名推断
  const map = {
    js: 'javascript', ts: 'typescript', py: 'python', json: 'json',
    yaml: 'yaml', yml: 'yaml', xml: 'xml', html: 'html', htm: 'html',
    sh: 'bash', sql: 'sql', css: 'css', txt: 'plaintext',
    log: 'plaintext', conf: 'plaintext', ini: 'plaintext', env: 'plaintext',
  }
  return map[(props.extension || '').toLowerCase()] || 'plaintext'
}

const langClass = computed(() => `language-${effectiveLang()}`)

// ---- JSON 只读区格式化 + 长行换行 ----
// 录制的 dom_NNN.json 是单行超长文本，不格式化/不换行基本没法看。
// 只影响「高亮只读」区；编辑与保存始终用原文 displayContent，不会改坏文件。
const isJson = computed(() => {
  const ext = (props.extension || '').toLowerCase()
  return ext === 'json' || props.language === 'json'
})

const formattedJson = computed(() => {
  if (!isJson.value) return ''
  try {
    return JSON.stringify(JSON.parse(displayContent.value || ''), null, 2)
  } catch {
    return ''   // 非法 JSON：保持原文，不拦用户编辑
  }
})

const highlightContent = computed(() => formattedJson.value || displayContent.value)

const shouldWrap = computed(() => {
  const text = highlightContent.value || ''
  if (isJson.value) return true
  return text.split('\n').some(line => line.length > 300)
})
const languageLabel = computed(() => {
  const labels = {
    javascript: 'JavaScript', typescript: 'TypeScript', python: 'Python',
    json: 'JSON', yaml: 'YAML', xml: 'XML', html: 'HTML',
    bash: 'Bash', sql: 'SQL', css: 'CSS', plaintext: '纯文本',
  }
  return labels[effectiveLang()] || effectiveLang()
})

const isDirty = computed(() => displayContent.value !== originalContent.value)
const canSave = computed(() => isDirty.value && !saving.value)

function onInput() {
  savedAt.value = 0
}

async function onSave() {
  if (!canSave.value) return
  saving.value = true
  try {
    await emit('save', { path: props.path, content: displayContent.value })
    originalContent.value = displayContent.value
    savedAt.value = Date.now()
  } finally {
    saving.value = false
  }
}

defineExpose({
  save: onSave,
  isDirty,
})
</script>

<style scoped>
.code-editor {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
}
.code-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border);
  background: rgba(2, 6, 23, 0.5);
  flex-shrink: 0;
  gap: 8px;
}
.toolbar-info {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; color: var(--color-text-3);
}
.lang-tag, .dirty-tag { margin-left: 4px; }
.toolbar-actions { display: flex; align-items: center; gap: 8px; }

.code-body {
  flex: 1; min-height: 0;
  overflow: auto;
  background: #0f172a;  /* 始终深色：保证 .py/.yaml/.json 等代码块的高对比度 */
}
.code-body.edit-mode {
  display: flex;
  background: #0f172a;
}
.code-textarea {
  flex: 1;
  border: none; outline: none; resize: none;
  font-family: var(--font-mono);
  font-size: 12.5px; line-height: 1.6;
  padding: 14px;
  background: #0f172a;
  color: #e2e8f0;  /* 浅色文字配合深底 */
  white-space: pre; overflow: auto;
  border-right: 1px solid var(--color-border);
}
.code-editor.is-fixed-dark .code-textarea,
.code-editor.is-fixed-dark .code-body { background: #0f172a; }
.code-pre {
  flex: 1;
  margin: 0;
  padding: 14px;
  background: #0f172a;
  overflow: auto;
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.6;
}
.code-editor.is-fixed-dark .code-pre { background: #0f172a; }
.code-pre code {
  background: transparent !important;
  padding: 0;
  color: var(--color-text);
}
/* 长行换行：JSON / 超长单行内容不换行会横向拉出几千像素 */
.code-pre.wrap code {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.code-pre :deep(.hljs) {
  background: transparent !important;
  color: var(--color-text);
}
/* YAML 列表符号（-）：显式给色，避免任何主题下与背景同色导致「看不见 -」 */
.code-pre :deep(.hljs-bullet) {
  color: #7ee787;
  -webkit-text-fill-color: #7ee787;
}
.code-editor.is-light .code-pre :deep(.hljs-bullet) {
  color: #116329;
  -webkit-text-fill-color: #116329;
}

/* ===== 浅色主题：代码区跟随浅色底 ===== */
.code-editor.is-light .code-toolbar {
  background: rgba(241, 245, 249, 0.92);
}
.code-editor.is-light .code-body,
.code-editor.is-light .code-body.edit-mode,
.code-editor.is-light .code-pre {
  background: #f8fafc;
}
.code-editor.is-light .code-textarea {
  background: #f8fafc;
  color: #1e293b;
  -webkit-text-fill-color: #1e293b;
  caret-color: #0f172a;
}
.code-editor.is-light .code-pre code {
  color: #1e293b;
  -webkit-text-fill-color: #1e293b;
}
.code-editor.is-light .code-pre :deep(.hljs) {
  color: #1e293b;
  -webkit-text-fill-color: #1e293b;
}

</style>