<template>
  <main class="requirements">
    <header class="toolbar">
      <div>
        <h1>需求列表 <small>{{ project.currentName }}</small></h1>
        <p>记录需求和验收标准，在左侧按 菜单 / 模块 / 功能 维护需求目录，选中一条需求开始测试设计。</p>
      </div>
      <el-button :icon="Download" @click="template">下载模板</el-button>
      <el-button :icon="Upload" :disabled="loading || saving" @click="openImport">导入文件</el-button>
      <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
      <el-button type="primary" :icon="Plus" @click="edit()">新建需求</el-button>
    </header>
    <div class="filters">
      <el-input v-model="query" placeholder="搜索编号、标题、正文或目录" clearable :prefix-icon="Search" />
      <span>共 {{ rows.length }} 条</span>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-alert v-if="invalid.length" :title="'以下需求文件无法加载，请在工作空间检查：' + invalid.join('、')" type="warning" :closable="false" />
    <section class="columns" v-loading="loading">
      <el-empty v-if="!rows.length && !loading" class="empty" :description="error ? '请刷新重试' : query ? '没有匹配的需求' : '还没有需求，先记录一条业务场景'">
        <el-button v-if="query" @click="query = ''">清空搜索</el-button>
        <el-button v-else-if="!error" type="primary" plain @click="edit()">新建第一条需求</el-button>
      </el-empty>
      <template v-if="rows.length || loading">
        <aside class="tree">
          <div class="tree-head">
            <b>需求目录</b>
            <el-button text size="small" :icon="Plus" :disabled="!project.canWrite || !canAddInScope" :title="addTip" @click="addInScope">{{ addLabel }}</el-button>
          </div>
          <button class="tnode root" :class="{ active: scope === 'all' }" @click="scope = 'all'">
            <el-icon class="folder"><FolderOpened v-if="scope === 'all'" /><Folder v-else /></el-icon>
            <span class="tlabel">全部需求</span>
            <small>{{ rows.length }}</small>
          </button>
          <button v-for="n in flatTree" :key="n.id" class="tnode" :class="{ active: scope === n.id }"
            :style="{ paddingLeft: 8 + n.depth * 16 + 'px' }" @click="scope = n.id">
            <span class="twist" role="button" :aria-label="n.open ? '收起' : '展开'"
              @click.stop="n.hasChildren && toggle(n.id)">
              <el-icon v-if="n.hasChildren"><ArrowDown v-if="n.open" /><ArrowRight v-else /></el-icon>
            </span>
            <el-icon class="folder"><FolderOpened v-if="n.open && n.hasChildren" /><Folder v-else /></el-icon>
            <span class="tlabel">{{ n.name }}</span>
            <small>{{ n.count }}</small>
            <span class="tools" @click.stop>
              <el-dropdown trigger="click" @command="c => nodeCmd(c, n)">
                <el-button text size="small" :icon="MoreFilled" :disabled="!project.canWrite" />
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item v-if="n.depth < 2" command="add">新增{{ n.depth === 0 ? '模块' : '功能' }}</el-dropdown-item>
                    <el-dropdown-item command="rename">重命名</el-dropdown-item>
                    <el-dropdown-item command="remove" divided>删除</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </span>
          </button>
          <button class="tnode" :class="{ active: scope === 'none' }" @click="scope = 'none'">
            <span class="twist"></span>
            <el-icon class="folder"><Folder /></el-icon>
            <span class="tlabel">未归类</span>
            <small>{{ unassigned.length }}</small>
          </button>
        </aside>
        <aside class="listpane">
          <el-empty v-if="!scoped.length" :image-size="60" description="该目录下还没有需求" />
          <div v-for="item in scoped" :key="item.id" class="row" :class="{ active: active && active.id === item.id }"
            role="button" tabindex="0" @click="selected = item.id" @keydown.enter="selected = item.id">
            <div class="rowmain">
              <strong><em :class="item.priority">{{ item.priority }}</em>{{ item.title }}</strong>
            </div>
          </div>
        </aside>
        <article v-if="active">
          <div class="detail-head">
            <h2>{{ active.title }}</h2>
            <div class="actions">
              <el-button :icon="DocumentChecked" @click="goReview">AI 需求评审</el-button>
              <el-button type="primary" :icon="MagicStick" @click="openDesign">AI 测试设计</el-button>
              <el-button :icon="Edit" @click="edit(active)">编辑</el-button>
            </div>
          </div>
          <h3>需求描述</h3>
          <p>{{ active.description || '尚未填写描述' }}</p>
          <h3>验收标准</h3>
          <p>{{ active.acceptance || '尚未填写验收标准' }}</p>
          <template v-if="active.files?.length">
            <h3>原型图与附件</h3>
            <Attachments :key="active.id" :files="active.files" :pid="projectId" />
          </template>
        </article>
        <section v-else class="empty-detail">
          <el-icon :size="30"><FolderOpened /></el-icon>
          <p>在左侧选择目录和需求，查看详情与预览。</p>
        </section>
      </template>
    </section>
    <el-dialog v-model="open" :title="(editing ? '编辑需求' : '新建需求') + ' · ' + project.currentName" width="min(640px, 94vw)" top="6vh" :close-on-click-modal="false" destroy-on-close>
      <el-form label-position="top" @submit.prevent="save">
        <el-form-item label="需求标题" required><el-input v-model="form.title" maxlength="160" placeholder="例如：按车牌查询车辆档案" /></el-form-item>
        <el-form-item label="优先级">
          <el-select v-model="form.priority"><el-option v-for="p in priorities" :key="p" :value="p" :label="p" /></el-select>
        </el-form-item>
        <el-form-item label="所属需求目录">
          <el-cascader v-model="form.nodeId" class="full" :options="cascaderOptions" :show-all-levels="true" filterable clearable
            :props="{ value: 'value', label: 'label', children: 'children', checkStrictly: true, emitPath: false }"
            placeholder="选择 菜单 / 模块 / 功能（至少选到菜单，可留空）" />
        </el-form-item>
        <el-form-item label="需求描述"><el-input v-model="form.description" type="textarea" :rows="5" maxlength="30000" placeholder="说明使用场景、业务规则和限制条件" /></el-form-item>
        <el-form-item label="验收标准"><el-input v-model="form.acceptance" type="textarea" :rows="4" maxlength="16000" placeholder="逐条描述操作和预期结果" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="open = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!String(form.title || '').trim()" @click="save">保存需求</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="importOpen" title="导入需求" width="min(660px,94vw)" top="6vh" destroy-on-close :close-on-click-modal="false">
      <p class="import-tip">
        在需求 Excel 的「需求文件名」列填写这条需求对应的原型图文件名（多张用分号分隔，如
        <code>登录页.png;列表页.png</code>），再在下方上传同名文件；「验收标准」列可选。每次最多 100 条。
      </p>
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="需求文件（.xlsx）" required>
          <el-upload v-model:file-list="sheetFiles" class="sheet-uploader" drag :auto-upload="false" :limit="1"
            accept=".xlsx" :on-change="pickSheet" :on-remove="clearSheet">
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">把需求 Excel 拖到此处，或<em>点击选择文件</em></div>
            <template #tip><div class="el-upload__tip">仅支持 .xlsx，一次一个文件</div></template>
          </el-upload>
        </el-form-item>
        <el-form-item label="原型图（可选）">
          <el-upload v-model:file-list="prototypes" multiple :auto-upload="false" list-type="picture" accept=".png,.jpg,.jpeg,.webp" :on-change="checkProtoImage">
            <el-button type="primary" plain :icon="Picture">上传原型图</el-button>
            <template #tip><p>PNG、JPG 或 WebP。每张不超过 4 MB，文件名需与「需求文件名」列一致。</p></template>
          </el-upload>
        </el-form-item>
        <el-form-item label="需求目录（可选）">
          <el-cascader v-model="importNodeId" class="full" :options="cascaderOptions" :show-all-levels="true" filterable clearable
            :props="cascadeProps" placeholder="导入的需求统一放到该目录（可留空）" />
        </el-form-item>
      </el-form>
      <el-alert v-if="importError" type="error" :title="importError" :closable="false" />
      <template #footer>
        <el-button @click="importOpen=false" :disabled="importing">取消</el-button>
        <el-button type="primary" :disabled="!sheet" :loading="importing" @click="submitImport">导入到需求列表</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="designOpen" title="AI 测试设计" width="min(880px,94vw)" top="5vh" destroy-on-close :close-on-click-modal="false">
      <div v-if="designReq" class="design-req">
        <b>{{ designReq.title }}</b>
        <small v-if="designReq.acceptance">验收标准：{{ designReq.acceptance }}</small>
      </div>
      <div v-if="designRunning" class="design-status">
        <el-icon class="is-loading"><Loading /></el-icon>
        <span>{{ designStatus || '正在生成测试用例' }}</span>
        <small>{{ designElapsed }} 秒</small>
      </div>
      <el-alert v-if="designError" type="error" :title="designError" :closable="false" />
      <p v-if="designResult?.summary" class="design-summary">{{ designResult.summary }}</p>
      <div v-if="designCases.length" class="design-list">
        <div class="design-toolbar">
          <el-checkbox :model-value="designAll" :indeterminate="designSome" @change="toggleDesignAll">全选（已选 {{ designPicked.length }} / {{ designCases.length }} 条）</el-checkbox>
        </div>
        <div v-for="(c, i) in designCases" :key="i" class="design-case">
          <el-checkbox :model-value="designPicked.includes(i)" @change="v => toggleDesignPick(i, v)" />
          <div class="design-case-body">
            <div class="design-case-title"><el-tag size="small" effect="plain">{{ c.priority || 'P1' }}</el-tag><b>{{ c.title }}</b></div>
            <p v-if="c.precondition"><span class="lbl">前置条件：</span>{{ c.precondition }}</p>
            <p v-if="c.steps"><span class="lbl">测试步骤：</span>{{ c.steps }}</p>
            <p v-if="c.expected"><span class="lbl">预期结果：</span>{{ c.expected }}</p>
          </div>
        </div>
      </div>
      <el-empty v-else-if="!designRunning && !designError" :image-size="60" description="点击下方「重新设计」生成测试用例" />
      <div v-if="designCases.length" class="design-save">
        <el-cascader v-model="designNodeId" style="width:280px" :options="caseCascader" :show-all-levels="true" filterable clearable
          :props="cascadeProps" placeholder="用例目录（可留空）" />
        <el-checkbox v-model="designLinkReq">关联当前需求</el-checkbox>
        <small>勾选的用例保存到用例管理</small>
      </div>
      <template #footer>
        <el-button @click="designOpen = false" :disabled="designSaving">关闭</el-button>
        <el-button @click="runDesign" :disabled="designRunning || designSaving">重新设计</el-button>
        <el-button type="primary" :loading="designSaving" :disabled="designRunning || !designPicked.length" @click="saveDesignCases">保存到用例管理</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<script setup>
