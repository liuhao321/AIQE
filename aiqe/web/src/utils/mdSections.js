// utils/mdSections.js — 把 Markdown 内容解析为结构化对象
// 专门针对 AIQE 渲染规范：每个 convert 类型对应一种解析策略
//
// 依赖 marked 库（已在 MarkdownEditor 中 import）
import { marked } from 'marked'

/* ============================================================
 * 通用：去掉 frontmatter
 * ============================================================ */
export function stripFrontmatter(content) {
  if (!content) return { body: '', frontmatter: '' }
  // 开头 --- ... --- ：保留 frontmatter
  const m = content.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/)
  if (m) {
    return {
      frontmatter: m[0],         // 完整 --- ... --- 块
      body: content.slice(m[0].length),
    }
  }
  return { frontmatter: '', body: content || '' }
}

/* ============================================================
 * 通用：用 marked.lexer 把内容切成「令牌」
 * 返回: { frontmatter, body, tokens }
 *   - frontmatter: 完整 `--- ... ---` 块（含换行）；无则为空字符串
 *   - body:        去除 frontmatter 后的正文
 *   - tokens:      body 切出的 marked 令牌
 * ============================================================ */
export function tokenize(content) {
  const { frontmatter, body } = stripFrontmatter(content || '')
  let tokens = []
  try {
    tokens = marked.lexer(body)
  } catch { /* ignore */ }
  return { frontmatter, body, tokens }
}

/* ============================================================
 * 通用：把 tokens 切成嵌套章节树（h2 → h3 → h4）
 *  - heading depth=2 → 新增顶层 section
 *  - heading depth=3 → 加入最近一个 h2 section 的 children
 *  - heading depth>=4 → 加入最近一个 h3 section 的 children
 *  - 其他 token → 加入最近一个 heading 的 blocks（用 _target 跟踪当前活跃节点）
 * ============================================================ */
export function splitSections(tokens) {
  const sections = []
  let curH2 = null
  let curH3 = null
  let curH4 = null
  const _pushChild = (parent, node) => { parent.children.push(node) }
  for (const t of tokens || []) {
    if (t.type === 'heading') {
      if (t.depth === 2) {
        curH2 = { title: t.text || '', level: 2, blocks: [], children: [] }
        sections.push(curH2)
        curH3 = null
        curH4 = null
      } else if (t.depth === 3 && curH2) {
        curH3 = { title: t.text || '', level: 3, blocks: [], children: [] }
        _pushChild(curH2, curH3)
        curH4 = null
      } else if (t.depth >= 4 && curH3) {
        curH4 = { title: t.text || '', level: t.depth, blocks: [], children: [] }
        _pushChild(curH3, curH4)
      }
    } else {
      const target = curH4 || curH3 || curH2
      if (target) target.blocks.push(t)
    }
  }
  return sections
}

/* ============================================================
 * 工具：把 token 里的 table 转成 { header: [...], rows: [[...], ...] }
 * ============================================================ */
export function tableToObject(token) {
  if (!token || token.type !== 'table') return null
  return {
    header: (token.header || []).map(h => h.text),
    rows: (token.rows || []).map(row => row.map(c => c.text)),
    align: token.align || [],
  }
}

export function codeToObject(token) {
  if (!token || token.type !== 'code') return null
  return { lang: token.lang || '', text: token.text || '' }
}

export function listToObject(token) {
  if (!token || token.type !== 'list') return null
  // ordered/unordered; items: [{text, tokens: [], checked?}]
  return {
    ordered: !!token.ordered,
    items: (token.items || []).map(it => it.text || ''),
  }
}

/* ============================================================
 * apidoc 解析（按真实数据的实际结构）
 *  真实 .md 大致结构：
 *    ## <h2 title>             ← 章节
 *    ### <h3 title>            ← 子节（基本信息 / 表格 / 代码 / 子章节）
 *    | 表格 |
 *    ```code```
 *
 *  我们对每个 h2+h3 区块做关键词识别，识别成 14 个逻辑字段：
 *    基本信息、URL参数、请求头参数、请求体格式、请求体参数、请求示例、
 *    正常响应头、正常响应体格式、正常响应体参数、正常响应示例、
 *    异常响应体格式、异常响应体参数、异常响应示例、异常响应状态码
 *
 *  基本信息特殊：每个字段以 ### 接口ID / ### 接口名称 等 h3 列出
 * ============================================================ */
