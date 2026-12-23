<template>
  <main class="query-page">
    <header>
      <div class="lead"><h1>数据库管理 <small>{{ project.currentName }}</small></h1><p>在项目环境中构造并执行只读查询</p></div>
      <el-button @click="$router.push({path:'/environment',query:{env}})">维护连接变量</el-button>
      <el-button :icon="Refresh" @click="loadEnvs">刷新配置</el-button>
    </header>
    <section class="source">
      <el-select v-model="env" placeholder="选择环境" aria-label="查询环境">
        <el-option v-for="e in envs" :key="e.key" :value="e.key" :label="e.name + '（' + e.key + '）'" />
      </el-select>
      <el-radio-group v-model="driver" aria-label="数据库类型">
        <el-radio-button value="postgresql">PostgreSQL</el-radio-button>
        <el-radio-button value="mysql">MySQL</el-radio-button>
      </el-radio-group>
      <el-button type="primary" :loading="loading" :disabled="!ready" @click="connect">加载数据表</el-button>
      <span v-if="missing.length" class="notice">缺少 {{ missing.join('、') }}</span>
      <span v-else-if="ready">{{ connected ? '已加载 ' + tables.length + ' 张表' : '连接变量已配置，尚未连接' }}</span>
    </section>
    <section class="source">
      <el-select placeholder="本项目收藏查询" v-model="selected" filterable clearable value-on-clear="" @change="restoreFavorite">
        <el-option v-for="x in favorites.filter(x=>x.driver===driver)" :key="x.id" :label="x.name" :value="x.id"/>
      </el-select>
      <el-button :disabled="!sql||!project.canWrite" @click="favorite">收藏当前条件</el-button>
      <el-button v-if="project.canWrite" link type="primary" @click="$router.push('/studio/favorite')">管理 SQL 收藏</el-button>
      <span>收藏条件由项目成员共享，查询结果中的常见敏感列自动遮蔽。</span>
    </section>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <div class="builder">
      <section>
        <h2>查询构造器</h2>
        <div class="controls">
          <el-select v-model="spec.table" filterable aria-label="数据表" placeholder="选择数据表" :disabled="!connected" @change="describe">
            <el-option v-for="t in tables" :key="t" :value="t" />
          </el-select>
          <el-select v-model="spec.columns" aria-label="查询字段" multiple clearable collapse-tags collapse-tags-tooltip filterable placeholder="选择字段" :disabled="!fields.length">
            <el-option v-for="f in fields" :key="f.name" :value="f.name" :label="f.name" :title="f.type">{{ f.name }} · {{ f.type }}{{ f.primary ? ' · 主键' : '' }}</el-option>
          </el-select>
        </div>
        <div class="inline">
          <strong>筛选条件</strong>
          <el-radio-group v-if="spec.filters.length>1" v-model="spec.join" size="small">
            <el-radio-button value="AND">全部满足</el-radio-button><el-radio-button value="OR">任一满足</el-radio-button>
          </el-radio-group>
          <el-button link type="primary" :disabled="!fields.length || spec.filters.length>=20" @click="addFilter">＋ 添加条件</el-button>
        </div>
        <div v-for="(f,i) in spec.filters" :key="i" class="condition">
          <el-select v-model="f.field" filterable aria-label="筛选字段"><el-option v-for="c in fields" :key="c.name" :value="c.name" /></el-select>
          <el-select v-model="f.op" aria-label="比较方式"><el-option v-for="(label,key) in ops" :key="key" :value="key" :label="label" /></el-select>
          <el-input v-model="f.value" placeholder="比较值" :disabled="['null','notNull'].includes(f.op)" />
          <el-button :icon="Close" text aria-label="移除条件" @click="spec.filters.splice(i,1)" />
        </div>
        <div class="controls">
          <el-select v-model="spec.order" filterable clearable value-on-clear="" placeholder="排序字段" aria-label="排序字段"><el-option v-for="f in fields" :key="f.name" :value="f.name" /></el-select>
          <el-select v-model="spec.direction" aria-label="排序方向"><el-option value="ASC" label="升序" /><el-option value="DESC" label="降序" /></el-select>
          <el-select v-model="spec.size" aria-label="每页行数"><el-option v-for="n in [10,25,50,100]" :key="n" :value="n" :label="n + ' 行'" /></el-select>
        </div>
      </section>
      <section class="preview">
        <div class="inline"><h2>SQL 预览</h2><el-button link type="primary" :disabled="!sql" @click="copy">复制 SQL</el-button></div>
        <pre>{{ sql || '加载数据表并选择字段后，将在这里实时生成 SELECT 语句。' }}</pre>
        <details v-if="sql && binding">
          <summary>参数化 SQL 与绑定值</summary>
          <pre>{{ binding.template }}{{ '\n\n' + JSON.stringify(binding.parameters, null, 2) }}</pre>
        </details>
        <small>{{ ready ? '分页时多读取一行判断是否有下一页。' : '请在项目环境变量中设置 ' + keys }}</small>
        <div class="inline">
          <span>第 {{ page }} 页</span>
          <el-button type="primary" :icon="VideoPlay" :disabled="!sql || loading" :loading="running" @click="run(page)">执行查询</el-button>
        </div>
      </section>
    </div>
    <section class="result">
      <div class="inline">
        <h2>查询结果</h2>
        <span v-if="result">{{ result.rows.length }} 行 · {{ result.elapsedMs }} ms</span>
        <el-button size="small" :disabled="!result || running || page===1" @click="run(page-1)">上一页</el-button>
        <el-button size="small" :disabled="!result?.hasMore || running" @click="run(page+1)">下一页</el-button>
      </div>
      <el-table v-if="result" :data="result.rows" stripe border max-height="440" empty-text="没有符合条件的记录">
        <el-table-column v-for="(c,i) in result.columns" :key="c" :label="c" min-width="150" show-overflow-tooltip>
          <template #default="{row}">{{ row[i] === null ? 'NULL' : String(row[i]) }}</template>
        </el-table-column>
      </el-table>
      <p v-else>选择字段与条件后执行查询。二进制字段仅显示大小，长文本最多显示 4096 个字符。</p>
    </section>
  </main>
