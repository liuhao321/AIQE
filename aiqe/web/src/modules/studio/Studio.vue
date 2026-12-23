<template>
  <main class="studio">
    <header>
      <div class="lead">
        <h1>{{ heading }}</h1>
        <p>{{ project.currentName }} · {{ project.environment || '未选择环境' }} · {{ intro[page] }}</p>
      </div>
      <el-button v-if="page==='dataset'" @click="router.push('/studio/resources')">全部共享资产</el-button>
      <el-button v-if="page==='api-cases'" @click="router.push('/automation/api')">接口管理</el-button>
      <el-button v-if="page==='app-elements'" @click="router.push('/studio/app-snap')">从页面采集提取</el-button>
      <el-button v-if="page==='mock'" @click="router.push('/studio/mock-service')">HTTP Mock 服务</el-button>
      <el-button @click="load" :loading="busy">刷新</el-button>
      <el-button v-if="page === 'runs' && project.canWrite" type="primary" @click="start()"
        >新建手工轮次</el-button
      >
      <el-button v-if="editable" type="primary" @click="edit()">新建{{ itemLabel }}</el-button>
    </header>
    <el-alert v-if="error" type="error" :closable="false" :title="error" />
    <el-alert
      v-if="info.incomplete"
      type="warning"
      :closable="false"
      title="存在无法读取的需求或用例，覆盖统计可能不完整"
    />
    <template v-if="page === 'runs'">
      <div class="stats">
        <button
          v-for="(title, key) in statesFilter"
          :key="key"
          :class="{ active: state === key }"
          @click="state = key"
        >
          {{ title }}<strong>{{ filteredRuns.filter((x) => matches(x, key)).length }}</strong>
        </button>
      </div>
      <section>
        <div class="bar">
          <el-input v-model="search" clearable placeholder="搜索场景、环境或构建" style="max-width: 285px" />
          <el-button link @click="exportRuns">导出结果 JSON</el-button>
          <span>最近 100 轮 · 失败最多的原因 {{ topFailure }}</span>
        </div>
        <el-table :data="shownRuns" empty-text="从流程编排执行，或新建手工轮次">
          <el-table-column label="执行内容" min-width="220"
            ><template #default="{ row }">
              <el-button link type="primary" @click="detail(row.id)">{{ row.title }}</el-button>
              <p>{{ row.actor }} · {{ date(row.created) }} {{ row.parent ? ' · 复测' : '' }}</p>
            </template></el-table-column
          >
          <el-table-column label="环境与构建" min-width="130"
            ><template #default="{ row }"
              >{{ row.environment }}
              <p>{{ row.build }}</p></template
            ></el-table-column
          >
          <el-table-column label="执行方式" min-width="100"
            ><template #default="{ row }">{{ runnerName(row.runner) }}</template></el-table-column
          >
          <el-table-column label="结果" min-width="170"
            ><template #default="{ row }">
              <el-tag :type="tone(row.state)">{{ states[row.state] }}</el-tag> {{ row.passed }}/{{
                row.total
              }}
              通过
              <p v-if="row.error">{{ row.error }}</p>
            </template></el-table-column
          >
          <el-table-column label="操作" width="142" fixed="right"
            ><template #default="{ row }">
              <el-button link type="primary" @click="detail(row.id)">{{
                row.state === 'manual' ? '填写结果' : '查看'
              }}</el-button>
              <el-button v-if="project.canWrite && !pending(row)" link @click="start(null, row)">重跑</el-button>
              <el-popconfirm
                v-if="pending(row) && project.canWrite"
                title="终止本轮？已开始的步骤可能继续完成。"
                @confirm="cancel(row)"
              >
                <template #reference><el-button link type="danger">终止</el-button></template>
              </el-popconfirm>
            </template></el-table-column
          >
        </el-table>
      </section>
    </template>
    <template v-else>
      <div v-if="page === 'points'" class="stats">
        <button
          v-for="(name, k) in {
            all: '全部验收项',
            stale: '需求有变更',
            missing: '未关联手工用例',
            auto: '已关联自动化',
          }"
          :key="k"
          :class="{ active: coverage === k }"
          @click="coverage = k"
        >
          {{ name }}<strong>{{ lib.point.filter((x) => covers(x, k)).length }}</strong>
        </button>
      </div>
      <section>
        <el-tabs v-if="tabs.length > 1" v-model="kind" @tab-change="search = ''">
          <el-tab-pane v-for="k in tabs" :key="k" :name="k" :label="titles[k]" />
        </el-tabs>
        <div v-if="kind === 'point'" class="bar">
          <el-select
            v-model="reqFilter"
            filterable
            clearable
            value-on-clear=""
            placeholder="筛选需求"
            style="max-width: 320px"
          >
            <el-option
              v-for="q in info.requirements"
              :key="q.id"
              :label="q.title + ' · ' + lib.point.filter((x) => x.requirement === q.id).length + ' 项'"
              :value="q.id"
            />
          </el-select>
          <el-button v-if="reqFilter && project.canWrite" @click="split">按行生成验收项</el-button>
          <span
            >还有
            {{
              info.requirements.filter(
                (q) => q.status !== 'archived' && !lib.point.some((x) => x.requirement === q.id),
              ).length
            }}
            条有效需求未拆分</span
          >
        </div>
          <div class="bar">
            <el-input v-model="search" clearable :placeholder="'搜索' + itemLabel" style="max-width: 285px" />
            <span>{{ list.length }} 项</span>
            <el-button v-if="kind === 'scenario'" link type="primary" @click="router.push('/studio/runs')"
              >执行记录 →</el-button
            >
            <el-button v-if="kind === 'favorite'" link type="primary" @click="router.push('/database')"
              >前往数据库管理</el-button
            >
          </div>
          <el-table :data="list" :empty-text="empty">
            <el-table-column :label="itemLabel" min-width="210"
              ><template #default="{ row }">
                <b>{{ row.name }}</b>
                <p>{{ row.notes || date(row.revision) }}</p>
                <code v-if="kind==='node'">{{ row.id }}</code>
              </template></el-table-column
            >
            <el-table-column label="关联与状态" min-width="245"
              ><template #default="{ row }">
                <template v-if="kind === 'point'">
                  {{ req(row.requirement)?.title || '需求不可用' }}
                  <el-tag v-if="covers(row, 'stale')" type="warning">待复核</el-tag>
                  <p>手工 {{ linked(row).length }} · 自动化 {{ scenarios(row).length }}</p>
                  <el-button v-if="manualRun(row)" link type="primary" @click="detail(manualRun(row).id)"
                    >手工判定 · {{ states[manualRun(row).state]
                    }}{{ manualRun(row).pointRevision !== row.revision ? '（旧版）' : '' }}</el-button
                  >
                  <el-button
                    v-for="s in scenarios(row)"
                    :key="s.id"
                    link
                    type="primary"
                    @click="router.push({ path: '/studio/scenarios', query: { id: s.id } })"
                    >{{ s.name }}</el-button
                  >
                </template>
                <template v-if="kind === 'scenario'">
                  {{ row.steps.length }} 步 · {{ name('dataset', row.dataset) || '单组数据' }}
                  <p v-if="row.source">来源 {{ sourceLabel(row) }}</p>
                </template>
                <template v-if="kind === 'fragment'">{{
                  row.steps.map((x) => labels[x.action]).join(' → ')
                }}</template>
                <template v-if="kind === 'dataset'"
                  >{{ row.rows.length }} 行 · {{ Object.keys(row.rows[0] || {}).join(' / ') }}</template
                >
                <template v-if="kind === 'element'"
                  ><code>{{ row.selector }}</code></template
                >
                <template v-if="kind === 'favorite'">{{ row.driver }} · {{ row.spec.table }}</template>
                <template v-if="kind === 'node'">
                  {{ row.enabled ? '已启用' : '已停用' }} · {{ row.lastSeen ? '最近连接 '+date(row.lastSeen) : '尚未连接' }}
                </template>
                <template v-if="kind === 'mock'"
                  ><code>{{ pretty(row.response).slice(0, 100) }}</code></template
                >
              </template></el-table-column
            >
            <el-table-column v-if="['point', 'scenario'].includes(kind)" label="最近自动化" width="135"
              ><template #default="{ row }">
                <el-button v-if="latest(row)" link type="primary" @click="detail(latest(row).id)"
                  >{{ states[latest(row).state] }} · {{ latest(row).environment
                  }}{{
                    (kind === 'point' ? latest(row).pointRevision : latest(row).revision) !== row.revision
                      ? '（旧版）'
                      : ''
                  }}</el-button
                >
                <span v-else>暂无记录</span>
              </template></el-table-column
            >
            <el-table-column label="操作" fixed="right" width="244"
              ><template #default="{ row }">
                <el-button
                  v-if="(kind === 'scenario' || (kind === 'point' && linked(row).length)) && project.canWrite"
                  link
                  type="primary"
                  @click="start(row)"
                  >{{ kind === 'point' ? '手工验证' : '执行' }}</el-button
                >
                <el-button v-if="kind !== 'favorite'" link type="primary" @click="edit(row)">{{
                  editable ? '编辑' : '查看'
                }}</el-button>
                <el-button v-if="kind==='scenario' && project.canManage" link @click="router.push({path:'/automation/web/schedule',query:{scenario:row.id}})">建计划</el-button>
                <el-button v-if="!['favorite','node'].includes(kind) && project.canWrite" link @click="archive(row)"
                  >导出</el-button
                >
                <el-button v-if="['point', 'scenario'].includes(kind) && project.canWrite" link @click="ask(row)"
                  >AI</el-button
                >
                <el-popconfirm
                  v-if="editable || (kind === 'favorite' && project.canWrite)"
                  title="删除这项资产？历史执行快照保留。"
                  @confirm="remove(row)"
                >
                  <template #reference><el-button link type="danger">删除</el-button></template>
                </el-popconfirm>
              </template></el-table-column
            >
          </el-table>
      </section>
    </template>
    <el-drawer
      v-model="editing"
      size="min(820px,96vw)"
      :close-on-click-modal="false"
      destroy-on-close
      :title="(form.id ? '维护' : '新建') + itemLabel"
    >
      <el-form label-position="top" :disabled="!editable" @submit.prevent>
        <el-form-item label="名称" required
          ><el-input v-model="form.name" maxlength="100" show-word-limit
        /></el-form-item>
        <el-form-item label="说明"><el-input v-model="form.notes" type="textarea" :rows="2" /></el-form-item>
        <el-form-item v-if="kind==='node'" label="接收执行任务"><el-switch v-model="form.enabled"/></el-form-item>
        <template v-if="kind === 'point'">
          <el-form-item label="关联需求"
            ><el-select v-model="form.requirement" filterable @change="form.cases = []">
              <el-option
                v-for="q in info.requirements.filter((x) => x.status !== 'archived')"
                :key="q.id"
                :label="q.title"
                :value="q.id"
              /> </el-select
          ></el-form-item>
          <pre>{{ req(form.requirement)?.acceptance }}</pre>
          <el-alert
            v-if="form.id && covers(form, 'stale')"
            title="保存即确认已按最新需求复核该验收项"
            type="warning"
            :closable="false"
          />
          <el-form-item label="手工用例"
            ><el-select v-model="form.cases" multiple filterable>
              <el-option
                v-for="x in info.cases.filter((c) => c.requirement === form.requirement)"
                :key="x.id"
                :value="x.id"
                :label="x.title"
              /> </el-select
          ></el-form-item>
        </template>
        <el-form-item v-if="kind === 'element'" label="定位器"
          ><el-input v-model="form.selector" placeholder="CSS、text=文字、Android 资源 ID 或 ~无障碍名称"
        /></el-form-item>
        <template v-if="kind === 'dataset' || kind === 'mock'">
          <div v-if="kind === 'dataset'" class="bar">
            <el-input-number v-model="quantity" :min="1" :max="100" />
            <el-button @click="generate">生成编号与随机名称</el-button>
            <el-button @click="file.click()">导入 JSON / CSV</el-button
            ><input type="file" accept=".json,.csv" hidden ref="file" @change="readData" />
          </div>
          <el-form-item
            :label="kind === 'dataset' ? 'JSON 对象数组，每行执行一次' : '模拟响应 JSON，供场景内离线断言使用'"
          >
            <el-input type="textarea" v-model="raw" :rows="15" />
          </el-form-item>
        </template>
        <template v-if="kind === 'scenario'">
          <div class="bar">
            <el-select
              v-model="form.dataset"
              style="flex: 1"
              clearable
              filterable
              value-on-clear=""
              placeholder="关联数据集"
            >
              <el-option v-for="x in lib.dataset" :key="x.id" :label="x.name" :value="x.id" />
            </el-select>
          </div>
          <div v-if="page==='scenarios'" class="bar">
            <el-select v-model="copyId" clearable filterable placeholder="从现有用例或流程复制步骤" style="width:280px">
              <el-option v-for="x in lib.scenario.filter(s=>s.id!==form.id)" :key="x.id" :value="x.id" :label="x.name"/>
            </el-select>
            <el-button :disabled="!copyId" @click="appendSteps">追加步骤</el-button>
          </div>
          <el-form-item v-if="page!=='api-cases'" label="WEB 浏览器矩阵（可选）"
            ><el-checkbox-group v-model="form.browsers">
              <el-checkbox v-for="b in ['chromium', 'firefox', 'webkit']" :key="b" :value="b">{{ b }}</el-checkbox>
            </el-checkbox-group></el-form-item
          >
        </template>
        <Steps
          v-if="['scenario', 'fragment'].includes(kind)"
          v-model="form.steps"
          :lib="lib"
          :channel="channel"
          :fragment="kind === 'fragment'"
        />
      </el-form>
      <template #footer>
        <el-button @click="editing = false">关闭</el-button
        ><el-button v-if="editable" type="primary" :loading="saving" @click="save"
          >保存{{ itemLabel }}</el-button
        >
      </template>
    </el-drawer>
    <el-dialog v-model="launching" title="确认执行范围" width="min(550px,95vw)">
      <p>{{ target?.name || parent?.title || '新建手工轮次' }}</p>
      <el-alert
        v-if="parent"
        type="warning"
        :closable="false"
        :title="'重用原始快照 · ' + parent.environment + ' · ' + runnerName(parent.runner) + ' · 重新读取环境变量'"
      />
      <el-form v-else label-position="top">
        <el-form-item v-if="!launch.scenario" label="手工用例"
          ><el-select
            v-model="launch.cases"
            :disabled="!!launch.point"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
          >
            <el-option
              v-for="x in info.cases"
              :key="x.id"
              :value="x.id"
              :label="x.priority + ' · ' + x.title"
            /> </el-select
        ></el-form-item>
        <el-form-item label="环境"
          ><el-select v-model="launch.environment"
            ><el-option v-for="e in envs" :key="e.key" :value="e.key" :label="e.name" /></el-select
        ></el-form-item>
        <el-form-item label="构建号"
          ><el-input v-model="launch.build" placeholder="可选，填写本次构建号"
        /></el-form-item>
        <el-form-item v-if="launch.scenario" label="执行节点"
          ><el-select v-model="launch.runner"
            ><el-option v-for="x in nodes" :key="x.id" :value="x.id" :label="x.name" /></el-select
        ></el-form-item>
      </el-form>
      <p v-if="launch.scenario || parent?.scenario">
        执行会在目标站点产生实际操作。请确认测试环境、数据范围和项目重试次数。
      </p>
      <template #footer
        ><el-button @click="launching = false">取消</el-button
        ><el-button type="primary" :loading="saving" @click="submit">确认执行</el-button></template
      >
    </el-dialog>
    <RunDetail
      v-if="selected"
      :key="selected"
      :rid="selected"
      :base="base"
      @close="closeRun"
      @open="selected = $event"
    />
  </main>
