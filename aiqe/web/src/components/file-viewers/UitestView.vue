<template>
  <div class="uitest-view" :class="{ 'is-light': isLight }">
    <div class="ut-toolbar">
      <span class="toolbar-info">
        <el-icon><Document /></el-icon>
        <span>UI 用例 · 共 {{ cases.length }} 个用例</span>
        <el-tag size="small" effect="plain" type="warning">convert: uitest</el-tag>
      </span>
      <div class="toolbar-actions">
        <SyncToAutomationButton
          :md-path="path"
          source-type="uitest"
          :case-data="selectedCase"
        />
        <el-button size="small" :icon="Plus" @click="addCase">新增用例</el-button>
        <el-button type="primary" size="small" :icon="Check" :loading="saving" @click="onSave">
          保存到磁盘
        </el-button>
      </div>
    </div>

    <div class="ut-body">
      <aside class="ut-left">
        <div class="left-search">
          <el-input v-model="keyword" placeholder="搜索用例..." size="small" clearable>
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
        </div>
        <ul class="case-list">
          <li
            v-for="(c, idx) in filteredCases"
            :key="c.idx + '-' + c.title"
            :class="{ active: selectedIdx === idx }"
            @click="selectedIdx = idx"
          >
            <span class="case-title">{{ c.title }}</span>
            <span class="case-idx">{{ c.no || '#' + (c.idx + 1).toString().padStart(3, '0') }}</span>
            <SyncToAutomationButton
              class="row-sync"
              :md-path="path"
              source-type="uitest"
              :case-data="c"
              :icon-only="true"
              type="warning"
            />
          </li>
          <el-empty v-if="!filteredCases.length" description="无匹配用例" :image-size="60" />
        </ul>
      </aside>

      <main class="ut-right">
        <div v-if="!selectedCase" class="placeholder">
          <el-empty description="从左侧选择一个 UI 用例查看详情" />
        </div>
        <div v-else class="case-detail">
          <h2 class="detail-title">
            <el-icon><Document /></el-icon>
            <span>{{ selectedCase.title }}</span>
            <el-tooltip content="删除用例" placement="top">
              <el-button class="del-case" size="small" link type="danger" :icon="Delete" @click="delCase" />
            </el-tooltip>
          </h2>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">用例信息</h3>
            </div>
            <div class="card-body">
              <div class="form-row" v-for="(r, i) in (selectedCase.info?.rows || [])" :key="i">
                <label class="form-label">{{ r[0] }}</label>
                <div class="form-content">
                  <span v-if="r[0] === '用例编号'" class="form-readonly mono">{{ r[1] || '待生成' }}</span>
                  <el-select
                    v-else-if="r[0] === '优先级'"
                    :model-value="r[1]"
                    class="prio-select"
                    @update:model-value="v => setInfoCell(selectedCase.info, i, v)"
                  >
                    <el-option v-for="p in ['P0', 'P1', 'P2', 'P3']" :key="p" :label="p" :value="p" />
                  </el-select>
                  <el-input
                    v-else
                    :model-value="r[1]"
                    @update:model-value="v => setInfoCell(selectedCase.info, i, v)"
                  />
                </div>
              </div>
              <div v-if="!selectedCase.info?.rows?.length" class="empty-hint">暂无用例信息</div>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">测试步骤</h3>
              <el-button size="small" link type="primary" :icon="Plus" @click="addStep">添加步骤</el-button>
            </div>
            <div class="card-body">
              <ol class="edit-list">
                <li v-for="(s, i) in selectedCase.steps" :key="i" class="edit-row">
                  <span class="row-no">{{ i + 1 }}.</span>
                  <el-input
                    v-model="s.text"
                    type="textarea"
                    :autosize="{ minRows: 1, maxRows: 4 }"
                    placeholder="步骤描述"
                  />
                  <el-button size="small" type="danger" link :icon="Delete" @click="removeStep(i)" />
                </li>
                <li v-if="!selectedCase.steps || !selectedCase.steps.length" class="empty-hint">
                  暂无步骤，点击右上角「添加步骤」
                </li>
              </ol>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">预期结果</h3>
              <el-button size="small" link type="primary" :icon="Plus" @click="addExpected">添加预期</el-button>
            </div>
            <div class="card-body">
              <ul class="edit-list">
                <li v-for="(e, i) in selectedCase.expected" :key="i" class="edit-row">
                  <span class="row-no dot">·</span>
                  <el-input
                    v-model="e.text"
                    type="textarea"
                    :autosize="{ minRows: 1, maxRows: 4 }"
                    placeholder="预期结果描述"
                  />
                  <el-button size="small" type="danger" link :icon="Delete" @click="removeExpected(i)" />
                </li>
                <li v-if="!selectedCase.expected || !selectedCase.expected.length" class="empty-hint">
                  暂无预期结果，点击右上角「添加预期」
                </li>
              </ul>
            </div>
          </section>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, defineProps, defineEmits, defineExpose } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Document, Check, Search, Plus, Delete } from '@element-plus/icons-vue'
