// api/testcase.js — AI-自动化测试用例（Part5 新增）
// 只读：列类型 / 列用例 / 取单个用例 yaml 内容（编辑器 TAB2 用）
import { http } from './http.js'

export const testcaseApi = {
  /** 列出 AI-自动化测试用例/ 下所有类型子目录 */
  listTypes: (projectId) =>
    http.get('/testcases/types', { query: { projectId } }),

  /** 列出指定 type 下的所有用例（_index.yaml + 每个 case yaml） */
  list: (projectId, type) =>
    http.get('/testcases', { query: { projectId, type } }),

  /** 取单个用例的完整 yaml（编辑器 TAB2 面板） */
  detail: (projectId, caseId, type) =>
    http.get(`/testcases/${encodeURIComponent(caseId)}`, {
      query: { projectId, type },
    }),
}