</template>
<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { http } from '../../api/http'
import { useChatStore } from '../../stores/chat'
import { useCurrentProjectStore } from '../../stores/currentProject'
import { labels, pretty, draft, fromEditor, toEditor } from './steps'
import Steps from './Steps.vue'
import RunDetail from './RunDetail.vue'

const project = useCurrentProjectStore(),
  chat = useChatStore(),
  route = useRoute(),
  router = useRouter()
const pid = project.currentProjectId,
  base = '/studio/' + pid
const page = computed(() => route.path.split('/').at(-1))
const channel = computed(()=>page.value.startsWith('api-')?'api':page.value.startsWith('app-')?'app':'')
const heading = computed(()=>channel.value ? channel.value.toUpperCase()+' '+route.meta.title : route.meta.title)
const copyId=ref('')
function appendSteps(){
  const item=lib.scenario.find(s=>s.id===copyId.value)
  if(!item)return
  form.value.steps.push(...toEditor(item.steps))
  for(const key of ['pages','cases'])form.value[key]=[...new Set([...(form.value[key]||[]),...(item[key]||[])])]
  copyId.value=''
}
const sourceLabel = row=>/^(web|api|app)[: ]/i.test(row.source)?row.source.split(/[ :]/)[0].toUpperCase():'录制或导入'
const intro = {
  points: '跟踪需求变更与用例覆盖',
  scenarios: '组装可重复执行的步骤',
  resources: '跨场景复用测试数据和动作',
  runs: '追溯手工与自动化结果',
  dataset:'生成、导入并维护参数化测试数据',
  mock:'维护供流程离线断言使用的模拟响应',
  favorite:'复用查询构造器保存的条件',
  node:'使用节点编号连接执行器。Android 设备由节点启动时指定 Appium 地址和设备 UDID。',
  'api-fragments':'复用接口请求、提取和断言步骤',
  'app-fragments':'复用移动端操作与断言',
  'app-elements':'维护 Android 资源 ID 或无障碍名称',
  'api-cases':'组合请求、提取参数并验证响应',
}
const titles = {
  point: '验收项',
  scenario: '场景',
  element: '元素',
  dataset: '数据集',
  fragment: '公共步骤',
  mock: '模拟响应',
  favorite: '收藏查询',
  node: '执行节点',
}
const tabs = computed(
  () =>
    ({
      points: ['point'],
      scenarios: ['scenario'],
      'api-cases':['scenario'],
      'api-fragments':['fragment'],
      'app-fragments':['fragment'],
      'app-elements':['element'],
      dataset:['dataset'],mock:['mock'],favorite:['favorite'],node:['node'],
      resources: ['dataset', 'element', 'fragment', 'mock', ...(project.canWrite ? ['favorite'] : [])],
    })[page.value] || [],
)
const kind = ref(tabs.value[0]),
  lib = reactive(Object.fromEntries(Object.keys(titles).map((k) => [k, []])))
