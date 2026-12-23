// modules/chat/markdown.js — AI 回复的 Markdown 渲染
//
// 用独立的 Marked 实例（不污染全局 marked），并把原始 HTML 转义掉：
// LLM 返回的内容属于不可信输入，直接 v-html 会有 XSS 风险。
import { Marked } from 'marked'

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[c])
}

const md = new Marked({
  renderer: {
    // 原始 HTML（块级和行内都走这里）一律转义成文本
    html(token) {
      return escapeHtml(token.text)
    },
  },
})

/**
 * 把 Markdown 渲染成 HTML
 * @param {string} text
 * @returns {string} HTML 字符串
 */
export function renderMarkdown(text) {
  if (!text) return ''
  try {
    return md.parse(String(text))
  } catch {
    return escapeHtml(text)
  }
}