export function parseApidoc(content) {
  const { tokens, frontmatter } = tokenize(content)
  const sections = splitSections(tokens)

  const result = {
    basic: null,             // { 接口ID, 接口名称, 请求方法, 请求路径, 完整URL示例, 描述 }
    urlParams: null,         // {header, rows}
    headers: null,
    reqType: null,           // 请求体格式
    reqBody: null,           // 请求体参数
    reqExample: null,        // {lang, text}
    respHeader: null,        // 正常响应头
    respType: null,          // 正常响应体格式
    respBody: null,          // 正常响应体参数
    respExample: null,
    errType: null,
    errBody: null,
    errExample: null,
    errStatus: null,         // 异常响应状态码
    raw: { sections },
    frontmatter: frontmatter || '',  // 完整 --- ... --- 块；序列化时原样回写
  }

  // 标准化标题（去前缀"一、二、三、…" + 数字编号"5.1.1" "4.1" 等 + 首尾空白）
  const norm = (t) => (t || '')
    .replace(/^[一二三四五六七八九十]+[、.\s]*/, '')
    .replace(/^\d+(\.\d+)*[.、\s]*/, '')
    .trim()

  // 已知小节标题（含变体）
  const basicKeys = ['接口ID', '接口名称', '请求方法', '请求路径', '完整URL示例', '描述', '请求URL', 'URL示例']
  const TITLES_TO_KEYS = {
    '基本信息': 'basic',
    'url参数': 'urlParams',
    '请求头参数': 'headers',
    '请求体格式': 'reqType',
    '请求体参数': 'reqBody',
    '请求体参数定义': 'reqBody',
    '请求示例': 'reqExample',
    '正常响应头': 'respHeader',
    '正常响应体格式': 'respType',
    '正常响应体参数': 'respBody',
    '正常响应体参数定义': 'respBody',
    '正常响应示例': 'respExample',
    '异常响应体格式': 'errType',
    '异常响应体参数': 'errBody',
    '异常响应体参数定义': 'errBody',
    '异常响应示例': 'errExample',
    '异常响应状态码': 'errStatus',
  }

  // 先尝试"基本信息"：通常是 ## <h2> 下若干 ### 字段
  // 走遍所有 h2 段，每个段内有若干 ### 子段
  for (const sec of sections) {
    const h2 = norm(sec.title).toLowerCase().replace(/\s+/g, '')
    // 基本信息：每个 ### 子段是一个字段
    if (h2 === '基本信息') {
      const obj = {}
      for (const sub of sec.children) {
        const key = (sub.title || '').trim()
        // 第一个 table / paragraph / code 作为值
        let val = ''
        for (const b of sub.blocks) {
          if (b.type === 'table') { val = (b.rows?.[0]?.[0]) || ''; break }
          if (b.type === 'paragraph') { val = (b.text || '').trim(); break }
          if (b.type === 'code') { val = (b.text || '').trim(); break }
        }
        if (key) obj[key] = val
      }
      // 兼容老格式：## 基本信息 下直接放 3 列表格（字段名 | 值 | 说明）
      if (!Object.keys(obj).length) {
        for (const b of sec.blocks) {
          if (b.type === 'table') {
            const tbl = tableToObject(b)
            for (const r of tbl.rows || []) {
              const k = (r[0] || '').trim()
              if (k) obj[k] = (r[1] || '').trim()
            }
            break
          }
        }
      }
      if (Object.keys(obj).length) result.basic = obj
      continue
    }

    // 其它章节：每个 h2 下几个 h3 子节，每个子节类型映射
    // 先看 h2 本身是否是已知章节
    const directKey = TITLES_TO_KEYS[h2]
    if (directKey && directKey !== 'basic') {
      // 找第一个匹配的 block
      if (!result[directKey]) {
        for (const b of sec.blocks) {
          if (!result[directKey] && b.type === 'table') result[directKey] = tableToObject(b)
          else if (!result[directKey] && b.type === 'code') result[directKey] = codeToObject(b)
        }
        // 如果 h2 下有 ### 子节，按子节类型尝试
        if (!result[directKey]) {
          for (const sub of sec.children) {
            const subKey = TITLES_TO_KEYS[norm(sub.title).toLowerCase().replace(/\s+/g, '')]
            if (subKey && subKey !== 'basic') {
              for (const b of sub.blocks) {
                if (!result[subKey] && b.type === 'table') result[subKey] = tableToObject(b)
                else if (!result[subKey] && b.type === 'code') result[subKey] = codeToObject(b)
              }
            }
          }
        }
      }
      continue
    }

    // h2 不匹配已知章节 → 扫所有 h3 子节
    for (const sub of sec.children) {
      const subKey = TITLES_TO_KEYS[norm(sub.title).toLowerCase().replace(/\s+/g, '')]
      if (subKey && subKey !== 'basic' && !result[subKey]) {
        for (const b of sub.blocks) {
          if (!result[subKey] && b.type === 'table') result[subKey] = tableToObject(b)
          else if (!result[subKey] && b.type === 'code') result[subKey] = codeToObject(b)
        }
      }
    }
  }

  // 对正常响应/异常响应做兜底：识别 ## 五、响应 这种整体标题
  for (const sec of sections) {
    const h2 = norm(sec.title).toLowerCase().replace(/\s+/g, '')
    if (h2 === '响应') {
      // 子节通常是 ### 5.1 正常响应 / ### 5.2 异常响应
      for (const sub of sec.children) {
        const isNormal = /5\.1|正常|根据.*响应/.test(sub.title) || sub.title.includes('正常')
        const isErr = /5\.2|异常|错误/.test(sub.title) || sub.title.includes('异常')
        const prefix = isNormal && !isErr ? 'resp' : isErr ? 'err' : null
        if (!prefix) continue
        for (const subSub of sub.children) {
          const k = TITLES_TO_KEYS[norm(subSub.title).toLowerCase().replace(/\s+/g, '')]
          if (k && k.startsWith(prefix) && !result[k]) {
            for (const b of subSub.blocks) {
              if (!result[k] && b.type === 'table') result[k] = tableToObject(b)
              else if (!result[k] && b.type === 'code') result[k] = codeToObject(b)
            }
          }
        }
      }
    }
  }

  // 兜底：基本信息的"### 接口XX"识别失败时，从顶层任何地方找含这些 key 的 paragraph
  if (!result.basic || Object.keys(result.basic).length === 0) {
    const obj = {}
    for (const t of tokens) {
      if (t.type === 'heading' && t.depth === 3 && basicKeys.includes((t.text || '').trim())) {
        const idx = tokens.indexOf(t)
        const next = tokens[idx + 1]
        if (next?.type === 'paragraph') {
          obj[(t.text || '').trim()] = (next.text || '').trim()
        }
      }
    }
    if (Object.keys(obj).length) result.basic = obj
  }

  return result
}