const itemLabel=computed(()=>channel.value?route.meta.title:kind.value==='scenario'?'流程':titles[kind.value])
const info = ref({ requirements: [], cases: [] }),
  runs = ref([])
const busy = ref(false),
  error = ref(''),
  saving = ref(false),
  editing = ref(false),
  launching = ref(false)
const form = ref({}),
  raw = ref(''),
  quantity = ref(5),
  file = ref(null),
  search = ref(''),
  reqFilter = ref(''),
  coverage = ref('all')
const state = ref('all'),
  target = ref(null),
  launch = ref({}),
  parent = ref(null),
  selected = ref('')
const editable = computed(
  () =>
    (kind.value==='node'?project.canManage:project.canWrite) &&
    !['favorite', undefined].includes(kind.value),
)
const states = {
  manual: '待填写',
  running: '运行中',
  queued: '排队中',
  passed: '通过',
  failed: '未通过',
  cancelled: '已终止',
}
const statesFilter = { all: '执行轮次', active: '待完成', passed: '通过', failed: '未通过' }
const date = (v) => new Date(v).toLocaleString()
const tone = (s) => ({ failed: 'danger', passed: 'success', cancelled: 'info' })[s] || 'warning'
const name = (k, id) => lib[k]?.find((x) => x.id === id)?.name
const runnerName = (id) => ({ manual: '手工', local: '平台本机' })[id] || name('node', id) || '历史节点'
const online = (x) =>
  Date.now() - x.lastSeen < 45000 ||
  runs.value.some((r) => r.runner === x.id && r.state === 'running' && Date.now() - r.updated < 45000)