import { useThemeStore } from '../../stores/theme.js'
import { parseUitest, serializeUitest } from '../../utils/mdSections.js'
import SyncToAutomationButton from '../../modules/manual-testcase-sync/components/SyncToAutomationButton.vue'

const props = defineProps({
  path: { type: String, required: true },
  content: { type: String, default: '' },
})
const emit = defineEmits(['save'])

const theme = useThemeStore()
const isLight = computed(() => theme.mode === 'light')

const cases = ref([])
const keyword = ref('')
const selectedIdx = ref(0)
const saving = ref(false)

const filteredCases = computed(() => {
  if (!keyword.value) return cases.value
  const k = keyword.value.toLowerCase()
  return cases.value.filter(c => (c.title || '').toLowerCase().includes(k))
})

const selectedCase = computed(() => filteredCases.value[selectedIdx.value] || null)

// === 编辑支持 ===
// 用例编号为只读展示（由文档解析得到，不支持手动编辑）

/** 编辑用例信息表第 idx 行的内容列 */
function setInfoCell(tbl, idx, val) {
  if (!tbl?.rows || !tbl.rows[idx]) return
  tbl.rows[idx][1] = val
}

function addStep() {
  const c = selectedCase.value
  if (!c) return
  if (!Array.isArray(c.steps)) c.steps = []
  c.steps.push({ text: '' })
}
function removeStep(i) {
  selectedCase.value?.steps?.splice(i, 1)
}
function addExpected() {
  const c = selectedCase.value
  if (!c) return
  if (!Array.isArray(c.expected)) c.expected = []
  c.expected.push({ text: '' })
}
function removeExpected(i) {
  selectedCase.value?.expected?.splice(i, 1)
}

/** 新增用例：追加到列表末尾并选中 */
function addCase() {
  const c = {
    title: '新用例',
    info: {
      header: ['字段', '内容'],
      rows: [['用例编号', ''], ['测试标题', '新用例'], ['前置条件', ''], ['优先级', 'P1']],
    },
    steps: [{ text: '' }],
    expected: [{ text: '' }],
  }
  cases.value.push(c)
  keyword.value = ''
  selectedIdx.value = cases.value.length - 1
}

/** 删除当前用例（确认后从列表移除，保存时写回文件） */
async function delCase() {
  const c = selectedCase.value
  if (!c) return
  try {
    await ElMessageBox.confirm(`确定删除用例「${c.title}」？删除后需点击「保存到磁盘」写回文件。`, '删除用例', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  const gi = cases.value.indexOf(c)
  if (gi >= 0) cases.value.splice(gi, 1)
  if (selectedIdx.value >= cases.value.length) selectedIdx.value = Math.max(0, cases.value.length - 1)
  ElMessage.success('用例已删除，点击「保存到磁盘」写回文件')
}

function sync() {
  cases.value = parseUitest(props.content || '')
  if (selectedIdx.value >= cases.value.length) selectedIdx.value = 0
}

onMounted(sync)
watch(() => props.content, sync)

async function onSave() {
  saving.value = true
  try {
    const md = serializeUitest(cases.value)
    await emit('save', { path: props.path, content: md })
  } finally {
    saving.value = false
  }
}

defineExpose({ save: onSave })
</script>

<style scoped>
.uitest-view {
  display: flex; flex-direction: column;
  height: 100%; min-height: 0;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  overflow: hidden;
  background: var(--bg-surface);
}
.ut-toolbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border);
  background: rgba(2, 6, 23, 0.5);
  flex-shrink: 0;
}
.uitest-view.is-light .ut-toolbar { background: rgba(248, 250, 252, 0.7); }
.toolbar-info { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--color-text-3); }
.toolbar-actions { display: flex; align-items: center; gap: 8px; }

