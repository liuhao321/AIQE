<template>
  <div class="md-editor" :class="{ 'is-dirty': isDirty, 'is-light': isLight }">
    <div class="md-toolbar">
      <span class="toolbar-info">
        <el-icon><Document /></el-icon>
        Markdown · {{ displayContent.length }} 字符
        <el-tag v-if="isDirty" type="warning" size="small" effect="plain" class="dirty-tag">未保存</el-tag>
        <el-tag v-else-if="savedAt" type="success" size="small" effect="plain" class="dirty-tag">已保存</el-tag>
      </span>
      <div class="toolbar-actions">
        <el-button-group>
          <el-button size="small" :type="mode === 'split' ? 'primary' : ''" @click="mode = 'split'">
            分屏
          </el-button>
          <el-button size="small" :type="mode === 'source' ? 'primary' : ''" @click="mode = 'source'">
            源码
          </el-button>
          <el-button size="small" :type="mode === 'preview' ? 'primary' : ''" @click="mode = 'preview'">
            预览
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

    <div v-if="mode === 'split'" class="md-body split">
      <textarea
        ref="titleInput"
        v-model="displayContent"
        class="md-source"
        spellcheck="false"
        @input="onInput"
      ></textarea>
      <div class="md-preview" v-html="renderedHtml"></div>
    </div>
    <textarea
      v-else-if="mode === 'source'"
      ref="titleInput"
      v-model="displayContent"
      class="md-body source-only"
      spellcheck="false"
      @input="onInput"
    ></textarea>
    <div v-else class="md-body preview-only">
      <div class="md-preview" v-html="renderedHtml"></div>
    </div>
  </div>
</template>

<script>
import { marked } from 'marked'
import hljs from 'highlight.js/lib/core'

// marked v18 已移除 highlight 选项，改用自定义 renderer 让代码块真正走 highlight.js 高亮
marked.use({
  gfm: true,
  breaks: true,
  renderer: {
    code(token) {
      const code = String(token.text ?? '')
      const lang = (token.lang || '').trim().split(/\s+/)[0].toLowerCase()
      let html = ''
      if (lang && hljs.getLanguage(lang)) {
        try {
          html = hljs.highlight(code, { language: lang, ignoreIllegals: true }).value
        } catch { html = '' }
      }
      if (!html) {
        try {
          html = hljs.highlightAuto(code).value
        } catch {
          html = String(code).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
        }
      }
      const cls = lang && hljs.getLanguage(lang) ? `hljs language-${lang}` : 'hljs'
      return `<pre><code class="${cls}">${html}\n</code></pre>`
    },
  },
})
</script>

<script setup>
import { ref, computed, watch, defineExpose } from 'vue'
import { Document, Check } from '@element-plus/icons-vue'
import { useThemeStore } from '../../stores/theme.js'
import { marked } from 'marked'
import hljs from 'highlight.js/lib/core'
import 'highlight.js/styles/atom-one-dark.css'

// 注册常用语言（按需扩展即可）
import javascript from 'highlight.js/lib/languages/javascript'
import typescript from 'highlight.js/lib/languages/typescript'
import python from 'highlight.js/lib/languages/python'
import json from 'highlight.js/lib/languages/json'
import xml from 'highlight.js/lib/languages/xml'
import yaml from 'highlight.js/lib/languages/yaml'
import bash from 'highlight.js/lib/languages/bash'
import sql from 'highlight.js/lib/languages/sql'
import css from 'highlight.js/lib/languages/css'
import markdown from 'highlight.js/lib/languages/markdown'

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
hljs.registerLanguage('markdown', markdown)
hljs.registerLanguage('md', markdown)

const props = defineProps({
  path: { type: String, required: true },
  content: { type: String, default: '' },
})
const emit = defineEmits(['save'])

const displayContent = ref(props.content || '')
const originalContent = ref(props.content || '')
const saving = ref(false)
const savedAt = ref(0)
const mode = ref('split')  // 'split' | 'source' | 'preview'
const titleInput = ref(null)
const theme = useThemeStore()
const isLight = computed(() => theme.mode === 'light')

watch(() => props.content, (v) => {
  // 文件重新加载时（父组件刷新）覆盖
  displayContent.value = v || ''
  originalContent.value = v || ''
  savedAt.value = 0
})

const isDirty = computed(() => displayContent.value !== originalContent.value)
const canSave = computed(() => isDirty.value && !saving.value)

const renderedHtml = computed(() => {
  // 代码块高亮由模块级 marked.use 的自定义 renderer 处理（见文件顶部）
  try {
    return marked.parse(renderSource.value || '*(空)*')
  } catch (e) {
    return `<div class="erro">渲染失败：${escapeHtml(String(e))}</div>`
  }
})

/**
 * 预览用的源文本：把开头的 YAML frontmatter（--- ... ---）单独拎出来。
 *
 * 为什么要单独处理：marked 会把开头的 `---` 当成 Markdown 的水平线（<hr>），
 * frontmatter 里的 `convert: xxx` 被当成二级标题 —— 结果就是
 * 「最外层的两个 - 不见了」，正文上方还多一条横线。
 * 这里改成把它渲染成一个 yaml 代码块，符号原样可见。
 */
