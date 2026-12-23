<template>
  <main class="library">
    <header>
      <div class="lead">
        <h1>{{ title }} <small>{{ project.currentName }}</small></h1>
        <p>{{ manual ? '按需求组织用例、评审 AI 草稿并记录手工测试结果。' : '勾选用例生成计划，在测试计划中确认环境后执行。' }}</p>
      </div>
      <template v-if="manual">
        <el-button :icon="Download" @click="downloadTemplate">下载模板</el-button>
        <el-button :icon="Upload" :disabled="busy || saving" @click="openImport">导入文件</el-button>
      </template>
      <el-button v-if="kind==='api'" @click="router.push('/automation/api/recording')">接口录制</el-button>
      <el-button v-if="kind==='web'" @click="router.push('/automation/web/collection')">页面采集</el-button>
      <el-button v-if="kind==='app'" @click="router.push('/studio/devices')">设备管理</el-button>
      <el-button :icon="Refresh" :loading="busy" @click="load">刷新</el-button>
      <el-button type="primary" :icon="Plus" @click="edit()">新建用例</el-button>
    </header>
    <nav v-if="!manual">
      <el-button type="primary" plain :disabled="!picked.length || picked.length > 100" @click="openPlan">生成计划（{{ picked.length }}）</el-button>
      <el-button @click="router.push('/workspace/automation-flow-linear')">流程编排</el-button>
      <el-button @click="router.push('/workspace/automation-plan')">测试计划</el-button>
      <el-button @click="router.push('/workspace/automation-report')">测试报告</el-button>
      <el-button text @click="router.push('/function')">动态函数</el-button>
    </nav>
    <el-alert v-if="missing.length" type="warning" :closable="false" :title="'执行前需安装 ' + missing.join('、') + '，当前可以维护用例和生成计划。'" />
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <section v-if="!manual">
      <nav>
        <el-input v-model="search" placeholder="搜索标题或模块" clearable style="max-width:230px" />
        <el-select v-model="req" clearable filterable placeholder="全部需求" style="width:210px">
          <el-option v-for="r in requirements" :key="r.id" :label="r.title" :value="r.id"/>
        </el-select>
        <el-select v-model="priority" clearable placeholder="优先级" style="width:110px">
          <el-option v-for="p in priorities" :key="p" :value="p"/>
        </el-select>
        <small>共 {{ filtered.length }} 条</small>
      </nav>
      <el-table v-loading="busy" :data="filtered" @selection-change="picked=$event" stripe>
        <el-table-column v-if="!manual" type="selection" width="46"/>
        <el-table-column label="用例标题" min-width="225">
          <template #default="{row}">
            <el-button link type="primary" class="label" @click="edit(row)">{{ row.title }}</el-button>
            <p>{{ row.module }} <small v-if="!row.editable && !reviewing">· 外部文件</small></p>
          </template>
        </el-table-column>
        <el-table-column prop="priority" label="优先级" width="86"/>
        <el-table-column label="关联需求" min-width="144" show-overflow-tooltip>
          <template #default="{row}">{{ byId.get(row.requirement)?.title || row.requirement || '—' }}</template>
        </el-table-column>
        <el-table-column v-if="manual" label="状态" width="112">
          <template #default="{row}">
            <el-tag :type="reviewing ? stale(row) ? 'warning' : 'primary' : colors[row.result] || 'info'">
              {{ reviewing ? stale(row) ? '需求已变更' : '待评审' : results[row.result] || row.result }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-else label="执行目标" prop="target" min-width="174" show-overflow-tooltip/>
        <el-table-column label="操作" width="218" fixed="right">
          <template #default="{row}">
            <el-button type="primary" link @click="edit(row)">{{ reviewing ? '评审' : row.editable ? '编辑' : '查看 / 复制' }}</el-button>
            <el-button v-if="!reviewing&&project.canWrite" link type="primary" @click="toStudio(row)">{{manual?'验证':'编排'}}</el-button>
            <el-popconfirm v-if="reviewing" title="确认驳回这条建议？" @confirm="dismiss(row)">
              <template #reference><el-button link type="danger">驳回</el-button></template>
            </el-popconfirm>
            <el-dropdown v-else-if="manual" @command="k=>edit(row,k)">
              <el-button link type="primary">转自动化</el-button>
              <template #dropdown><el-dropdown-menu>
                <el-dropdown-item v-for="k in ['web','app','api']" :key="k" :command="k">{{ k.toUpperCase() }}</el-dropdown-item>
              </el-dropdown-menu></template>
            </el-dropdown>
          </template>
        </el-table-column>
        <template #empty>暂无匹配用例</template>
      </el-table>
    </section>
    <section v-else-if="reviewing" class="review-layout">
      <aside class="review-list">
        <div class="tl">待评审 <small>{{ drafts.length }}</small></div>
        <el-input v-model="search" placeholder="搜索标题或模块" clearable />
        <el-empty v-if="!filteredDrafts.length" :image-size="60" description="暂无待评审的用例" />
        <div v-for="row in filteredDrafts" :key="row.id" class="rv-entry" :class="{ active: activeDraft && activeDraft.id === row.id }"
          role="button" tabindex="0" @click="selectedDraft = row.id" @keydown.enter="selectedDraft = row.id">
          <span><b>{{ row.priority }}</b></span>
          <strong>{{ row.title }}</strong>
        </div>
      </aside>
      <section class="review-body" v-if="activeDraft">
        <div class="col-head">
          <b>用例内容</b>
          <div class="grow"></div>
          <el-button size="small" :icon="Edit" @click="edit(activeDraft)">编辑</el-button>
          <el-button size="small" type="primary" :loading="saving" :disabled="stale(activeDraft)" @click="approveDraft(activeDraft)">通过并入库</el-button>
          <el-popconfirm title="确认驳回这条建议？" @confirm="dismiss(activeDraft)">
            <template #reference><el-button size="small" type="danger" plain>驳回</el-button></template>
          </el-popconfirm>
        </div>
        <el-alert v-if="stale(activeDraft)" type="warning" title="需求已变化或归档，请根据最新需求重新设计。" :closable="false" class="mb"/>
        <h2>{{ activeDraft.title }}</h2>
        <div class="detail-meta">
          <el-tag effect="plain">{{ activeDraft.priority }}</el-tag>
          <span>{{ moduleLabel(activeDraft) }}</span>
          <span v-if="activeDraft.requirement">关联需求：{{ byId.get(activeDraft.requirement)?.title || activeDraft.requirement }}</span>
        </div>
        <h3>前置条件</h3>
        <p class="pre">{{ activeDraft.precondition || '未填写' }}</p>
        <h3>操作步骤</h3>
        <el-table :data="stepRows(activeDraft)" size="small" border>
          <el-table-column type="index" label="编号" width="60" />
          <el-table-column prop="step" label="步骤描述" min-width="200" />
          <el-table-column prop="expected" label="预期结果" min-width="160" />
        </el-table>
      </section>
      <section v-else class="empty-detail"><p>在左侧选择一条待评审用例</p></section>
    </section>
    <section v-else class="manual-layout">
      <aside class="tree">
        <div class="tree-head">
          <b>用例目录</b>
          <el-button text size="small" :icon="Plus" :disabled="!project.canWrite || !canAddInScope" :title="addTip" @click="addInScope">{{ addLabel }}</el-button>
        </div>
        <button class="tnode root" :class="{ active: caseScope === 'all' }" @click="caseScope = 'all'">
          <el-icon class="folder"><FolderOpened v-if="caseScope === 'all'" /><Folder v-else /></el-icon>
          <span class="tlabel">所有用例</span>
          <small>{{ filtered.length }}</small>
        </button>
        <button v-for="n in flatTree" :key="n.id" class="tnode" :class="{ active: caseScope === n.id }"
          :style="{ paddingLeft: 8 + n.depth * 16 + 'px' }" @click="caseScope = n.id">
          <span class="twist" @click.stop="n.hasChildren && toggleNode(n.id)">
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
        <button class="tnode" :class="{ active: caseScope === 'none' }" @click="caseScope = 'none'">
          <span class="twist"></span>
          <el-icon class="folder"><Folder /></el-icon>
          <span class="tlabel">未归类</span>
          <small>{{ unassignedCases.length }}</small>
        </button>
      </aside>
      <div class="case-mid">
        <div class="mid-search">
          <el-input v-model="search" placeholder="搜索标题或模块" clearable :prefix-icon="Search" />
          <span class="cnt">共 {{ scoped.length }} 条</span>
        </div>
        <div class="case-rows" v-loading="busy">
          <el-empty v-if="!scoped.length" :image-size="60" description="该目录下还没有用例" />
          <div v-for="row in scoped" :key="row.id" class="case-row" :class="{ active: activeCase && activeCase.id === row.id }"
            role="button" tabindex="0" @click="selectedCase = row.id" @keydown.enter="selectedCase = row.id">
            <b>{{ row.priority }}</b>
            <span class="ctitle">{{ row.title }}</span>
          </div>
        </div>
      </div>
      <aside class="case-detail" v-if="activeCase">
        <div class="detail-bar">
          <el-button size="small" type="primary" plain @click="router.push({path:'/automation/web',query:{manual:activeCase.id}})">关联 WEB 自动化</el-button>
          <el-button size="small" :icon="Edit" @click="edit(activeCase)">编辑</el-button>
        </div>
        <h2>{{ activeCase.title }}</h2>
        <div class="detail-meta">
          <el-tag effect="plain">{{ activeCase.priority }}</el-tag>
          <span>{{ moduleLabel(activeCase) }}</span>
          <span v-if="activeCase.requirement">关联需求：{{ byId.get(activeCase.requirement)?.title || activeCase.requirement }}</span>
        </div>
        <h3>前置条件</h3>
        <p class="pre">{{ activeCase.precondition || '未填写' }}</p>
        <h3>操作步骤</h3>
        <el-table :data="stepRows(activeCase)" size="small" border>
          <el-table-column type="index" label="编号" width="60" />
          <el-table-column prop="step" label="步骤描述" min-width="170" />
          <el-table-column prop="expected" label="预期结果" min-width="130" />
        </el-table>
      </aside>
      <div v-else class="case-detail placeholder"><p>在左侧选择一条用例查看详情</p></div>
    </section>
    <el-dialog v-model="visible" width="min(700px, 94vw)" top="4vh" destroy-on-close append-to-body
      :title="draft ? '评审 AI 建议' : (editing ? '编辑' : '新建') + (channel==='manual' ? '手工' : channel.toUpperCase()) + '用例'">
      <el-form label-position="top" class="case-form" @submit.prevent>
        <el-alert v-if="draft && stale(draft)" type="warning" title="需求已变化或归档，请根据最新需求重新设计。" :closable="false"/>
        <details v-if="source"><summary>查看原文件片段 · 保存为新用例</summary><pre>{{ source }}</pre></details>
        <el-form-item label="用例标题" required><el-input v-model="form.title" maxlength="180" /></el-form-item>
        <div class="pair">
          <el-form-item v-if="channel==='manual'" label="所属用例目录">
            <el-cascader v-model="form.nodeId" style="width:100%" :options="caseCascader" :show-all-levels="true" filterable clearable
              :props="cascadeProps" placeholder="选择 菜单 / 模块 / 功能（可留空）" />
          </el-form-item>
          <el-form-item v-else label="模块" required><el-input v-model="form.module" :disabled="!!editing" maxlength="64" placeholder="如 车辆管理"/></el-form-item>
          <el-form-item label="优先级"><el-select v-model="form.priority"><el-option v-for="p in priorities" :key="p" :value="p"/></el-select></el-form-item>
          <el-form-item label="关联需求（可选）"><el-select v-model="form.requirement" filterable clearable placeholder="不关联需求" :disabled="!!draft">
            <el-option v-for="r in requirements" :key="r.id" :label="r.title" :value="r.id"/>
          </el-select></el-form-item>
          <el-form-item v-if="channel==='manual' && !draft" label="执行结果">
            <el-select v-model="form.result"><el-option v-for="(v,k) in results" :key="k" :value="k" :label="v"/></el-select>
          </el-form-item>
          <el-form-item v-if="channel==='api'" label="请求方法">
            <el-select v-model="form.method"><el-option v-for="v in methods" :key="v" :value="v"/></el-select>
          </el-form-item>
        </div>
        <el-form-item v-if="channel!=='manual'" :label="targets[channel]" :required="channel==='api'">
          <el-input v-model="form.target" :placeholder="channel==='app' ? 'com.example.app' : '{{TEST_URL}}/path'"/>
        </el-form-item>
        <template v-if="channel==='api'">
          <p>每行填写一个 key=value，敏感值请使用项目变量。</p>
          <el-tabs v-model="tab"><el-tab-pane v-for="(v,k) in groups" :key="k" :name="k" :label="v">
            <el-input v-model="pairs[k]" type="textarea" :rows="3"/>
          </el-tab-pane></el-tabs>
        </template>
        <el-form-item label="前置条件"><el-input v-model="form.precondition" type="textarea" :rows="2"/></el-form-item>
        <template v-if="channel!=='api'">
          <el-form-item label="测试步骤与预期结果" required>
            <div class="step-table">
              <div class="step-head"><span>编号</span><span>步骤描述</span><span>预期结果</span><span></span></div>
              <div v-for="(s, i) in form.stepRows" :key="i" class="step-row">
                <span class="step-no">{{ i + 1 }}</span>
                <el-input v-model="s.step" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }" placeholder="操作步骤" />
                <el-input v-model="s.expected" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }" placeholder="该步骤的预期结果" />
                <el-button text type="danger" :icon="Delete" :disabled="form.stepRows.length <= 1" @click="removeStepRow(i)" />
              </div>
              <el-button link type="primary" :icon="Plus" @click="addStepRow">新增步骤</el-button>
            </div>
          </el-form-item>
        </template>
        <template v-else>
          <el-form-item label="测试步骤"><el-input v-model="form.steps" type="textarea" :rows="4" placeholder="每行一个操作步骤"/></el-form-item>
          <el-form-item label="预期结果" required><el-input v-model="form.expected" type="textarea" :rows="3"/></el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="visible=false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!!draft && stale(draft)" @click="save">{{ draft ? '通过并入库' : '保存用例' }}</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="importOpen" title="导入用例" width="min(660px,94vw)" top="6vh" destroy-on-close :close-on-click-modal="false">
      <p class="import-tip">
        模板列：用例标题、前置条件、测试步骤、预期结果、优先级、所属用例目录（用 / 分隔，如
        <code>订单/订单列表</code>，目录不存在会自动创建）、关联需求（可选）。测试步骤与预期结果按行一一对应；
        没填所属用例目录的行归入下方选择的目录，未选择则归入「未分类」。每次最多 200 条。
      </p>
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="用例文件（.xlsx）" required>
          <el-upload v-model:file-list="sheetFiles" class="sheet-uploader" drag :auto-upload="false" :limit="1"
            accept=".xlsx" :on-change="pickSheet" :on-remove="clearSheet">
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">把用例 Excel 拖到此处，或<em>点击选择文件</em></div>
            <template #tip><div class="el-upload__tip">仅支持 .xlsx，一次一个文件</div></template>
          </el-upload>
        </el-form-item>
        <el-form-item label="默认用例目录（可选）">
          <el-cascader v-model="importNodeId" style="width:100%" :options="caseCascader" :show-all-levels="true" filterable clearable
            :props="cascadeProps" placeholder="表格里没填所属用例目录时使用该目录" />
        </el-form-item>
      </el-form>
      <el-alert v-if="importError" type="error" :title="importError" :closable="false" />
      <template #footer>
        <el-button @click="importOpen=false" :disabled="importing">取消</el-button>
        <el-button type="primary" :disabled="!sheetRaw" :loading="importing" @click="submitImport">导入用例</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="planning" title="生成测试计划" width="min(460px,94vw)" append-to-body>
      <el-form label-position="top">
        <el-form-item label="计划名称"><el-input v-model="planName" maxlength="150"/></el-form-item>
        <el-form-item label="执行环境"><el-select v-model="environment" no-data-text="请先在项目管理中启用环境">
          <el-option v-for="e in environments" :key="e.key" :label="e.name" :value="e.key"/>
        </el-select></el-form-item>
        <p>将按选择顺序保存 {{ picked.length }} 条用例的步骤快照并创建串行流程。生成计划后需手动启动。</p>
      </el-form>
      <template #footer><el-button type="primary" :loading="saving" :disabled="!environment || !planName.trim()" @click="plan">创建并查看计划</el-button></template>
    </el-dialog>
  </main>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Edit, Delete, Search, Download, Upload, UploadFilled, Folder, FolderOpened, ArrowRight, ArrowDown, MoreFilled } from '@element-plus/icons-vue'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { casesFor, caseImportApi, downloadFile } from '../../../api/caseCenter.js'
