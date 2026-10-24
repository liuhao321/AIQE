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
            <span class="case-idx">{{ c.no || '#' + (c.idx + 1).toString().padStart(3, '0') }}</span>
            <span class="case-title">{{ c.title }}</span>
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
          </h2>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">用例信息</h3>
              <div class="no-row">
                <span class="no-label">用例编号</span>
                <span class="no-value">{{ selectedCase.no || '待生成' }}</span>
              </div>
            </div>
            <el-table :data="renderTable(selectedCase.info)" border size="small">
              <el-table-column prop="k" label="字段" width="160" />
              <el-table-column label="内容">
                <template #default="{ row, $index }">
                  <span v-if="row.k === '用例编号'" class="cell-readonly">{{ row.v }}</span>
                  <el-input
                    v-else
                    :model-value="row.v"
                    size="small"
                    @update:model-value="v => setInfoCell(selectedCase.info, $index, v)"
                  />
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">测试步骤</h3>
              <el-button size="small" type="primary" plain :icon="Plus" @click="addStep">添加步骤</el-button>
            </div>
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
          </section>

          <section class="card">
            <div class="card-head">
              <h3 class="card-title">预期结果</h3>
              <el-button size="small" type="primary" plain :icon="Plus" @click="addExpected">添加预期</el-button>
            </div>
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
          </section>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, defineProps, defineEmits, defineExpose } from 'vue'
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

function renderTable(tbl) {
  if (!tbl) return []
  return (tbl.rows || []).map(row => ({ k: row[0] || '', v: row[1] || '' }))
}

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
  padding: 10px 12px;
  cursor: pointer;
  border-bottom: 1px solid rgba(148, 163, 184, 0.08);
  display: flex; flex-direction: column; gap: 4px;
  transition: var(--transition);
}
.case-list li:hover { background: rgba(0, 212, 255, 0.06); }
.case-list li.active {
  background: rgba(0, 212, 255, 0.15) !important;
  border-left: 3px solid var(--color-primary);
}
.case-idx {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--color-primary);
}
.case-title {
  font-size: 13px; color: var(--color-text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.ut-right { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; }
.placeholder { flex: 1; display: flex; align-items: center; justify-content: center; }
.case-detail { flex: 1; min-height: 0; overflow: auto; padding: 14px 18px; }
.detail-title {
  display: flex; align-items: center; gap: 8px;
  font-size: 16px; font-weight: 600;
  color: var(--color-text);
  margin: 0 0 14px;
}
.card {
  background: var(--bg-base, #020617);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  padding: 12px 14px;
  margin-bottom: 12px;
}
.uitest-view.is-light .card { background: #ffffff; }
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.card-head .card-title { margin: 0; }
.no-row { display: flex; align-items: center; gap: 8px; }
.no-label { font-size: 12px; color: var(--color-text-3); flex-shrink: 0; }
.no-value {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--color-text);
  padding: 2px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm, 4px);
  background: rgba(148, 163, 184, 0.08);
}
.cell-readonly {
  font-size: 13px;
  color: var(--color-text);
  padding: 4px 0;
  line-height: 1.5;
  display: inline-block;
}
.card-title {
  margin: 0 0 10px;
  font-size: 14px; font-weight: 600;
  color: var(--color-primary);
  border-left: 3px solid var(--color-primary);
  padding-left: 8px;
}
.card-head .card-title { border-left: none; padding-left: 0; }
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
.row-sync {
  align-self: flex-end;
  margin-top: 4px;
  padding: 0 4px !important;
  font-size: 12px;
}
</style>