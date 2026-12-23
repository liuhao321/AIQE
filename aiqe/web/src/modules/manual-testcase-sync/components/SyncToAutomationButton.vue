<template>
  <el-button
    :type="type"
    :size="size"
    :text="text"
    :icon="Upload"
    :loading="loading"
    :disabled="!canSync"
    :title="iconOnly ? '同步到自动化用例' : ''"
    @click.stop="onClick"
  >
    <template v-if="!iconOnly">同步到自动化用例</template>
  </el-button>
</template>

<script setup>
import { ref, computed } from 'vue'
import { Upload } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { manualTestcaseSyncApi } from '../api.js'

const props = defineProps({
  /** 当前 md 文件相对工作空间根的路径；用于推导 moduleName */
  mdPath: { type: String, required: true },
  /** 手工用例类型：'apitest' | 'uitest' */
  sourceType: { type: String, required: true, validator: (v) => ['apitest', 'uitest'].includes(v) },
  /** 当前选中的 case（来自 parseApitest / parseUitest 解析结果） */
  caseData: { type: Object, default: null },
  /** 显式指定目标模块名；不传则从 mdPath 推（取 dirname） */
  moduleName: { type: String, default: '' },
  /** 按钮形态：默认 toolbar 的完整按钮；iconOnly=true 时只显示上传图标（用于列表行） */
  iconOnly: { type: Boolean, default: false },
  /** 透传给 el-button 的 type */
  type: { type: String, default: 'warning' },
  /** 透传给 el-button 的 size */
  size: { type: String, default: 'small' },
  /** 透传给 el-button 的 text */
  text: { type: Boolean, default: false },
})

const loading = ref(false)
const projectStore = useCurrentProjectStore()

const canSync = computed(() => !!props.caseData && !!projectStore.currentProjectId)

/** 默认从 mdPath 推导：取 basename(dirname(mdPath))，对应"模块名" */
const _moduleName = computed(() => {
  if (props.moduleName) return props.moduleName
  const p = (props.mdPath || '').replace(/\\/g, '/')
  const noFile = p.includes('/') ? p.slice(0, p.lastIndexOf('/')) : ''
  if (!noFile) return ''
  const segs = noFile.split('/').filter(Boolean)
  return segs[segs.length - 1] || ''
})

/** 把前端的 case 对象转成 backend 期望的 payload */
function _extractCasePayload(c) {
  // 1) 取 case_id（apitest 已自带 id；uitest 需要从 info.用例编号 取）
  let id = (c.id || '').trim()
  if (!id && c.info && Array.isArray(c.info.rows)) {
    for (const row of c.info.rows) {
      if ((row[0] || '').trim() === '用例编号') {
        id = (row[1] || '').trim()
        break
      }
    }
  }
  if (!id) {
    throw new Error('该用例缺少「用例编号」（16-64 位字母/数字/下划线/连字符）')
  }

  // 2) expected → [{text, ordered}]
  const expected = (c.expected || []).map((e) => ({
    text: e.text || '',
    ordered: !!e.ordered,
  }))

  // 3) steps：uitest 直接传；apitest 留空（后端从 request/headers/params/body 合成）
  const steps = (c.steps || []).map((s) => (typeof s === 'string' ? s : (s && s.text) || ''))

  return {
    id,
    title: c.title || '',
    info: c.info || { header: [], rows: [] },
    request: c.request || null,
    headers: c.headers || null,
    urlParams: c.urlParams || null,
    body: c.body || null,
    steps,
    expected,
  }
}

async function onClick() {
  if (!canSync.value) return
  if (!_moduleName.value) {
    ElMessage.warning('无法推导目标模块名（mdPath 不规范）')
    return
  }
  loading.value = true
  try {
    const payload = _extractCasePayload(props.caseData)
    const r = await manualTestcaseSyncApi.sync(projectStore.currentProjectId, {
      sourceType: props.sourceType,
      moduleName: _moduleName.value,
      case: payload,
    })
    if (r.ok) {
      const d = r.data || {}
      const loc = `AI-自动化测试用例/${d.target_type}/${d.module_name}/`
      ElMessage.success(
        d.updated ? `已更新同步到 ${loc}` : `已同步到 ${loc}`
      )
    } else {
      ElMessage.error(r.message || '同步失败')
    }
  } catch (e) {
    ElMessage.error((e && e.message) || '同步失败')
  } finally {
    loading.value = false
  }
}
</script>