import { requirementApi, caseTreeApi } from '../../../api/requirement.js'
import { envApi } from '../../../api/environment.js'

import {draft as studioDraft} from '../../studio/steps'
const props = defineProps({ kind: String, title: String })
function toStudio(row){
  if(manual)return router.push({path:'/studio/runs',query:{case:row.id}})
  let target=row.target||'/'
  if(/^https?:/i.test(target)){
    try{target=new URL(target).pathname}catch{target='/'}
  }
  const steps=props.kind==='api'?[{action:'http',target,method:row.method,status:200,value:{
    params:row.params||{},...(Object.keys(row.body||{}).length?{json:row.body}:{})}}]
    :props.kind==='web'?[{action:'open',target}]:[]
  studioDraft.value={pid,asset:{name:row.title.slice(0,100),source:props.kind+' · '+row.id+' · '+row.revision,
    notes:('请核对步骤、请求参数与预期，按需补充断言。请求头不自动复制。\n'+row.steps+'\n预期 '+row.expected).slice(0,4000),steps}}
  router.push(props.kind==='api'?'/studio/api-cases':'/studio/scenarios')
}
const project = useCurrentProjectStore(), pid = project.currentProjectId
const router = useRouter(), route = useRoute()
const manual = props.kind === 'manual'
const api = casesFor(pid, props.kind)
const items = ref([]), drafts = ref([]), requirements = ref([]), picked = ref([]), missing = ref([])
const busy = ref(false), error = ref(''), saving = ref(false)
const cascadeProps = { value: 'value', label: 'label', children: 'children', checkStrictly: true, emitPath: false }
const caseNodes = ref([]), caseScope = ref('all'), closedNodes = ref({})
const selectedCase = ref(''), selectedDraft = ref('')
const search = ref(''), priority = ref(''), req = ref(route.query.requirement || '')
const reviewing = manual && (route.name==='CaseReview' || !!route.query.review)
const byId = computed(()=>new Map(requirements.value.map(r=>[r.id,r])))
const priorities = ['P0','P1','P2','P3']
const results = {pending:'待执行',passed:'通过',failed:'失败',blocked:'阻塞'}
const colors = {passed:'success',failed:'danger',blocked:'warning'}
const targets = {web:'起始页面',app:'Android 包名',api:'请求地址'}
const methods = ['GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS']
const groups = {headers:'请求头',params:'查询参数',body:'请求体参数'}
const filtered = computed(()=>(reviewing ? drafts.value : items.value).filter(r=>
  (!req.value || req.value===r.requirement) && (!priority.value || priority.value===r.priority) &&
  (r.title+' '+r.module).toLowerCase().includes(search.value.trim().toLowerCase())))