import { computed, ref, onActivated, onMounted } from 'vue'
import Attachments from '../Attachments.vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search, MagicStick, Edit, Folder, FolderOpened, ArrowRight, ArrowDown, MoreFilled, Loading, Download, Upload, UploadFilled, Picture, DocumentChecked } from '@element-plus/icons-vue'
import { requirementApi, caseTreeApi, designCases as generateCases } from '../../../api/requirement.js'
import { reviews, download } from '../api'
import { casesFor } from '../../../api/caseCenter.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'

const project = useCurrentProjectStore()
const router = useRouter()
const projectId = project.currentProjectId
const cascadeProps = { value: 'value', label: 'label', children: 'children', checkStrictly: true, emitPath: false }
const priorities = ['P0', 'P1', 'P2', 'P3']
const items = ref([]), invalid = ref([]), treeNodes = ref([])
const selected = ref(useRoute().query.requirement || '')
const scope = ref('all'), closed = ref({})
const query = ref(''), error = ref('')
const loading = ref(false), saving = ref(false), open = ref(false)
const editing = ref(null), form = ref({})
const rows = computed(() => items.value.filter(x =>
  [x.title, x.id, x.description, x.acceptance, x.menu, x.module, x.feature]
    .some(s => (s || '').toLowerCase().includes(query.value.trim().toLowerCase()))
))
const searching = computed(() => !!query.value.trim())
const nodeMap = computed(() => new Map(treeNodes.value.map(n => [n.id, n])))
const tree = computed(() => {
  const byId = new Map()
  for (const n of treeNodes.value) {
    byId.set(n.id, { id: n.id, parentId: n.parentId || '', name: n.name, children: [], count: 0 })
  }
  const roots = []
  for (const n of byId.values()) {
    const parent = byId.get(n.parentId)
    if (parent) parent.children.push(n)
    else roots.push(n)
  }
  for (const item of rows.value) {
    let cur = byId.get(item.nodeId)
    while (cur) { cur.count++; cur = byId.get(cur.parentId) }
  }
  return roots
})
const flatTree = computed(() => {
  const out = []
  const walk = (nodes, depth) => {
    for (const n of nodes) {
      const open = closed.value[n.id] !== true
      out.push({ id: n.id, name: n.name, depth, count: n.count, hasChildren: n.children.length > 0, open })
      if (open) walk(n.children, depth + 1)
    }
  }
  walk(tree.value, 0)
  return out
})
const cascaderOptions = computed(() => {
  const build = nodes => nodes.map(n => ({ value: n.id, label: n.name, children: n.children.length ? build(n.children) : undefined }))
  return build(tree.value)
})
const unassigned = computed(() => rows.value.filter(x => !nodeMap.value.has(x.nodeId)))
const scoped = computed(() => {
  if (searching.value || scope.value === 'all') return rows.value
  if (scope.value === 'none') return unassigned.value
  const ids = new Set([scope.value])
  let grew = true
  while (grew) {
    grew = false
    for (const n of treeNodes.value) {
      if (!ids.has(n.id) && ids.has(n.parentId || '')) { ids.add(n.id); grew = true }
    }
  }
  return rows.value.filter(x => ids.has(x.nodeId))
})
const active = computed(() => scoped.value.find(x => x.id === selected.value) || scoped.value[0])
function toggle(id) { closed.value = { ...closed.value, [id]: closed.value[id] !== true } }
let request = 0