.ut-body { flex: 1; min-height: 0; display: flex; overflow: hidden; }
.ut-left {
  width: 280px; flex-shrink: 0;
  border-right: 1px solid var(--color-border);
  display: flex; flex-direction: column;
  overflow: hidden;
}
.left-search { padding: 10px 12px; border-bottom: 1px solid var(--color-border); }
.case-list { list-style: none; margin: 0; padding: 4px 0; overflow: auto; flex: 1; }
.case-list li {
  padding: 12px 14px;
  cursor: pointer;
  border-bottom: 1px solid rgba(148, 163, 184, 0.08);
  border-left: 3px solid transparent;
  display: flex; flex-direction: column; gap: 4px;
  position: relative;
  transition: var(--transition);
}
.case-list li:hover { background: rgba(148, 163, 184, 0.06); }
.case-list li.active {
  background: color-mix(in srgb, var(--color-primary) 12%, transparent) !important;
  border-left-color: var(--color-primary);
}
.uitest-view.is-light .case-list li.active {
  background: color-mix(in srgb, var(--color-primary) 8%, #ffffff) !important;
}
.case-list li.active .case-title { color: var(--color-primary); }
.case-title {
  font-size: 13.5px; font-weight: 500; color: var(--color-text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  padding-right: 56px;
}
.case-idx {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--color-text-3);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
/* 悬停才显示的同步操作图标（与 apitest 一致） */
.row-sync {
  position: absolute;
  right: 12px; top: 50%;
  transform: translateY(-50%);
  padding: 4px !important;
  opacity: 0;
  transition: opacity 0.2s;
}
.case-list li:hover .row-sync { opacity: 1; }

.ut-right { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; }
.placeholder { flex: 1; display: flex; align-items: center; justify-content: center; }
.case-detail { flex: 1; min-height: 0; overflow: auto; padding: 14px 18px; }
.detail-title {
  display: flex; align-items: center; gap: 8px;
  font-size: 16px; font-weight: 600;
  color: var(--color-text);
  margin: 0 0 14px;
}
/* 删除用例图标：靠右、悬停浅红圆底 */
.del-case {
  margin-left: auto;
  width: 24px !important;
  height: 24px !important;
  padding: 0 !important;
  border-radius: 50% !important;
}
.del-case:hover,
.del-case:focus {
  background: rgba(244, 63, 94, 0.12) !important;
  border-radius: 50% !important;
}
/* 卡片：头部带蓝色竖条 + 底部边框分隔（与 apitest 一致） */
.card {
  background: rgba(148, 163, 184, 0.04);
  border: 1px solid var(--color-border);
  border-radius: 8px;
  margin-bottom: 16px;
  overflow: hidden;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
}
.uitest-view.is-light .card { background: #ffffff; }
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border);
}
.card-head .card-title { margin: 0; }
/* 添加步骤/添加预期按钮：纯文字 + 加号，无背景、无光晕 */
.card-head :deep(.el-button.is-link.el-button--primary) {
  padding: 8px 12px;
  background: transparent !important;
  box-shadow: none !important;
}
.card-head :deep(.el-button.is-link.el-button--primary:hover) {
  background: transparent !important;
  box-shadow: none !important;
  opacity: 0.8;
}
.card-body { padding: 16px 20px; }
.card-title {
  margin: 0;
  font-size: 14px; font-weight: 600;
  color: var(--color-text);
  display: flex; align-items: center; gap: 8px;
}
/* 蓝色竖条装饰（与 apitest 一致） */
.card-title::before {
  content: "";
  width: 4px; height: 14px;
  background: var(--color-primary);
  border-radius: 2px;
  flex-shrink: 0;
}

/* 表单布局（与 apitest 一致） */
.form-row { display: flex; align-items: flex-start; margin-bottom: 14px; }
.form-row:last-child { margin-bottom: 0; }
.form-label {
  width: 90px;
  text-align: right;
  padding-right: 14px;
  padding-top: 7px;
  color: var(--color-text-3);
  font-size: 13px;
  flex-shrink: 0;
}
.form-content { flex: 1; max-width: 560px; }
/* 只读字段：灰底、无边框 */
.form-readonly {
  display: block;
  padding: 6px 10px;
  background: rgba(148, 163, 184, 0.08);
  color: var(--color-text-3);
  border-radius: 4px;
  font-size: 12.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.uitest-view.is-light .form-readonly { background: var(--bg-page, #f5f7fa); }
.prio-select { max-width: 200px; width: 100%; }
.edit-list {
  list-style: none;
  margin: 0; padding: 0;
  display: flex; flex-direction: column; gap: 8px;
}
.edit-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.row-no {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--color-primary);
  min-width: 22px;
  text-align: right;
  line-height: 24px;
  flex-shrink: 0;
}
.row-no.dot { min-width: 14px; }
.empty-hint {
  font-size: 12px;
  color: var(--color-text-4);
  padding: 4px 0;
}
</style>