const nodeMap = computed(() => new Map(caseNodes.value.map(n => [n.id, n])))
const caseTree = computed(() => {
  const byId = new Map()
  for (const n of caseNodes.value) byId.set(n.id, { id: n.id, parentId: n.parentId || '', name: n.name, children: [], count: 0 })
  const roots = []
  for (const n of byId.values()) {
    const parent = byId.get(n.parentId)
    if (parent) parent.children.push(n); else roots.push(n)
  }
  for (const row of filtered.value) {
    let cur = byId.get(row.nodeId)
    while (cur) { cur.count++; cur = byId.get(cur.parentId) }
  }
  return roots
})
const flatTree = computed(() => {
  const out = []
  const walk = (nodes, depth) => {
    for (const n of nodes) {
      const open = closedNodes.value[n.id] !== true
      out.push({ id: n.id, name: n.name, depth, count: n.count, hasChildren: n.children.length > 0, open })
      if (open) walk(n.children, depth + 1)
    }
  }
  walk(caseTree.value, 0)
  return out
})
const caseCascader = computed(() => {
  const build = nodes => nodes.map(n => ({ value: n.id, label: n.name, children: n.children.length ? build(n.children) : undefined }))
  return build(caseTree.value)
})
const unassignedCases = computed(() => filtered.value.filter(r => !nodeMap.value.has(r.nodeId)))
const scoped = computed(() => {
  if (caseScope.value === 'all') return filtered.value
  if (caseScope.value === 'none') return unassignedCases.value
  const ids = new Set([caseScope.value])
  let grew = true
  while (grew) {
    grew = false
    for (const n of caseNodes.value) {
      if (!ids.has(n.id) && ids.has(n.parentId || '')) { ids.add(n.id); grew = true }
    }
  }
  return filtered.value.filter(r => ids.has(r.nodeId))
})
const activeCase = computed(() => scoped.value.find(r => r.id === selectedCase.value) || scoped.value[0])
const filteredDrafts = computed(() => drafts.value.filter(r =>
  (r.title + ' ' + (r.module || '')).toLowerCase().includes(search.value.trim().toLowerCase())))