</template>

<script setup>
import { computed, onMounted, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { http } from '../../../api/http'
import { Close, Refresh, VideoPlay } from '@element-plus/icons-vue'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { databaseFor } from '../../../api/databaseQuery.js'
import { envApi } from '../../../api/environment.js'

const project = useCurrentProjectStore()
const pid = project.currentProjectId
const initialEnv = useRoute().query.env
const envs = ref([]), env = ref(''), driver = ref('postgresql')
const api = computed(() => databaseFor(pid, env.value, driver.value))
const keys = computed(() => driver.value === 'postgresql'
  ? 'PG_HOST、PG_PORT、PG_NAME、PG_USERNAME、PG_PASSWORD（兼容 PG_DB、PG_USER）'
  : 'DB_HOST、DB_PORT、DB_NAME、DB_USER、DB_PASSWORD（兼容 DB_USERNAME）')
const missing = ref([]), ready = ref(false), connected = ref(false)
const tables = ref([]), fields = ref([]), loading = ref(false), running = ref(false)
const binding = ref(null), sql = ref(''), page = ref(1), result = ref(null), error = ref('')
const spec = reactive({table:'', columns:[], filters:[], order:'', direction:'ASC', join:'AND', size:25})
const ops = {eq:'等于',ne:'不等于',gt:'大于',ge:'大于等于',lt:'小于',le:'小于等于',contains:'包含',null:'为空',notNull:'非空'}
let seq = 0, previewId = 0, timer, envId = 0
function data(r) {
  if (!r.ok) throw new Error(r.message || '请求失败')
  return r.data
}
function resetColumns() {
  fields.value = []
  Object.assign(spec, {columns:[], filters:[], order:'', direction:'ASC', join:'AND'})
  result.value = null
  sql.value = ''
  page.value = 1
  running.value = false
}
async function loadEnvs() {
  const id = ++envId
  try {
    const r = await envApi.list(pid)
    if (id !== envId) return
    envs.value = data(r).filter(e=>e.enabled)
    const target = envs.value.find(e=>e.key===(env.value || initialEnv || project.environment)) || envs.value.find(e=>e.isDefault) || envs.value[0]
    if (env.value === target?.key) check()
    else env.value = target?.key || ''
    if (!target) error.value = '请先创建并启用项目环境'
  } catch (e) {
    if (id !== envId) return
    envs.value = []
    env.value = ''
    await check()
    error.value = e.message
  }
}
async function check() {
  const id = ++seq
  error.value = ''
  ready.value = connected.value = loading.value = false
  missing.value = tables.value = []
  spec.table = ''
  resetColumns()
  if (!env.value) return
  try {
    const r = await api.value.status()
    if (id !== seq) return
    missing.value = data(r).missing
    ready.value = !missing.value.length
  } catch (e) { if(id===seq) error.value = e.message }
}
async function connect() {
  spec.table = ''
  connected.value = false
  tables.value = []
  await describe('')
}
async function describe(name) {
  const id = ++seq
  resetColumns()
  loading.value = true
  error.value = ''
  try {
    const r = await api.value.catalog(name)
    if (id !== seq) return
    if (!name) {
      tables.value = data(r).tables
      connected.value = true
      if (!tables.value.length) error.value = '当前数据库没有可见的表'
    } else {
      fields.value = data(r).fields
      spec.columns = fields.value.slice(0,10).map(f=>f.name)
      spec.order = fields.value.find(f=>f.primary)?.name || ''
    }
  } catch (e) { if(id===seq) error.value = e.message }
  finally { if(id===seq) loading.value = false }
}
function addFilter() { spec.filters.push({field:fields.value[0].name,op:'eq',value:''}) }
watch(()=>project.environment, key=>{
  if (pid===project.currentProjectId && key && (!initialEnv || env.value) && envs.value.some(e=>e.key===key)) env.value=key
})
watch([env,driver],check)
watch(spec, () => {
  clearTimeout(timer)
  const id = ++previewId
  sql.value = ''
  page.value = 1
  result.value = null
  running.value = false
  if (!spec.table || !spec.columns.length) return
  error.value = ''
  timer = setTimeout(async ()=>{
    try {
      const r = await api.value.preview({...spec,page:1})
      if (id === previewId) {
        binding.value = data(r)
        sql.value = binding.value.sql
      }
    } catch(e) { if (id===previewId) error.value = e.message }
  },180)
}, {flush:'sync'})
async function run(next) {
  const id = ++previewId
  running.value = true
  error.value = ''
  try {
    const r = await api.value.select({...spec, page:next})
    if (id!==previewId) return
    result.value = data(r)
    binding.value = result.value
    sql.value = result.value.sql
    page.value = next
  } catch(e) { if(id===previewId) error.value = e.message }
  finally { if(id===previewId) running.value = false }
}
async function copy() {
  try { await navigator.clipboard.writeText(sql.value); ElMessage.success('已复制 SQL') }
  catch { ElMessage.warning('请选中预览内容手动复制') }
}
const favorites=ref([]),selected=ref('')
const savedPath='/studio/'+pid+'/assets/favorite'
async function loadFavorites(){
  if(!project.canWrite)return
  try{favorites.value=data(await http.get(savedPath))}catch(e){error.value=e.message}
}
async function favorite(){
  try{
    const {value}=await ElMessageBox.prompt('筛选条件会一同保存，请勿包含个人信息或密钥。','收藏名称',{inputPattern:/\S/,inputErrorMessage:'请填写名称'})
    data(await http.put(savedPath,{name:value,driver:driver.value,spec:{...spec,page:1}}))
    await loadFavorites()
    ElMessage.success('已加入项目收藏，可在场景中引用')
  }catch(e){if(e instanceof Error)ElMessage.error(e.message)}
}
async function restoreFavorite(id){
  const x=favorites.value.find(v=>v.id===id)
  if(!x)return
  if(!connected.value)await connect()
  if(selected.value!==id||!connected.value)return
  if(!tables.value.includes(x.spec.table))return ElMessage.warning('此环境中没有对应数据表')
  await describe(x.spec.table)
  if(selected.value===id&&fields.value.length) {
    const {page:ignored,...saved}=JSON.parse(JSON.stringify(x.spec))
    Object.assign(spec,saved)
  }
}
watch([env,driver],()=>{selected.value=''})
onMounted(loadFavorites)
onMounted(loadEnvs)
onBeforeUnmount(()=>{clearTimeout(timer);seq++;previewId++;envId++})
</script>

<style scoped>
.query-page { padding:22px; gap:16px; overflow:auto; container-type:inline-size; }
.query-page > * { flex:none; }
header,.source,.inline,.controls { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.lead,.inline h2,.inline strong,.inline span { margin-right:auto; }
h1 { font-size:22px; }
h2 { font-size:16px; }
small,p,span { font-size:13px; color:var(--color-text-2); line-height:1.7; }
h1 small { margin-left:10px; }
section { min-width:0; padding:18px; border:1px solid var(--color-border); background:var(--bg-surface-2); border-radius:var(--radius-lg); }
.source .el-select { width:200px; }
.builder { display:grid; grid-template-columns:1.2fr 1fr; gap:16px; }
.controls { margin-top:16px; }
.controls .el-select { flex:1; min-width:110px; }
.condition { display:grid; grid-template-columns:1.2fr 1fr 1fr 30px; gap:6px; margin:8px 0; }
.inline { margin:12px 0; }
.inline:first-child { margin-top:0; }
.inline:last-child { margin-bottom:0; }
summary { margin:12px 0; font-size:13px; cursor:pointer; color:var(--color-text-2); }
pre { white-space:pre-wrap; word-break:break-word; line-height:1.65; user-select:text; padding:14px; border-radius:8px; color:var(--color-primary); background:var(--bg-surface); font-size:13px; min-height:92px; max-height:300px; overflow:auto; }
.notice { color:var(--el-color-warning); }
@container (max-width:860px) { .builder { grid-template-columns:1fr; } }
</style>