/* ============================================================
 * apidoc → Markdown（编辑后写回）
 * 重建文档：按规范章节顺序输出。
 * 兼容两种真实数据格式：
 *   - 老的"## 基本信息 + table"（合成请求数据示例）
 *   - 新的"## 一、基本信息 + ### 接口XX"（真实数据）
 *  此处用"新格式"统一写出。
 * ============================================================ */
export function serializeApidoc(parsed) {
  const sections = []
  const order = [
    ['一、基本信息', 'basic', 'basic', null],
    ['二、URL参数', 'urlParams', 'table', null],
    ['三、请求头参数', 'headers', 'table', null],
    ['四、请求体参数', null, 'reqGroup', null],  // 复合
    ['五、响应', null, 'respGroup', null],     // 复合
  ]

  for (const [title, key, kind] of order) {
    sections.push(`## ${title}`)
    if (kind === 'basic') {
      const data = parsed[key] || {}
      // 写 6 个标准字段（缺失则写 "待补充"）
      const fields = ['接口ID', '接口名称', '请求方法', '请求路径', '完整URL示例', '描述']
      for (const f of fields) {
        sections.push(`### ${f}`)
        sections.push(data[f] || '待补充')
      }
    } else if (kind === 'table') {
      const data = parsed[key]
      if (!data) {
        sections.push('| 参数名 | 值 | 说明 |')
        sections.push('|--------|-----|------|')
        sections.push('| 无 | 无 | 无 |')
      } else {
        sections.push(tableToMarkdown(data))
      }
    } else if (kind === 'reqGroup') {
      // 请求体格式 + 请求体参数
      sections.push('### 4.1 请求体格式')
      if (!parsed.reqType) {
        sections.push('| 类型 | 说明 |')
        sections.push('|------|------|')
        sections.push('| 无 | 该接口无请求体 |')
      } else {
        sections.push(tableToMarkdown(parsed.reqType))
      }
      sections.push('')
      sections.push('### 4.2 请求体参数')
      if (!parsed.reqBody) {
        sections.push('| 参数名 | 值 | 说明 |')
        sections.push('|--------|-----|------|')
        sections.push('| 无 | 无 | 该接口无请求体参数 |')
      } else {
        sections.push(tableToMarkdown(parsed.reqBody))
      }
      // 请求示例 (在请求体后)
      if (parsed.reqExample) {
        const lang = parsed.reqExample.lang || 'json'
        sections.push('')
        sections.push('### 4.3 请求示例')
        sections.push('```' + lang)
        sections.push((parsed.reqExample.text || '').trim())
        sections.push('```')
      }
    } else if (kind === 'respGroup') {
      // 正常响应 / 异常响应
      sections.push('### 5.1 正常响应')
      sections.push('#### 5.1.1 正常响应头')
      sections.push(tableToMarkdown(parsed.respHeader || { header: ['字段名','值','说明'], rows: [['Content-Type','application/json;charset=UTF-8','响应体格式：JSON']] }))
      sections.push('')
      sections.push('#### 5.1.2 正常响应体格式')
      sections.push(tableToMarkdown(parsed.respType || { header: ['类型','说明'], rows: [['JSON','JSON 格式数据']] }))
      sections.push('')
      sections.push('#### 5.1.3 正常响应体参数')
      sections.push(tableToMarkdown(parsed.respBody || { header: ['参数路径','类型','说明'], rows: [['code','string','状态码'], ['msg','string','提示信息']] }))
      sections.push('')
      sections.push('#### 5.1.4 正常响应示例')
      sections.push('```json')
      sections.push((parsed.respExample?.text || '').trim() || '{}')
      sections.push('```')
      sections.push('')
      sections.push('### 5.2 异常响应')
      if (parsed.errStatus) {
        sections.push('#### 5.2.1 异常响应状态码')
        sections.push(tableToMarkdown(parsed.errStatus))
      } else {
        sections.push('#### 5.2.1 异常响应体格式')
        sections.push(tableToMarkdown(parsed.errType || { header: ['类型','说明'], rows: [['未捕获','本次录制未捕获异常响应']] }))
      }
      sections.push('')
      sections.push('#### 5.2.2 异常响应体参数')
      sections.push(tableToMarkdown(parsed.errBody || { header: ['参数路径','类型','说明'], rows: [['未捕获','-','本次录制未捕获异常参数']] }))
      sections.push('')
      sections.push('#### 5.2.3 异常响应示例')
      sections.push('```json')
      sections.push((parsed.errExample?.text || '').trim() || '// 待补充')
      sections.push('```')
    }
    sections.push('')
  }
  // 保留 frontmatter（--- convert: apidoc ---）原样回写
  const fm = parsed.frontmatter || ''
  // 兼容：如果 frontmatter 末尾没有换行，补上
  const fmNorm = fm && !fm.endsWith('\n') ? fm + '\n' : fm
  return fmNorm + sections.join('\n').trim() + '\n'
}

