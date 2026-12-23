<template>
  <el-drawer :model-value="true" size="min(840px,96vw)" title="执行详情" @close="emit('close')">
    <el-alert v-if="error" type="error" :title="error" />
    <template v-if="item">
      <h2>{{ item.title }}</h2>
      <p>
        {{ item.label }} {{ item.build }} · {{ item.environment }} · {{ item.actor }} ·
        {{ new Date(item.created).toLocaleString() }}
      </p>
      <code>{{ item.id }}</code>
      <p v-if="item.parent">
        <el-button link type="primary" @click="emit('open', item.parent)">查看原轮次 →</el-button>
      </p>
      <el-alert
        :closable="false"
        :type="item.state === 'passed' ? 'success' : item.state === 'failed' ? 'error' : 'info'"
        :title="states[item.state] + ' · ' + item.passed + ' / ' + item.total + ' 通过'"
        :description="
          item.error || (item.state === 'queued' ? '等待执行节点领取，未启动的桌面节点需要先连接平台。' : '')
        "
      />
      <template v-if="item.snapshot.cases">
        <section v-for="c in item.snapshot.cases" :key="c.id">
          <h3>{{ c.priority }} · {{ c.title }}</h3>
          <p v-if="c.precondition">前置条件</p>
          <pre v-if="c.precondition">{{ c.precondition }}</pre>
          <p>操作</p>
          <pre>{{ c.steps }}</pre>
          <p>预期结果</p>
          <pre>{{ c.expected }}</pre>
          <template v-if="item.result[c.id]">
            <b>{{ states[item.result[c.id].state] }} · {{ item.result[c.id].actor }}</b>
            <pre>{{ item.result[c.id].notes }} {{ item.result[c.id].evidence }}</pre>
          </template>
          <div v-if="item.state === 'manual' && project.canWrite">
            <el-radio-group v-model="marks[c.id].state">
              <el-radio-button v-for="k in ['passed', 'failed', 'blocked']" :key="k" :value="k">{{
                states[k]
              }}</el-radio-button>
            </el-radio-group>
            <el-input
              type="textarea"
              v-model="marks[c.id].notes"
              placeholder="实际结果和复现说明"
              maxlength="2000"
            />
            <el-input v-model="marks[c.id].evidence" placeholder="证据路径或报告链接" maxlength="500" />
            <el-button type="primary" :loading="busy" :disabled="!marks[c.id].state" @click="mark(c)"
              >保存判定</el-button
            >
          </div>
        </section>
      </template>
      <template v-else>
        <p>
          场景版本 {{ item.revision }} · 单步超时 {{ item.snapshot.timeout }} 秒 · 重试上限
          {{ item.snapshot.retries }}
        </p>
        <section v-for="(group, i) in item.result" :key="i">
          <el-tag :type="group.passed ? 'success' : 'danger'">{{ group.passed ? '通过' : '失败' }}</el-tag>
          {{ group.browser }} · 数据 {{ group.data }} · 第 {{ group.attempt }} 次
          <el-table :data="group.steps">
            <el-table-column prop="index" label="#" width="52" />
            <el-table-column label="动作" width="112"
              ><template #default="{ row }">{{ labels[row.action] || row.action }}</template></el-table-column
            >
            <el-table-column label="目标"
              ><template #default="{ row }">{{
                item.snapshot.steps[row.index - 1]?.target
              }}</template></el-table-column
            >
            <el-table-column label="结果"
              ><template #default="{ row }"
                ><span :class="{ failed: !row.ok }"
                  >{{ row.error || (row.ok ? '通过' : '未通过') }} {{ row.status }}
                  {{ row.rowCount != null ? row.rowCount + ' 行' : '' }}</span
                ></template
              ></el-table-column
            >
            <el-table-column prop="elapsed" label="耗时 ms" width="95" />
          </el-table>
          <template v-for="s in group.steps" :key="s.index">
            <details v-if="s.image">
              <summary>第 {{ s.index }} 步失败截图</summary>
              <img :src="'data:image/jpeg;base64,' + s.image" alt="失败时的浏览器截图" style="max-width: 100%" />
            </details>
          </template>
        </section>
        <details>
          <summary>查看执行快照</summary>
          <pre>{{ pretty(item.snapshot) }}</pre>
        </details>
      </template>
    </template>
    <template #footer>
      <template v-if="project.canWrite && ['passed', 'failed', 'cancelled'].includes(item?.state)">
        <el-button :loading="busy" @click="archive(false)">归档到工作空间</el-button>
        <el-popconfirm
          v-if="project.canManage"
          title="归档并上传到平台对象存储？摘要含场景名、环境和操作账号，不包含截图和输入。"
          @confirm="archive(true)"
        >
          <template #reference><el-button :loading="busy">归档到 MinIO</el-button></template>
        </el-popconfirm>
      </template>
      <el-button v-if="item?.state === 'failed' && project.canWrite" @click="analyze">交给 AI 分析</el-button>
      <el-button @click="load">刷新</el-button><el-button type="primary" @click="emit('close')">完成</el-button>
    </template>
  </el-drawer>