const envs = computed(() => project.environments.filter((e) => e.enabled))
const nodes = computed(() => [
  { id: 'local', name: '平台本机' },
  ...lib.node
    .filter((x) => x.enabled)
    .map((x) => ({ ...x, name: x.name + (online(x) ? ' · 在线' : ' · 未连接，需排队') })),
])
const req = (id) => info.value.requirements.find((q) => q.id === id)
const linked = (row) =>
  info.value.cases.filter((x) => row.cases.includes(x.id) && x.requirement === row.requirement)
const scenarios = (row) => lib.scenario.filter((s) => s.point === row.id)
const covers = (row, k) =>
  k === 'all' ||
  (k === 'stale' &&
    (req(row.requirement)?.version !== row.version ||
      linked(row).length !== row.cases.length ||
      linked(row).some((c) => row.caseRevisions?.[c.id] !== c.revision))) ||
  (k === 'missing' && !linked(row).length) ||
  (k === 'auto' && scenarios(row).length)
const list = computed(() =>
  (lib[kind.value] || []).filter(
    (x) =>
      (!channel.value || belongs(x,channel.value)) &&
      (x.name + ' ' + x.notes + ' ' + x.id).toLowerCase().includes(search.value.trim().toLowerCase()) &&
      (kind.value !== 'point' ||
        ((!reqFilter.value || x.requirement === reqFilter.value) && covers(x, coverage.value))),
  ),
)
function belongs(x,platform){
  if(x.source?.startsWith(platform+':'))return true
  if(x.source?.startsWith('web:'))return false
  if(page.value==='app-elements')return !x.source && /^(~|.*:id\/)/.test(x.selector)
  const actions=platform==='api'?['http','extract','mock','query','assert']:['tap','type','appText']
  return x.steps?.some(s=>actions.includes(s.action)) && x.steps.every(s=>actions.includes(s.action)||s.action==='include')
}
const empty = computed(() =>
  search.value
    ? '没有匹配的记录'
    : kind.value === 'scenario'
      ? '新建'+itemLabel.value+'，点击添加离线示例即可体验执行'
      : '暂无' + itemLabel.value,
)
const pending = (x) => ['manual', 'running', 'queued'].includes(x.state)
const matches = (x, key) => key === 'all' || (key === 'active' ? pending(x) : x.state === key)
const filteredRuns = computed(() =>
  runs.value.filter(
    (r) =>
      (r.title + ' ' + r.environment + ' ' + r.build).toLowerCase().includes(search.value.toLowerCase()),
  ),
)
const shownRuns = computed(() => filteredRuns.value.filter((r) => matches(r, state.value)))
const topFailure = computed(() => {
  const counts = new Map()
  for (const x of filteredRuns.value.filter((x) => x.state === 'failed')) {
    const k = x.error || '手工未通过'
    counts.set(k, (counts.get(k) || 0) + 1)
  }
  return [...counts].sort((a, b) => b[1] - a[1])[0]?.join(' × ') || '暂无'
})
const manualRun = (row) => runs.value.find((x) => !x.scenario && x.point === row.id)
const latest = (row) =>
  runs.value.find((x) => x.scenario && (kind.value === 'point' ? x.point : x.scenario) === row.id)