const renderSource = computed(() => {
  const text = displayContent.value || ''
  const m = text.match(/^(---\r?\n[\s\S]*?\r?\n---)\r?\n?/)
  if (!m) return text
  const front = m[1]
  const body = text.slice(m[0].length)
  const block = '```yaml\n' + front + '\n```\n\n'
  return block + body
})

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
}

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
  /** 父组件可直接调用此方法：保存当前文本；返回是否成功 */
  save: onSave,
  isDirty,
})
</script>

<style scoped>
.md-editor {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
}
.md-toolbar {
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
.dirty-tag { margin-left: 4px; }
.toolbar-actions { display: flex; align-items: center; gap: 8px; }

.md-body {
  flex: 1; min-height: 0;
  display: flex;
}
.md-body.split {
  /* split mode */
}
.md-source {
  flex: 1;
  border: none;
  outline: none;
  resize: none;
  font-family: var(--font-mono);
  font-size: 13px; line-height: 1.6;
  padding: 14px;
  background: rgba(2, 6, 23, 0.6);
  color: var(--color-text);
  border-right: 1px solid var(--color-border);
  white-space: pre; overflow: auto;
}
.md-editor.is-light .md-source {
  background: #fafafa;
  color: #1e293b;
  -webkit-text-fill-color: #1e293b;
}
.md-editor.is-light .md-toolbar {
  background: rgba(241, 245, 249, 0.92);
}
.md-editor.is-light .md-preview :deep(code) {
  background: rgba(15, 23, 42, 0.06);
  color: #b45309;
  -webkit-text-fill-color: #b45309;
}
.md-editor.is-light .md-preview :deep(pre) {
  background: #f8fafc;
  border: 1px solid rgba(15, 30, 60, 0.12);
}
.md-editor.is-light .md-preview :deep(pre code) {
  background: transparent;
  color: #1e293b;
  -webkit-text-fill-color: #1e293b;
}
.md-preview {
  flex: 1;
  overflow: auto;
  padding: 14px 18px;
  font-size: 14px; line-height: 1.7;
  color: var(--color-text);
}
.md-body.source-only {
  display: block;
  width: 100%; height: 100%;
}
.md-body.preview-only {
  display: block;
}

/* Markdown 元素 */
.md-preview :deep(h1),
.md-preview :deep(h2),
.md-preview :deep(h3),
.md-preview :deep(h4) {
  color: var(--color-text);
  margin: 18px 0 10px;
  font-weight: 600;
}
.md-preview :deep(h1) { font-size: 22px; border-bottom: 1px solid var(--color-border); padding-bottom: 8px; }
.md-preview :deep(h2) { font-size: 18px; }
.md-preview :deep(h3) { font-size: 16px; }
.md-preview :deep(h4) { font-size: 14px; }
.md-preview :deep(p) { margin: 8px 0; color: var(--color-text); }
.md-preview :deep(a) { color: var(--color-primary); text-decoration: none; }
.md-preview :deep(a):hover { text-decoration: underline; }
.md-preview :deep(ul),
.md-preview :deep(ol) { padding-left: 22px; margin: 8px 0; }
.md-preview :deep(li) { margin: 4px 0; }
.md-preview :deep(code) {
  font-family: var(--font-mono);
  font-size: 12.5px;
  background: rgba(0, 212, 255, 0.08);
  padding: 1px 5px;
  border-radius: 3px;
  color: var(--color-primary);
}
.md-preview :deep(pre) {
  background: #0f172a;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  padding: 12px 14px;
  overflow: auto;
  margin: 10px 0;
}
.md-preview :deep(pre code) {
  background: transparent !important;
  padding: 0;
  color: var(--color-text);
  font-size: 12.5px;
  line-height: 1.6;
}
.md-preview :deep(table) {
  border-collapse: collapse;
  width: 100%;
  margin: 10px 0;
  font-size: 13px;
}
.md-preview :deep(th),
.md-preview :deep(td) {
  border: 1px solid var(--color-border);
  padding: 8px 10px;
  text-align: left;
}
.md-preview :deep(th) { background: rgba(0, 212, 255, 0.06); color: var(--color-primary); }
.md-preview :deep(tr:nth-child(even)) td { background: rgba(255, 255, 255, 0.02); }
.md-preview :deep(blockquote) {
  border-left: 3px solid var(--color-primary);
  margin: 10px 0;
  padding: 4px 12px;
  color: var(--color-text-2);
  background: rgba(0, 212, 255, 0.04);
}
.md-preview :deep(hr) {
  border: none;
  border-top: 1px solid var(--color-border);
  margin: 16px 0;
}
.md-preview :deep(img) { max-width: 100%; border-radius: var(--radius-sm); }

/* highlight.js 代码块已用 atom-one-dark 主题，深色背景对比好 */
</style>