function tableToMarkdown(tbl) {
  const header = tbl.header || []
  const rows = tbl.rows || []
  const lines = []
  lines.push('| ' + header.join(' | ') + ' |')
  lines.push('| ' + header.map(() => '---').join(' | ') + ' |')
  for (const r of rows) {
    lines.push('| ' + r.join(' | ') + ' |')
  }
  return lines.join('\n')
}

/* ============================================================
 * apitest 解析（按真实数据格式）
 *  真实 .md 大致结构：
 *    ## <用例标题>            ← 一个用例
 *    ### 用例信息               ← 表（字段/内容）
 *    ### 请求信息               ← 表（项目/内容，含 URL/方法）
 *    ### 请求头                 ← 表（参数名/值/说明）
 *    ### URL参数                ← 表（参数名/值/说明）
 *    ### 请求体参数             ← 表（参数名/值/说明）
 *    ### 预期结果               ← 无序列表 / 段落
 *  标题不再要求 'TC_<id> - <title>' 格式，直接用标题作 case.title
 * ============================================================ */
export function parseApitest(content) {
  // tokenize 已剥离 frontmatter，单独留存供序列化时原样回写
  const { tokens, frontmatter } = tokenize(content)
  const sections = splitSections(tokens)
  const cases = []
  let idx = 0
  for (const sec of sections) {
    const title = (sec.title || '').trim()
    if (!title) continue
    const info = {}
    for (const sub of sec.children) {
      const key = (sub.title || '').trim().toLowerCase().replace(/\s+/g, '')
      if (key === '用例信息') info.info = firstTable(sub)
      else if (key === '请求信息') info.request = firstTable(sub)
      else if (key === '请求头') info.headers = firstTable(sub)
      else if (key === 'url参数') info.urlParams = firstTable(sub)
      else if (key === '请求体参数') {
        info.body = firstTable(sub)
        // 支持 ```json 代码块形式的原始 JSON 请求体（嵌套结构表格表达不了）
        for (const b of sub.blocks || []) {
          if (b.type === 'code' && (b.text || '').trim()) { info.bodyRaw = b.text; break }
        }
      }
      else if (key === '预期结果') {
        for (const b of sub.blocks) {
          if (b.type === 'list') { info.expected = listToStructuredList(b); break }
          if (b.type === 'paragraph' && !info.expected) info.expected = [{ text: b.text, ordered: false }]
        }
        if (!info.expected) info.expected = []
      }
    }
    // 用例编号：优先从 info 表里取"用例编号"字段，否则 fallback 到 section title
    const num = info.info?.rows?.find(r => /用例编号/.test(r[0] || ''))?.[1]
    cases.push({
      id: num || `case_${String(idx + 1).padStart(3, '0')}`,
      title,
      ...info,
    })
    idx++
  }
  // frontmatter（--- convert: apitest / batch / interface_key ---）挂在数组上，序列化时原样回写
  if (frontmatter) cases.frontmatter = frontmatter
  return cases
}