const activeDraft = computed(() => filteredDrafts.value.find(r => r.id === selectedDraft.value) || filteredDrafts.value[0])
function draftBody(row) {
  return {
    title: row.title, module: row.module || '', nodeId: row.nodeId || '', requirement: row.requirement,
    priority: priorities.includes(row.priority) ? row.priority : 'P1',
    precondition: row.precondition || '', steps: row.steps || '', expected: row.expected || '',
    target: row.target || '', method: methods.includes(row.method) ? row.method : 'GET',
    headers: row.headers || {}, params: row.params || {}, body: row.body || {},
    result: 'pending', revision: '',
  }
}
function approveDraft(row) {
  if (!row) return
  if (!row.nodeId && !(row.module || '').trim()) { ElMessage.warning('请先选择用例目录后再入库'); edit(row); return }
  submit(async () => {
    data(await api.review(row.id, { action: 'approve', case: draftBody(row) }))
    selectedDraft.value = ''
    ElMessage.success('已通过并入库')
    await load()
  })
}
function moduleLabel(row) {
  const parts = [], seen = new Set()
  let cur = nodeMap.value.get(row.nodeId)
  while (cur && !seen.has(cur.id) && parts.length < 5) { seen.add(cur.id); parts.unshift(cur.name); cur = nodeMap.value.get(cur.parentId) }
  return parts.length ? parts.join(' / ') : (row.module || '未分类')
}
const stripStepNo = s => String(s || '').replace(/^\s*\d+\s*[.、)]\s*/, '').trim()
function toRows(steps, expected) {
  const stepsLines = String(steps || '').split(/\r?\n/).map(stripStepNo).filter(Boolean)
  const expLines = String(expected || '').split(/\r?\n/).map(s => s.trim())
  const expFilled = expLines.filter(Boolean)
  if (!stepsLines.length) return [{ step: '', expected: expFilled.join('\n') }]
  if (!expFilled.length) return stepsLines.map(s => ({ step: s, expected: '' }))
  if (stepsLines.length === 1) return [{ step: stepsLines[0], expected: expFilled.join('\n') }]
  if (expLines.length === stepsLines.length) return stepsLines.map((s, i) => ({ step: s, expected: expLines[i] }))
  return stepsLines.map((s, i) => ({ step: s, expected: i === 0 ? expFilled.join('\n') : '' }))
}
function stepRows(row) { return toRows(row.steps, row.expected).filter(r => r.step) }
function addStepRow() { form.value.stepRows = [...(form.value.stepRows || []), { step: '', expected: '' }] }
function removeStepRow(i) { form.value.stepRows = form.value.stepRows.filter((_, idx) => idx !== i) }
function toggleNode(id) { closedNodes.value = { ...closedNodes.value, [id]: closedNodes.value[id] !== true } }
const scopeNode = computed(() => nodeMap.value.get(caseScope.value) || null)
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
  return depthOf(node) >= 3 ? '已到三级' : '新增' + ['菜单', '模块', '功能'][depthOf(node)]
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
const levelName = depth => ['菜单', '模块', '功能'][depth] || '子目录'
async function addNode(depth, parentId = '') {
  if (!project.canWrite) return
  const label = levelName(depth)
  let value
  try {
    ({ value } = await ElMessageBox.prompt('请输入' + label + '名称', '新增' + label, {
      confirmButtonText: '创建', cancelButtonText: '取消', inputPlaceholder: '例如 登录模块',
      inputValidator: v => (v && v.trim() ? true : '请输入名称'),
    }))
  } catch { return }
  try {
    const r = await caseTreeApi(pid).add({ parentId, name: value.trim() })
    if (!r.ok) throw new Error(r.message)
    caseNodes.value = r.data.nodes
    if (parentId) closedNodes.value = { ...closedNodes.value, [parentId]: false }
    if (r.data.node) caseScope.value = r.data.node.id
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
    const r = await caseTreeApi(pid).rename(node.id, value.trim())
    if (!r.ok) throw new Error(r.message)
    caseNodes.value = r.data.nodes
    ElMessage.success('已重命名')
  } catch (e) { ElMessage.error(e.message || '重命名失败') }
}
async function removeNode(node) {
  if (!project.canWrite) return
  try {
    await ElMessageBox.confirm('确定删除' + levelName(node.depth) + '「' + node.name + '」？目录下有子目录或用例时不能删除。', '删除目录', {
      confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning',
    })
  } catch { return }
  try {
    const r = await caseTreeApi(pid).remove(node.id)
    if (!r.ok) throw new Error(r.message)
    caseNodes.value = r.data.nodes
    if (caseScope.value === node.id) caseScope.value = 'all'
    ElMessage.success('目录已删除')
  } catch (e) { ElMessage.error(e.message || '删除失败') }
}
function nodeCmd(cmd, node) {
  if (cmd === 'add') addNode(node.depth + 1, node.id)
  if (cmd === 'rename') renameNode(node)
  if (cmd === 'remove') removeNode(node)
}
function stale(row) {
  const r = byId.value.get(row.requirement)
  return !r || r.status==='archived' || r.version!==row.version
}
function data(r) {
  if (!r.ok) throw new Error(r.message || '请求失败')
  return r.data
}
let request = 0
async function load() {
  const id = ++request
  busy.value = true
  error.value = ''
  try {
    const [r,q,t] = await Promise.all([api.list(), requirementApi.list(pid),
      manual ? caseTreeApi(pid).list().catch(() => null) : Promise.resolve(null)])
    if (id!==request) return
    const list = data(r)
    items.value = list.items
    drafts.value = list.drafts
    missing.value = list.missingTools
    requirements.value = data(q).items
    if (t && t.ok) caseNodes.value = t.data.nodes
    if (list.invalid.length) error.value = '以下文件或索引异常，请检查工作空间 ' + list.invalid.join('、')
  } catch(e) { if(id===request) error.value=e.message }
  finally { if(id===request) busy.value=false }
}
onMounted(load)

