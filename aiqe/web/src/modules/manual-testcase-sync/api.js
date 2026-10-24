// modules/manual-testcase-sync/api.js — 同步手工用例到自动化用例 API
import { http } from '../../api/http.js'

/**
 * 把一条手工用例同步到 AI-自动化测试用例/{target_type}/{module_name}/{case_id}.yaml
 *  同步成功且原已存在 → updated=true（覆盖更新，不重复追加）
 *  首次同步         → updated=false
 */
export const manualTestcaseSyncApi = {
  sync: (projectId, payload) =>
    http.post('/manual-testcases/sync', payload, { query: { projectId } }),
}