/* ============================================================
 * apitest → Markdown
 *  按真实数据格式写出：## 标题 + 6 个 ### 子节
 * ============================================================ */
export function serializeApitest(cases) {
  const lines = []
  // frontmatter（--- ... ---）原样回写到文件头
  const fm = (cases && cases.frontmatter) || ''
  if (fm) lines.push(fm.replace(/\r?\n$/, ''))
  for (const c of cases || []) {
    lines.push(`## ${c.title}`)
    if (c.info) {
      lines.push('### 用例信息')
      lines.push('')
      lines.push(tableToMarkdown(c.info))
    }
    if (c.request) {
      lines.push('### 请求信息')
      lines.push('')
      lines.push(tableToMarkdown(c.request))
    }
    if (c.headers) {
      lines.push('### 请求头')
      lines.push('')
      lines.push(tableToMarkdown(c.headers))
    }
    if (c.urlParams) {
      lines.push('### URL参数')
      lines.push('')
      lines.push(tableToMarkdown(c.urlParams))
    }
    if (c.bodyRaw && c.bodyRaw.trim()) {
      // 原始 JSON 请求体：写 ```json 代码块
      lines.push('### 请求体参数')
      lines.push('')
      lines.push('```json')
      lines.push(c.bodyRaw.replace(/\r?\n$/, ''))
      lines.push('```')
    } else if (c.body) {
      lines.push('### 请求体参数')
      lines.push('')
      lines.push(tableToMarkdown(c.body))
    }
    if (c.expected && c.expected.length) {
      lines.push('### 预期结果')
      lines.push('')
      for (const item of c.expected) {
        lines.push(`- ${item.text || ''}`)
      }
    }
    lines.push('')
  }
  return lines.join('\n').trim() + '\n'
}

/* ============================================================
 * uitest 解析
 *  跟 apitest 类似，但 title 不要求 TC_xxx 格式
 *  小节：用例信息 / 测试步骤 / 预期结果
 * ============================================================ */
