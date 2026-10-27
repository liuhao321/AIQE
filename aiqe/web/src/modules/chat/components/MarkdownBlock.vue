<!--
  components/MarkdownBlock.vue — 渲染 AI 回复（Markdown + 代码高亮）

  - 内容来自 LLM，属于不可信输入：HTML 已在 markdown.js 里转义
  - 代码块用 highlight.js 高亮；深色主题用 atom-one-dark，
    浅色主题由 styles/hljs-overrides.css 接管配色
-->
<template>
  <div ref="root" class="md-body" v-html="html"></div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted } from 'vue'
import hljs from 'highlight.js/lib/core'
import javascript from 'highlight.js/lib/languages/javascript'
import typescript from 'highlight.js/lib/languages/typescript'
import python from 'highlight.js/lib/languages/python'
import bash from 'highlight.js/lib/languages/bash'
import shell from 'highlight.js/lib/languages/shell'
import json from 'highlight.js/lib/languages/json'
import xml from 'highlight.js/lib/languages/xml'
import htmlLang from 'highlight.js/lib/languages/xml'
import css from 'highlight.js/lib/languages/css'
import sql from 'highlight.js/lib/languages/sql'
import yaml from 'highlight.js/lib/languages/yaml'
import java from 'highlight.js/lib/languages/java'
import go from 'highlight.js/lib/languages/go'
import plaintext from 'highlight.js/lib/languages/plaintext'
import 'highlight.js/styles/atom-one-dark.css'

import { renderMarkdown } from '../markdown.js'

const props = defineProps({
  content: { type: String, default: '' },
})

// 注册常用语言（不注册全部，避免打包体积暴涨）
const LANGS = {
  javascript, typescript, python, bash, shell, json, xml,
  css, sql, yaml, java, go, plaintext,
}
for (const [name, def] of Object.entries(LANGS)) {
  hljs.registerLanguage(name, def)
}

// 别名（跟常见写法对齐）
hljs.registerAliases(['js', 'jsx', 'mjs'], { languageName: 'javascript' })
hljs.registerAliases(['ts', 'tsx'], { languageName: 'typescript' })
hljs.registerAliases(['py'], { languageName: 'python' })
hljs.registerAliases(['sh', 'zsh'], { languageName: 'bash' })
hljs.registerAliases(['yml'], { languageName: 'yaml' })

const root = ref()

const html = computed(() => renderMarkdown(props.content))

async function highlight() {
  await nextTick()
  const blocks = root.value?.querySelectorAll('pre code')
  if (!blocks) return
  blocks.forEach((el) => {
    if (el.dataset.hljsDone === '1') return
    const lang = (el.className.match(/language-([\w-]+)/) || [])[1]
    const source = el.textContent || ''
    try {
      if (lang && hljs.getLanguage(lang)) {
        el.innerHTML = hljs.highlight(source, { language: lang, ignoreIllegals: true }).value
      } else {
        el.innerHTML = hljs.highlightAuto(source).value
      }
      el.dataset.hljsDone = '1'
    } catch {
      /* 高亮失败就保持原文 */
    }
  })
}

watch(() => props.content, highlight)
onMounted(highlight)
</script>

<style scoped>
.md-body {
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}

/* v-html 里的元素拿不到 scoped 属性，用 :deep() 才有样式 */
.md-body :deep(> *:first-child) { margin-top: 0; }
.md-body :deep(> *:last-child) { margin-bottom: 0; }

.md-body :deep(p) { margin: 0 0 8px; }
.md-body :deep(ul),
.md-body :deep(ol) { margin: 4px 0 8px; padding-left: 22px; }
.md-body :deep(ul) { list-style: disc; }
.md-body :deep(ol) { list-style: decimal; }
.md-body :deep(li) { margin: 2px 0; }

.md-body :deep(h1),
.md-body :deep(h2),
.md-body :deep(h3),
.md-body :deep(h4) {
  margin: 12px 0 6px;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.4;
}
.md-body :deep(h1) { font-size: 17px; }
.md-body :deep(h2) { font-size: 16px; }

.md-body :deep(a) {
  color: var(--color-primary);
  text-decoration: underline;
}

.md-body :deep(blockquote) {
  margin: 6px 0;
  padding: 4px 10px;
  border-left: 3px solid var(--color-border-glow);
  color: var(--color-text-2);
}

.md-body :deep(code) {
  font-family: var(--font-mono);
  font-size: 12.5px;
}

.md-body :deep(:not(pre) > code) {
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  background: var(--bg-hover);
  color: var(--color-primary);
}

.md-body :deep(pre) {
  margin: 8px 0;
  padding: 12px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: #0f172a;
  overflow-x: auto;
}

.md-body :deep(pre code) {
  background: transparent;
  color: inherit;
  -webkit-text-fill-color: inherit;
  white-space: pre;
}

.md-body :deep(table) {
  width: 100%;
  margin: 8px 0;
  border-collapse: collapse;
  font-size: 13px;
}
.md-body :deep(th),
.md-body :deep(td) {
  padding: 5px 8px;
  border: 1px solid var(--color-border);
  text-align: left;
}

/* 浅色主题：代码块换成浅底（token 配色由 styles/hljs-overrides.css 接管） */
html[data-theme='light'] .md-body :deep(pre) {
  background: #f8fafc;
  border-color: rgba(15, 30, 60, 0.12);
}
html[data-theme='light'] .md-body :deep(:not(pre) > code) {
  background: rgba(0, 212, 255, 0.12);
  color: #0b5f7a;
}
html[data-theme='light'] .md-body :deep(a) { color: #0369a1; }
</style>