async function load() {
  const seq = ++request
  loading.value = true
  error.value = ''
  try {
    const [r, t] = await Promise.all([requirementApi.list(projectId), requirementApi.tree(projectId)])
    if (seq !== request) return
    if (!r.ok) throw new Error(r.message)
    items.value = r.data.items
    invalid.value = r.data.invalidFiles
    if (t && t.ok) treeNodes.value = t.data.nodes
  } catch (e) {
    if (seq === request) error.value = e.message || '加载需求失败'
  } finally {
    if (seq === request) loading.value = false
  }
}

const levelName = depth => ['菜单', '模块', '功能'][depth] || '子目录'
const scopeNode = computed(() => nodeMap.value.get(scope.value) || null)
function depthOf(node) {
  let depth = 0, cur = node
  const seen = new Set()
  while (cur && !seen.has(cur.id) && depth < 5) { seen.add(cur.id); depth++; cur = nodeMap.value.get(cur.parentId) }
  return depth
}
const canAddInScope = computed(() => !scopeNode.value || depthOf(scopeNode.value) < 3)
const addLabel = computed(() => {
  const node = scopeNode.value
  if (!node) return '新增菜单'
  return depthOf(node) >= 3 ? '已到三级' : '新增' + levelName(depthOf(node))
})
const addTip = computed(() => {
  const node = scopeNode.value
  if (!node) return '新增一级菜单'
  return depthOf(node) >= 3 ? '目录最多三级' : '在「' + node.name + '」下新增'
})
function addInScope() {
  const node = scopeNode.value
  if (!node) return addNode(0)
  const depth = depthOf(node)
  if (depth < 3) return addNode(depth, node.id)
}
async function addNode(depth, parentId = '') {
  if (!project.canWrite) return
  const label = levelName(depth)
  let value
  try {
    ({ value } = await ElMessageBox.prompt('请输入' + label + '名称', '新增' + label, {
      confirmButtonText: '创建', cancelButtonText: '取消', inputPlaceholder: '例如 车辆管理',
      inputValidator: v => (v && v.trim() ? true : '请输入名称'),
    }))
  } catch { return }
  try {
    const r = await requirementApi.addNode(projectId, { parentId, name: value.trim() })
    if (!r.ok) throw new Error(r.message)
    treeNodes.value = r.data.nodes
    if (parentId) closed.value = { ...closed.value, [parentId]: false }
    if (r.data.node) scope.value = r.data.node.id
    ElMessage.success(label + '已创建')
  } catch (e) { ElMessage.error(e.message || '创建失败') }
}
async function renameNode(node) {
  if (!project.canWrite) return
  let value
  try {
    ({ value } = await ElMessageBox.prompt('修改' + levelName(node.depth) + '名称', '重命名', {
      inputValue: node.name, confirmButtonText: '保存', cancelButtonText: '取消',
      inputValidator: v => (v && v.trim() ? true : '请输入名称'),
    }))
  } catch { return }
  try {
    const r = await requirementApi.renameNode(projectId, node.id, value.trim())
    if (!r.ok) throw new Error(r.message)
    treeNodes.value = r.data.nodes
    ElMessage.success('已重命名')
  } catch (e) { ElMessage.error(e.message || '重命名失败') }
}
async function removeNode(node) {
  if (!project.canWrite) return
  try {
    await ElMessageBox.confirm('确定删除' + levelName(node.depth) + '「' + node.name + '」？目录下有子目录或需求时不能删除。', '删除目录', {
      confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning',
    })
  } catch { return }
  try {
    const r = await requirementApi.removeNode(projectId, node.id)
    if (!r.ok) throw new Error(r.message)
    treeNodes.value = r.data.nodes
    if (scope.value === node.id) scope.value = 'all'
    ElMessage.success('目录已删除')
  } catch (e) { ElMessage.error(e.message || '删除失败') }
}
function nodeCmd(cmd, node) {
  if (cmd === 'add') addNode(node.depth + 1, node.id)
  if (cmd === 'rename') renameNode(node)
  if (cmd === 'remove') removeNode(node)
}