async function api(method, path, data, opts) {
  const r = await http[method](base + path, data, opts)
  if (!r.ok) throw Error(r.message || '请检查必填项与字段格式')
  return r.data
}
let timer,
  alive = true
async function refreshRuns() {
  clearTimeout(timer)
  if (!alive) return
  try {
    runs.value = await api('get', '/runs')
  } catch (e) {
    error.value = e.message
  } finally {
    if (alive && runs.value.some((x) => ['running', 'queued'].includes(x.state)))
      timer = setTimeout(refreshRuns, 4000)
  }
}
async function load() {
  busy.value = true
  error.value = ''
  try {
    const keys = [
      ...new Set([
        ...tabs.value,
        'scenario',
        'node',
        ...(['scenario','fragment'].includes(kind.value) ? ['fragment', 'element', 'dataset', 'mock', 'favorite'] : []),
      ]),
    ].filter((k) => k !== 'favorite' || project.canWrite)
    await Promise.all([
      refreshRuns(),
      api('get', '/overview').then((x) => (info.value = x)),
      ...keys.map(async (k) => {
        const needsDetail=channel.value && ['fragment','element'].includes(k)
        lib[k] = await api('get', '/assets/' + k, { query: { compact: !tabs.value.includes(k) && !needsDetail } })
      }),
    ])
    if(channel.value){
      lib.fragment=lib.fragment.filter(x=>belongs(x,channel.value))
      if(channel.value==='app')lib.element=lib.element.filter(x=>x.source==='app:element'||!x.source)
    }
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
async function perform(fn) {
  if (saving.value) return
  saving.value = true
  try {
    await fn()
  } catch (e) {
    if (e instanceof Error) ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}
function edit(row) {
  copyId.value=''
  const x = JSON.parse(JSON.stringify(row || {}))
  delete x.lastSeen
  form.value = {
    enabled:true,
    source:channel.value?channel.value+':'+kind.value:'',
    name: '',
    notes: '',
    requirement: reqFilter.value,
    cases: [],
    browsers: [],
    dataset: '',
    point: '',
    ...x,
    steps: toEditor(x.steps || []),
  }
  raw.value = pretty(kind.value === 'dataset' ? x.rows || [{ name: 'demo' }] : (x.response ?? { items: [] }))
  editing.value = true
}
function generate() {
  raw.value = pretty(
    Array.from({ length: quantity.value }, (_, i) => ({
      id: i + 1,
      name: 'Test_' + crypto.getRandomValues(new Uint32Array(1))[0],
    })),
  )
}
async function readData() {
  try {
    const f = file.value.files[0]
    if (!f) return
    if (f.size > 400000) throw Error('文件超过 400 KB')
    const content = await f.text()
    if (f.name.toLowerCase().endsWith('.json')) raw.value = pretty(JSON.parse(content))
    else {
      if (content.includes('"')) throw Error('简易 CSV 不支持引号，请转换为 JSON')
      const [head, ...body] = content
        .trim()
        .split(/\r?\n/)
        .map((s) => s.split(',').map((x) => x.trim()))
      if (new Set(head).size !== head.length || body.some((r) => r.length !== head.length))
        throw Error('请检查表头与列数')
      raw.value = pretty(body.map((r) => Object.fromEntries(head.map((k, i) => [k, r[i]]))))
    }
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    file.value.value = ''
  }
}
function save() {
  perform(async () => {
    const k = kind.value,
      x = { ...form.value }
    if (!x.name.trim()) throw Error('请填写名称')
    if (k === 'point') x.version = req(x.requirement)?.version || ''
    if (k === 'mock') x.response = JSON.parse(raw.value)
    if (k === 'dataset') x.rows = JSON.parse(raw.value)
    if (['fragment', 'scenario'].includes(k)) x.steps = fromEditor(x.steps)
    await api('put', '/assets/' + k, x)
    editing.value = false
    search.value = ''
    ElMessage.success('已保存')
    await load()
  })
}
function split() {
  perform(async () => {
    const q = req(reqFilter.value)
    const lines = [
      ...new Set(
        q.acceptance
          .split(/\r?\n/)
          .map((x) => x.trim())
          .filter(Boolean),
      ),
    ].filter((x) => !lib.point.some((p) => p.name === x && p.requirement === q.id))
    if (!lines.length) throw Error('没有可新增的验收标准，请先在需求中按行填写')
    if (lines.length > 50 || lines.some((x) => x.length > 100)) throw Error('最多拆分 50 项，每项不超过 100 字')
    await ElMessageBox.confirm('将生成 ' + lines.length + ' 个新验收项，已有同名项会跳过。', '拆分验收标准')
    try {
      for (const name of lines) await api('put', '/assets/point', { name, requirement: q.id, version: q.version })
    } finally {
      await load()
    }
  })
}
function remove(row) {
  perform(async () => {
    await api('del', '/assets/' + kind.value + '/' + row.id, { query: { revision: row.revision } })
    await load()
  })
}
function archive(row) {
  perform(async () =>
    ElMessage.success('已导出到 ' + (await api('post', '/assets/' + kind.value + '/' + row.id + '/export'))),
  )
}
function ask(row) {
  if (chat.sending || chat.draft.trim()) return ElMessage.warning('请先处理会话中的草稿')
  chat.draft =
    kind.value === 'point'
      ? '请读取需求 ' + row.requirement + '，为验收项「' + row.name + '」设计测试用例并送审。'
      : '请复核场景「' + row.name + '」的步骤和断言覆盖，按需读取场景编号 ' + row.id + '。'
  if (!chat.panelOpen) chat.togglePanel()
}
function start(row, old) {
  target.value = row
  parent.value = old
  launch.value = {
    environment: project.environment,
    runner: 'local',
    build: '',
    point: kind.value === 'point' && row ? row.id : '',
    cases: kind.value === 'point' && row ? linked(row).map((c) => c.id) : [],
    scenario: kind.value === 'scenario' && row ? row.id : '',
    parent: old?.id || '',
  }
  launching.value = true
}
function submit() {
  perform(async () => {
    const r = await api('post', '/runs', launch.value)
    launching.value = false
    detail(r.id)
    await refreshRuns()
  })
}
function cancel(row) {
  perform(async () => {
    await api('post', '/runs/' + row.id + '/cancel')
    await refreshRuns()
  })
}
function closeRun() {
  selected.value = ''
  refreshRuns()
}
function detail(id) {
  selected.value = id
}
function exportRuns() {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([pretty(shownRuns.value)], { type: 'application/json' }))
  a.download = 'AIQE-' + pid + '-runs.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1500)
}
async function init() {
  kind.value = tabs.value[0]
  search.value = ''
  editing.value = false
  selected.value = ''
  await load()
  if (!alive) return
  if (kind.value==='scenario' && draft.value?.pid === pid) {
    edit(draft.value.asset)
    draft.value = null
  } else if (page.value === 'scenarios' && route.query.id) {
    const row = lib.scenario.find((s) => s.id === route.query.id)
    if (row) edit(row)
  } else if (page.value === 'runs' && route.query.id) detail(route.query.id)
  else if (page.value === 'runs' && route.query.case && project.canWrite) {
    start()
    launch.value.cases = info.value.cases.filter((c) => c.id === route.query.case).map((c) => c.id)
  } else if (page.value === 'points') reqFilter.value = route.query.requirement || ''
}
onMounted(init)
watch(page, (v) => {
  if (intro[v]) init()
})
onBeforeUnmount(() => {
  alive = false
  clearTimeout(timer)
})
</script>
<style scoped>
.studio {
  padding: 18px;
  display: grid;
  align-content: start;
  gap: 16px;
  color: var(--el-text-color-primary);
  min-width: 0;
  overflow: auto;
  height: 100%;
  box-sizing: border-box;
}
.studio > * {
  min-width: 0;
}
header,
.bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.bar {
  margin-bottom: 14px;
}
.lead {
  flex: 1;
}
h1 {
  font-size: 21px;
  margin: 0;
}
p,
.bar span {
  font-size: 13px;
  line-height: 1.65;
  color: var(--el-text-color-secondary);
  margin: 5px 0;
}
section,
.stats button {
  border: 1px solid var(--el-border-color-light);
  background: var(--el-bg-color);
  border-radius: 10px;
  padding: 18px;
}
.stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.stats button {
  text-align: left;
  color: var(--el-text-color-regular);
  cursor: pointer;
}
.stats button.active {
  border-color: var(--el-color-primary);
  color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
}
.stats strong {
  display: block;
  font-size: 26px;
  margin-top: 6px;
  font-variant-numeric: tabular-nums;
}
code,
pre {
  font-size: 12px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
pre {
  background: var(--el-fill-color-light);
  padding: 12px;
}
.el-button + .el-button {
  margin-left: 6px;
}
@media (max-width: 720px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