const visible = ref(false), editing = ref(''), channel = ref(''), source = ref('')
const importOpen = ref(false), importing = ref(false), importError = ref('')
const sheetRaw = ref(null), sheetFiles = ref([]), importNodeId = ref('')
function openImport() {
  sheetRaw.value = null; sheetFiles.value = []; importNodeId.value = ''; importError.value = ''
  importOpen.value = true
}
function pickSheet(file) {
  if (!/\.xlsx$/i.test(file.name || '')) {
    ElMessage.warning('请选择 .xlsx 文件'); sheetFiles.value = []; sheetRaw.value = null; return
  }
  sheetRaw.value = file.raw
}
function clearSheet() { sheetRaw.value = null }
async function downloadTemplate() {
  try { downloadFile(await caseImportApi(pid).template(), '用例导入模板.xlsx') } catch (e) { ElMessage.error(e.message) }
}
async function submitImport() {
  if (importing.value || !sheetRaw.value) return
  importing.value = true; importError.value = ''
  const data = new FormData()
  data.append('sheet', sheetRaw.value)
  if (importNodeId.value) data.append('nodeId', importNodeId.value)
  try {
    const added = await caseImportApi(pid).import(data)
    importOpen.value = false
    ElMessage.success('已导入 ' + added.length + ' 条用例')
    await load()
    if (added[0]) selectedCase.value = added[0].id
  } catch (e) { importError.value = e.message || '导入失败' }
  finally { importing.value = false }
}
const form = ref({}), draft = ref(null), pairs = ref({}), tab = ref('headers')
function edit(row={}, k=props.kind) {
  draft.value = reviewing && row.id ? row : null
  editing.value = row.editable && k===props.kind ? row.id : ''
  source.value = row.source || ''
  channel.value = k
  tab.value = 'headers'
  const {title='',module='',nodeId='',requirement=req.value,precondition='',steps='',expected='',target='',revision=''} = row
  form.value = {title,module,nodeId,requirement,precondition,steps,expected,target,revision,
    stepRows: toRows(steps, expected),
    priority:priorities.includes(row.priority) ? row.priority : 'P1',
    method:methods.includes(row.method) ? row.method : 'GET',
    result:editing.value && results[row.result] ? row.result : 'pending'}
  for (const key of Object.keys(groups)) {
    pairs.value[key] = Object.entries(row[key] || {}).map(([a,b])=>a+'='+b).join('\n')
  }
  visible.value = true
}
function parsePairs(text,label) {
  const entries = new Map()
  for (const line of text.split('\n').filter(s=>s.trim())) {
    const index = line.indexOf('=')
    const key = line.slice(0,index).trim()
    if (index<1 || !key || entries.has(key)) throw new Error(label+' 需要填写不重复的 key=value')
    entries.set(key,line.slice(index+1))
  }
  return Object.fromEntries(entries)
}
async function submit(fn) {
  if (pid!==project.currentProjectId || saving.value) return
  saving.value = true
  try { await fn() } catch(e) { ElMessage.error(e.message || '保存失败') }
  finally { saving.value = false }
}
function dismiss(row) {
  submit(async()=>{
    data(await api.review(row.id,{action:'dismiss'}))
    await load()
  })
}
function save() {
  submit(async()=>{
    const k = channel.value
    const body = {...form.value, requirement: form.value.requirement || ''}
    delete body.stepRows
    if (k !== 'api') {
      const rows = (form.value.stepRows || []).map(r => ({ step: (r.step || '').trim(), expected: (r.expected || '').trim() }))
        .filter(r => r.step || r.expected)
      if (!rows.length) throw new Error('请至少填写一步测试步骤')
      if (rows.some(r => !r.step)) throw new Error('请填写每一步的步骤描述')
      body.steps = rows.map(r => r.step).join('\n')
      body.expected = rows.map(r => r.expected).join('\n')
    }
    const needModule = k === 'manual' ? !(body.nodeId || (body.module || '').trim()) : !(body.module || '').trim()
    if (!body.title.trim() || needModule || !body.expected.trim() ||
        !(k==='api' ? body.target : body.steps).trim()) throw new Error('请填写完整的必填项（手工用例需选择用例目录或填写模块）')
    if (k==='api') for (const [key,label] of Object.entries(groups)) body[key]=parsePairs(pairs.value[key],label)
    if (draft.value) data(await api.review(draft.value.id,{action:'approve',case:body}))
    else data(await casesFor(pid,k).save(editing.value,body))
    if (pid!==project.currentProjectId) return
    visible.value = false
    ElMessage.success('用例已保存')
    if (k!==props.kind) return router.push('/automation/'+k)
    search.value = priority.value = ''
    req.value = req.value && body.requirement===req.value ? req.value : ''
    await load()
    if (reviewing) selectedDraft.value = ''
    if (reviewing) await load()
  })
}
const planning = ref(false), planName = ref(''), environment = ref(''), environments = ref([])
async function openPlan() {
  try {
    environments.value = data(await envApi.list(pid)).filter(e=>e.enabled)
    environment.value = (environments.value.find(e=>e.key===project.environment) || environments.value.find(e=>e.isDefault) || environments.value[0])?.key || ''
    planName.value = props.kind.toUpperCase() + ' 回归 ' + new Date().toLocaleDateString('sv-SE')
    planning.value = true
  } catch (e) { ElMessage.error(e.message) }
}
function plan() {
  submit(async()=>{
    const saved = data(await api.plan({name:planName.value, environment:environment.value,ids:picked.value.map(x=>x.id)}))
    if (pid!==project.currentProjectId) return
    planning.value = false
    router.push({path:'/workspace/automation-plan',query:{planId:saved.planId}})
  })
}
</script>