function edit(row) {
  editing.value = row
  const base = row || { title: '', description: '', acceptance: '', priority: 'P1',
    nodeId: nodeMap.value.has(scope.value) ? scope.value : '' }
  form.value = fields(base)
  open.value = true
}

function fields({ title, description, acceptance, priority, files, nodeId }) {
  return { title, description, acceptance, priority, files, nodeId: nodeId || '' }
}

function save() {
  if (form.value.title.trim()) persist(editing.value, fields(form.value))
}

async function persist(row, data) {
  if (saving.value || projectId !== project.currentProjectId) return
  saving.value = true
  try {
    const r = row ? await requirementApi.update(projectId, row.id, { ...data, version: row.version, status: row.status || 'draft' })
      : await requirementApi.create(projectId, data)
    if (project.currentProjectId !== projectId) return
    if (!r.ok) throw new Error(r.message)
    // 保存期间可能仍有初始列表请求在途，旧响应不能覆盖刚保存的数据。
    request++
    open.value = false
    query.value = ''
    selected.value = r.data.id
    loading.value = false
    items.value = [r.data, ...items.value.filter(item => item.id !== r.data.id)]
    ElMessage.success('需求已保存')
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally { saving.value = false }
}

let designController, designTick
const designOpen = ref(false), designReq = ref(null), designRunning = ref(false), designSaving = ref(false)
const designStatus = ref(''), designElapsed = ref(0), designError = ref(''), designResult = ref(null)
const designPicked = ref([]), designNodeId = ref(''), caseNodes = ref([]), designLinkReq = ref(true)
const designCases = computed(() => designResult.value?.cases || [])
const designAll = computed(() => designCases.value.length > 0 && designPicked.value.length === designCases.value.length)
const designSome = computed(() => designPicked.value.length > 0 && !designAll.value)
const caseCascader = computed(() => buildCascade(caseNodes.value))
function buildCascade(nodes) {
  const map = new Map(nodes.map(n => [n.id, { value: n.id, label: n.name, children: [] }]))
  const roots = []
  for (const n of nodes) {
    const node = map.get(n.id), parent = map.get(n.parentId || '')
    if (parent) parent.children.push(node); else roots.push(node)
  }
  const prune = list => list.forEach(n => { if (n.children.length) prune(n.children); else delete n.children })
  prune(roots)
  return roots
}
async function openDesign() {
  if (!active.value) return
  designReq.value = active.value
  designNodeId.value = ''
  designLinkReq.value = true
  designOpen.value = true
  caseTreeApi(projectId).list().then(r => { if (r.ok) caseNodes.value = r.data.nodes }).catch(() => {})
  runDesign()
}
async function runDesign() {
  if (designRunning.value || !designReq.value) return
  designRunning.value = true
  designError.value = ''
  designResult.value = null
  designPicked.value = []
  designStatus.value = '正在连接模型'
  designElapsed.value = 0
  const started = Date.now()
  designTick = setInterval(() => { designElapsed.value = Math.floor((Date.now() - started) / 1000) }, 1000)
  designController = new AbortController()
  try {
    const res = await generateCases(projectId, designReq.value.id, { modelId: '' }, ev => {
      if (ev.type === 'status') designStatus.value = ev.message
      if (ev.type === 'preview') {
        designResult.value = ev.data
        designPicked.value = (ev.data.cases || []).map((_, i) => i)
      }
    }, designController.signal)
    designResult.value = res
    designPicked.value = (res.cases || []).map((_, i) => i)
  } catch (e) {
    if (e.name !== 'AbortError') designError.value = e.message || 'AI 测试设计失败，请重试'
  } finally {
    clearInterval(designTick)
    designController = null
    designRunning.value = false
  }
}
function toggleDesignPick(i, v) {
  designPicked.value = v ? [...new Set([...designPicked.value, i])] : designPicked.value.filter(x => x !== i)
}
function toggleDesignAll(v) {
  designPicked.value = v ? designCases.value.map((_, i) => i) : []
}
async function saveDesignCases() {
  if (designSaving.value || !designPicked.value.length || !designReq.value) return
  designSaving.value = true
  try {
    const api = casesFor(projectId, 'manual')
    const picked = designPicked.value.map(i => designCases.value[i]).filter(Boolean)
    for (const c of picked) {
      const r = await api.save('', {
        title: c.title, priority: c.priority || 'P1', precondition: c.precondition || '',
        steps: c.steps, expected: c.expected, requirement: designLinkReq.value ? designReq.value.id : '',
        nodeId: designNodeId.value || '', module: designNodeId.value ? '' : '未分类', revision: '',
      })
      if (!r.ok) throw new Error(r.message || '保存失败')
    }
    designOpen.value = false
    ElMessage.success('已保存 ' + picked.length + ' 条用例到用例管理')
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    designSaving.value = false
  }
}

const importOpen = ref(false), importing = ref(false), importError = ref('')
const sheet = ref(null), sheetFiles = ref([]), prototypes = ref([]), importNodeId = ref('')
function openImport() {
  sheet.value = null; sheetFiles.value = []; prototypes.value = []; importNodeId.value = ''; importError.value = ''
  importOpen.value = true
}
function pickSheet(file) {
  if (!/\.xlsx$/i.test(file.name || '')) {
    ElMessage.warning('请选择 .xlsx 文件')
    sheetFiles.value = []; sheet.value = null; return
  }
  sheet.value = file.raw
}
function clearSheet() { sheet.value = null }
function checkProtoImage(file, list) {
  if (file.status !== 'ready') return
  if (!/\.(png|jpe?g|webp)$/i.test(file.name || '') || !file.size || file.size > 4 * 1024 * 1024) {
    prototypes.value = list.filter(f => f.uid !== file.uid)
    ElMessage.error('请选择 4 MB 以内的 PNG、JPG 或 WebP 图片')
  }
}
async function template() {
  try { download(await reviews(projectId).blob(), '需求导入模板.xlsx') } catch (e) { ElMessage.error(e.message) }
}
async function submitImport() {
  if (importing.value || !sheet.value) return
  importing.value = true; importError.value = ''
  const data = new FormData()
  data.append('sheet', sheet.value)
  for (const f of prototypes.value) data.append('prototypes', f.raw)
  if (importNodeId.value) data.append('nodeId', importNodeId.value)
  try {
    const added = await reviews(projectId).import(data)
    importOpen.value = false
    ElMessage.success('已导入 ' + added.length + ' 条需求到需求列表')
    await load()
    if (added[0]) selected.value = added[0].id
  } catch (e) { importError.value = e.message || '导入失败' }
  finally { importing.value = false }
}
function goReview() {
  if (!active.value) return
  router.push({ path: '/requirement-review', query: { requirement: active.value.id } })
}

onMounted(load)
onActivated(() => {
  if (!loading.value && !saving.value && !open.value) load()
})
</script>

<style scoped>
.requirements { padding: 22px clamp(14px, 2.4vw, 34px); overflow: auto; gap: 16px; }
.toolbar, .filters, .actions, .meta, .path { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.toolbar > div { margin-right: auto; }
.toolbar .el-button, .actions .el-button { margin: 0; }
h1, h2 { color: var(--color-text); font-weight: 600; font-size: 22px; overflow-wrap: anywhere; }
small, .filters span, .meta, .toolbar p { font-size: 13px; color: var(--color-text-2); }
h1 small { margin-left: 10px; font-weight: 400; }
.toolbar p { margin-top: 6px; }
.detail-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 6px; }
.detail-head h2 { margin: 0; flex: 1; min-width: 0; }
.detail-head .actions { flex: none; }
.filters .el-input { width: min(310px,100%); }
.filters .el-select { width: 158px; }
.columns { display: grid; grid-template-columns: var(--library-columns); flex: 1; min-height: 360px; border-radius: var(--radius-lg); background: var(--bg-surface-2); border: 1px solid var(--color-border); overflow: hidden; }
.empty { grid-column: 1 / -1; }
aside, article { min-width: 0; overflow: auto; }
.tree { padding: 10px 6px; border-right: 1px solid var(--color-border); }
.tree-head { display: flex; align-items: center; justify-content: space-between; padding: 2px 6px 8px; }
.tree-head b { font-size: 14px; color: var(--color-text); }
.tnode { display: flex; align-items: center; gap: 6px; width: 100%; padding: 6px 8px; border: 0; border-radius: 6px; background: transparent; cursor: pointer; text-align: left; color: var(--color-text); font-size: 13px; }
.tnode:hover { background: var(--bg-hover); }
.tnode.active { background: var(--bg-hover); color: var(--color-text); font-weight: 600; box-shadow: inset 3px 0 var(--color-primary); }
.tnode .tlabel { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tnode small { color: var(--color-text-2); font-size: 12px; }
.tnode .twist { width: 16px; height: 16px; flex: none; display: grid; place-items: center; color: var(--color-text-2); font-size: 12px; }
.tnode .folder { color: var(--color-primary); font-size: 16px; flex: none; }
.tnode .tools { flex: none; display: none; }
.tnode:hover .tools, .tnode.active .tools { display: inline-flex; }
.listpane { padding: 10px; border-right: 1px solid var(--color-border); }
.row { display: flex; align-items: flex-start; gap: 8px; padding: 12px 10px; border-radius: var(--radius); width: 100%; text-align: left; color: var(--color-text); cursor: pointer; }
.row:hover, .row.active { background: var(--bg-hover); }
.row.active { box-shadow: inset 3px 0 var(--color-primary); }
.rowmain { flex: 1; min-width: 0; }
.row strong { display: flex; gap: 8px; margin-top: 8px; overflow-wrap: anywhere; }
.path { margin: 8px 0 0; font-size: 13px; color: var(--color-text-2); }
.prose { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.85; font-size: 14px; color: var(--color-text-2); }
em { color: var(--color-primary); font-style: normal; font-size: 13px; }
.P0, .P1 { color: var(--el-color-warning); }
article { padding: 24px; }
article h2 { margin: 16px 0; }
h3 { margin: 28px 0 8px; font-size: 15px; font-weight: 600; }
article p { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.85; font-size: 14px; color: var(--color-text-2); }
.links { margin:10px 0; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
.full { width: 100%; }
.import-tip { margin: 0 0 12px; font-size: 13px; line-height: 1.7; color: var(--color-text); }
.import-tip code { padding: 1px 5px; border-radius: 4px; background: var(--bg-hover); font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
.sheet-uploader { width: 100%; }
.sheet-uploader :deep(.el-upload-dragger) { padding: 20px 12px; border-radius: 10px; }
.design-req { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border-radius: 8px; background: var(--bg-hover); margin-bottom: 12px; }
.design-req b { font-size: 14px; color: var(--color-text); }
.design-status { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 8px; background: var(--bg-hover); color: var(--color-text); font-size: 13px; margin-bottom: 10px; }
.design-status small { margin-left: auto; }
.design-summary { margin: 8px 0 12px; font-size: 14px; color: var(--color-text); }
.design-list { max-height: 46vh; overflow: auto; border: 1px solid var(--color-border); border-radius: 8px; padding: 8px 12px; }
.design-toolbar { padding-bottom: 6px; border-bottom: 1px solid var(--color-border); margin-bottom: 6px; }
.design-case { display: flex; gap: 10px; align-items: flex-start; padding: 10px 0; border-bottom: 1px solid var(--color-border); }
.design-case:last-child { border-bottom: 0; }
.design-case-body { flex: 1; min-width: 0; }
.design-case-title { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.design-case-title b { color: var(--color-text); font-size: 14px; overflow-wrap: anywhere; }
.design-case-body p { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; color: var(--color-text-2); margin: 2px 0; }
.design-case-body .lbl { color: var(--color-text); font-weight: 600; }
.design-save { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
.empty-detail { display: grid; place-content: center; justify-items: center; gap: 8px; padding: 24px; color: var(--color-text-2); }
@media (min-width: 981px) and (max-width: 1100px) {
  .columns { grid-template-columns: 180px minmax(0,1fr); }
  article, .empty-detail { grid-column: 1 / -1; border-top: 1px solid var(--color-border); }
}
@media (max-width: 980px) { .columns { grid-template-columns: minmax(0,1fr); } .tree, .listpane { max-height: 220px; border-right: 0; border-bottom: 1px solid var(--color-border); } }
</style>