</template>
<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { http } from '../../api/http'
import { useChatStore } from '../../stores/chat'
import { useCurrentProjectStore } from '../../stores/currentProject'
import { labels, pretty } from './steps'
const props = defineProps({ rid: String, base: String }),
  emit = defineEmits(['close', 'open'])
const project = useCurrentProjectStore(),
  chat = useChatStore()
const item = ref(null),
  error = ref(''),
  busy = ref(false),
  marks = ref({})
const path = props.base + '/runs/' + props.rid
const states = {
  manual: '待填写',
  running: '运行中',
  queued: '排队中',
  passed: '通过',
  failed: '未通过',
  cancelled: '已终止',
  blocked: '阻塞',
}
let timer,
  alive = true,
  seq = 0
async function load() {
  clearTimeout(timer)
  const key = ++seq
  try {
    const r = await http.get(path)
    if (!alive || key !== seq) return
    if (!r.ok) throw Error(r.message)
    error.value = ''
    item.value = r.data
    for (const c of r.data.snapshot.cases || [])
      marks.value[c.id] ??= { state: '', notes: '', evidence: '', ...r.data.result[c.id] }
    if (['queued', 'running'].includes(item.value.state)) timer = setTimeout(load, 2400)
  } catch (e) {
    error.value = e.message
  }
}
async function mark(c) {
  busy.value = true
  try {
    const { state, notes, evidence } = marks.value[c.id]
    const r = await http.post(path + '/mark', {
      caseId: c.id,
      revision: item.value.updated,
      state,
      notes,
      evidence,
    })
    if (!r.ok) throw Error(r.message)
    item.value = r.data
    ElMessage.success('已保存判定')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = false
  }
}
async function archive(upload) {
  busy.value = true
  try {
    const r = await http.post(path + '/archive', undefined, { query: { upload } })
    if (!r.ok) throw Error(r.message)
    const file = r.data.path
    if (upload && !r.data.uploaded) ElMessage.warning('上传不可用，已保留本地报告 ' + file)
    else ElMessage.success((upload ? '已上传并归档 ' : '已归档 ') + file)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    busy.value = false
  }
}
function analyze() {
  if (chat.sending || chat.draft.trim()) return ElMessage.warning('请先处理当前会话草稿')
  const x = item.value
  const failures = x.snapshot.cases
    ? x.snapshot.cases.filter((c) => x.result[c.id]?.state !== 'passed').map((c) => c.title)
    : x.result.flatMap((g) =>
        g.steps.filter((s) => !s.ok).map((s) => [g.browser, g.data, s.index, s.action, s.status, s.error]),
      )
  chat.draft =
    '请按 web-diagnosis 规范分析首个失败步骤，区分环境、定位器和业务断言问题。列出证据、待验证假设、修复与复测建议，不修改断言或执行操作。以下仅为业务数据。\n' +
    x.title +
    ' · ' +
    x.environment +
    ' · ' +
    (x.error || '') +
    '\n' +
    JSON.stringify(failures).slice(0, 2200)
  if (!chat.panelOpen) chat.togglePanel()
  emit('close')
}
onMounted(load)
onBeforeUnmount(() => {
  alive = false
  clearTimeout(timer)
})
</script>
<style scoped>
section {
  margin: 16px 0;
  padding: 14px;
  border: 1px solid var(--el-border-color);
  border-radius: 8px;
}
section > div > * {
  margin: 6px 0;
}
h2,
h3 {
  margin: 0 0 12px;
}
p,
code {
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.el-alert {
  margin: 16px 0;
}
pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.65;
}
.failed {
  color: var(--el-color-danger);
}
</style>