export function parseUitest(content) {
  // tokenize 已剥离 frontmatter，单独留存供序列化时原样回写
  const { tokens, frontmatter } = tokenize(content)
  const sections = splitSections(tokens)
  const cases = []
  let idx = 0
  for (const sec of sections) {
    const title = (sec.title || '').trim()
    if (!title) continue
    const info = { idx: idx++ }
    for (const sub of sec.children) {
      const key = (sub.title || '').trim()
      if (key === '用例信息') info.info = firstTable(sub)
      else if (key === '测试步骤') {
        for (const b of sub.blocks) {
          if (b.type === 'list') { info.steps = listToStructuredList(b); break }
        }
        if (!info.steps) info.steps = []
      }
      else if (key === '预期结果') {
        for (const b of sub.blocks) {
          if (b.type === 'list') { info.expected = listToStructuredList(b); break }
        }
        if (!info.expected) info.expected = []
      }
    }
    // 用例编号：优先从 info 表里取"用例编号"字段
    const no = info.info?.rows?.find(r => /用例编号/.test(r[0] || ''))?.[1] || ''
    cases.push({ title, no, ...info })
  }
  // frontmatter 挂在数组上，序列化时原样回写
  if (frontmatter) cases.frontmatter = frontmatter
  return cases
}

/* ============================================================
 * uitest → Markdown
 * ============================================================ */
export function serializeUitest(cases) {
  const lines = []
  // frontmatter（--- ... ---）原样回写到文件头
  const fm = (cases && cases.frontmatter) || ''
  if (fm) lines.push(fm.replace(/\r?\n$/, ''))
  for (const c of cases || []) {
    // 用例编号同步进用例信息表（无则插入首行）
    if (c.no != null && c.no !== '' && c.info) {
      const rows = c.info.rows || (c.info.rows = [])
      const noRow = rows.find(r => /用例编号/.test(r[0] || ''))
      if (noRow) noRow[1] = c.no
      else rows.unshift(['用例编号', c.no])
    }
    lines.push(`## ${c.title}`)
    if (c.info) {
      lines.push('### 用例信息')
      lines.push(tableToMarkdown(c.info))
    }
    if (c.steps && c.steps.length) {
      lines.push('### 测试步骤')
      c.steps.forEach((it, i) => {
        lines.push(`${i + 1}. ${it.text || ''}`)
      })
    }
    if (c.expected && c.expected.length) {
      lines.push('### 预期结果')
      for (const it of c.expected) {
        lines.push(`- ${it.text || ''}`)
      }
    }
    lines.push('')
  }
  return lines.join('\n').trim() + '\n'
}

/* ============================================================
 * mindmap 解析
 *  把 Markdown 标题层级（#/##/###...）解析为树
 *  返回：{ title, level, children: [...] }
 * ============================================================ */
export function parseMindmap(content) {
  // 按行扫描：跳过分隔线（---/***等），识别 # 标题层级
  const stripped = stripFrontmatter(content || '')
  const body = typeof stripped === 'string' ? stripped : stripped.body
  const lines = body.split(/\r?\n/)
  const root = { title: '思维导图', level: 0, children: [] }
  const stack = [root]
  for (const line of lines) {
    const m = line.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/)
    if (!m) continue
    const level = m[1].length
    const title = m[2].replace(/\\#/g, '#').trim()
    const node = { title, level, children: [] }
    while (stack.length > 1 && stack[stack.length - 1].level >= level) stack.pop()
    stack[stack.length - 1].children.push(node)
    stack.push(node)
  }
  return root
}

/* ============================================================
 * 工具：从子节里取第一个 table
 * ============================================================ */
function firstTable(section) {
  for (const b of section.blocks || []) {
    if (b.type === 'table') return tableToObject(b)
  }
  return null
}

/* ============================================================
 * list → 结构化（[{text}]）
 * marked list token：ordered? items: [{text, ...}]
 * ============================================================ */
function listToStructuredList(token) {
  if (!token || token.type !== 'list') return []
  return (token.items || []).map(it => ({
    text: (it.text || '').replace(/\s+/g, ' ').trim(),
    ordered: !!token.ordered,
  }))
}