<style scoped>
.library { padding:22px; overflow:auto; gap:16px; }
.library > * { flex:none; }
header,nav { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.lead { margin-right:auto; }
h1 { font-size:22px; }
small,p { font-size:13px; color:var(--color-text-2); line-height:1.8; font-weight:400; }
small { margin-left:8px; }
section { border:1px solid var(--color-border); border-radius:var(--radius-lg); background:var(--bg-surface-2); padding:16px; min-width:0; }
section nav { margin-bottom:16px; }
nav .el-button,header .el-button { margin:0; }
.el-dropdown { margin-left:10px; vertical-align:middle; }
.label { white-space:normal; text-align:left; height:auto; line-height:1.55; }
.pair { display:grid; grid-template-columns:1fr 1fr; gap:0 16px; }
.import-tip { margin: 0 0 12px; font-size: 13px; line-height: 1.7; color: var(--color-text); }
.import-tip code { padding: 1px 5px; border-radius: 4px; background: var(--bg-hover); font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
.sheet-uploader { width: 100%; }
.sheet-uploader :deep(.el-upload-dragger) { padding: 20px 12px; border-radius: 10px; }
.step-table { width:100%; }
.step-head,.step-row { display:grid; grid-template-columns:44px minmax(0,1fr) minmax(0,1fr) 34px; gap:8px; align-items:start; }
.step-head { padding:4px 0 6px; font-size:12px; color:var(--color-text-2); }
.step-row { margin-bottom:8px; }
.step-row .step-no { padding-top:8px; text-align:center; font-size:13px; color:var(--color-text-2); }
.step-row .el-button { margin-top:4px; }
.case-form { max-height:68vh; overflow:auto; padding:0 10px 0 2px; }
.case-form .el-form-item { margin-bottom:12px; }
.case-form .el-tabs,.case-form .el-alert { margin-bottom:16px; }
pre { white-space:pre-wrap; overflow-wrap:anywhere; }
.manual-layout { display:grid; grid-template-columns: var(--library-columns); gap:0; padding:0; min-height: 540px; overflow:hidden; }
.tree { padding: 10px 6px; border-right: 1px solid var(--color-border); overflow:auto; }
.tree-head { display:flex; align-items:center; justify-content:space-between; padding: 2px 6px 8px; }
.tree-head b { font-size: 14px; color: var(--color-text); }
.tnode { display:flex; align-items:center; gap:6px; width:100%; padding:6px 8px; border:0; border-radius:6px; background:transparent; cursor:pointer; text-align:left; color:var(--color-text); font-size:13px; }
.tnode:hover { background: var(--bg-hover); }
.tnode.active { background: var(--bg-hover); color: var(--color-text); font-weight:600; box-shadow: inset 3px 0 var(--color-primary); }
.tnode .tlabel { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.tnode small { margin-left:0; color:var(--color-text-2); font-size:12px; }
.tnode .twist { width:16px; height:16px; flex:none; display:grid; place-items:center; color:var(--color-text-2); font-size:12px; }
.tnode .folder { color: var(--color-primary); font-size:16px; flex:none; }
.tnode .tools { flex:none; display:none; }
.tnode:hover .tools, .tnode.active .tools { display:inline-flex; }
.case-mid { display:flex; flex-direction:column; min-width:0; border-right:1px solid var(--color-border); }
.mid-search { display:flex; flex-direction:column; gap:6px; padding:12px 10px 8px; }
.mid-search .el-input { width:100%; }
.mid-search .cnt { font-size:13px; color:var(--color-text-2); white-space:nowrap; }
.review-layout { display:grid; grid-template-columns: 220px minmax(0,1fr); gap:0; padding:0; min-height: 540px; overflow:hidden; }
.review-list { border-right:1px solid var(--color-border); padding:12px; overflow:auto; }
.review-list .tl { font-weight:600; font-size:14px; color:var(--color-text); margin-bottom:8px; }
.rv-entry { display:flex; flex-direction:column; gap:4px; padding:10px; border-top:1px solid var(--color-border); cursor:pointer; color:var(--color-text); border-radius:6px; }
.rv-entry:hover, .rv-entry.active { background:var(--bg-hover); }
.rv-entry.active { box-shadow: inset 3px 0 var(--color-primary); }
.rv-entry strong { font-size:14px; overflow-wrap:anywhere; line-height:1.5; }
.review-body { padding:16px 20px; overflow:auto; max-height:74vh; }
.review-body h2 { margin:4px 0 8px; font-size:18px; color:var(--color-text); overflow-wrap:anywhere; }
.review-body h3 { margin:16px 0 6px; font-size:14px; font-weight:600; color:var(--color-text); }
.review-body .pre { white-space:pre-wrap; overflow-wrap:anywhere; font-size:14px; color:var(--color-text); line-height:1.8; }
.col-head { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:10px; padding-bottom:10px; border-bottom:1px solid var(--color-border); }
.col-head b { font-size:15px; color:var(--color-text); }
.col-head .grow { flex:1; }
.mb { margin-bottom:10px; }
.empty-detail { display:grid; place-content:center; color:var(--color-text-2); font-size:13px; padding:20px; }
.case-rows { flex:1; overflow:auto; padding:6px 8px; }
.case-row { display:flex; align-items:center; gap:10px; padding:10px; border-radius:8px; cursor:pointer; color:var(--color-text); border-bottom:1px solid var(--color-border); }
.case-row:hover, .case-row.active { background: var(--bg-hover); }
.case-row.active { box-shadow: inset 3px 0 var(--color-primary); }
.case-row .ctitle { flex:1; min-width:0; font-size:14px; overflow-wrap:anywhere; }
.case-detail { padding:16px 18px; overflow:auto; min-width:0; }
.case-detail.placeholder { display:grid; place-content:center; color:var(--color-text-2); font-size:13px; }
.detail-bar { display:flex; align-items:center; justify-content:space-between; margin-bottom:6px; }
.detail-bar .cid { font-size:12px; color:var(--color-text-2); }
.case-detail h2 { margin:4px 0 10px; font-size:18px; color:var(--color-text); font-weight:600; overflow-wrap:anywhere; }
.detail-meta { display:flex; align-items:center; gap:10px; flex-wrap:wrap; font-size:13px; color:var(--color-text-2); margin-bottom:8px; }
.case-detail h3 { margin:18px 0 6px; font-size:14px; font-weight:600; color:var(--color-text); }
.case-detail .pre { white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.8; font-size:14px; color:var(--color-text); }
@media (max-width: 1100px) { .manual-layout { grid-template-columns: 180px minmax(0,1fr); } .case-detail { grid-column: 1 / -1; border-top:1px solid var(--color-border); } }
@media (max-width: 980px) { .manual-layout { grid-template-columns: minmax(0,1fr); } .manual-layout > :nth-child(-n+2) { max-height: 220px; overflow:auto; border-right:0; border-bottom:1px solid var(--color-border); } .case-detail { border-top:0; } }
</style>
